"""Data coordinator for Quatt Stooklijn integration."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, datetime, timezone

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .analysis.gas import async_fetch_gas_data
from .analysis.cop_performance import (
    DEFAULT_BIN_WIDTH,
    DEFAULT_MIN_DAYS_PER_BIN,
    CopPerformanceResult,
    calculate_cop_performance,
)
from .analysis.heat_loss import HeatLossResult, calculate_heat_loss
from .analysis.quatt import async_fetch_quatt_insights, async_get_cache_stats
from .analysis.utils import cop_energy, seasonal_cop
from .analysis.stooklijn import (
    StooklijnResult,
    async_fetch_live_history,
    calculate_stooklijn,
    extract_knee_points_from_hourly,
    extract_knee_points_from_recorder,
)
from .cache import KneeDataStore
from .helpers import FlowSmoother, ReturnHold
from .const import (
    CONF_BOILER_EFFICIENCY,
    CONF_BOILER_HEAT_ENTITY,
    CONF_THROTTLE_ENTITY,
    CONF_GAS_CALORIFIC_VALUE,
    CONF_GAS_ENABLED,
    CONF_GAS_END_DATE,
    CONF_GAS_ENTITY,
    CONF_GAS_START_DATE,
    CONF_HOT_WATER_TEMP_THRESHOLD,
    CONF_MIN_MODULATION,
    CONF_PERFORMANCE_BASELINE_DATE,
    CONF_POWER_ENTITY,
    CONF_POWER_INPUT_ENTITY,
    CONF_ELECTRIC_ENERGY_ENTITY,
    CONF_HEAT_ENERGY_ENTITY,
    CONF_QUATT_CLOUD_ENABLED,
    CONF_QUATT_START_DATE,
    CONF_TEMP_ENTITIES,
    DEFAULT_BOILER_EFFICIENCY,
    DEFAULT_GAS_CALORIFIC_VALUE,
    DEFAULT_HOT_WATER_TEMP_THRESHOLD,
    DEFAULT_QUATT_CLOUD_ENABLED,
    DOMAIN,
    MIN_MODULATION_WATTS,
)
from .discovery import (
    ROLE_OUTDOOR_TEMP,
    ROLE_TOTAL_POWER,
    async_discover_openquatt_entities,
    async_config_quatt_hubs,
    async_discover_quatt_entities,
    async_resolve_candidates,
)

_LOGGER = logging.getLogger(__name__)


@dataclass
class QuattStooklijnData:
    """Container for all analysis results."""

    stooklijn: StooklijnResult = field(default_factory=StooklijnResult)
    heat_loss_hp: HeatLossResult = field(default_factory=HeatLossResult)
    heat_loss_gas: HeatLossResult = field(default_factory=HeatLossResult)
    average_cop: float | None = None
    # Aantal stookdagen waarover average_cop is berekend.
    average_cop_days: int = 0
    # Rendement los van het weer — de maat waarop een regelwijziging beoordeeld
    # kan worden, want de kale dag-COP volgt vooral de buitentemperatuur.
    cop_performance: CopPerformanceResult = field(
        default_factory=CopPerformanceResult
    )
    last_analysis: datetime | None = None
    analysis_status: str = "idle"

    # Period scatter data for time-split comparison

    # Data availability stats (populated after each analysis run)
    data_stats: dict = field(default_factory=dict)


class QuattStooklijnCoordinator(DataUpdateCoordinator[QuattStooklijnData]):
    """Coordinator that runs the analysis on demand."""

    def __init__(self, hass: HomeAssistant, config: dict) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=None,  # On-demand only
        )
        self.config = config
        self._knee_store = KneeDataStore(hass)
        self.data = QuattStooklijnData()
        # Gedeeld door het stooklijn- en het MPC-advies; zie FlowSmoother.
        self.flow_smoother = FlowSmoother()
        # Idem voor de retour rond een ontdooiing; zie ReturnHold.
        self.return_hold = ReturnHold()
        # (moment, entity-ID's) van de ontdooivlaggen; zie sensor._defrost_entities.
        self.defrost_entities: tuple[float, list[str]] | None = None

    async def _async_update_data(self) -> QuattStooklijnData:
        """Run the full analysis pipeline."""
        _LOGGER.info("Starting Quatt Stooklijn analysis")

        try:
            return await self._run_analysis()
        except Exception:
            self.data.analysis_status = "error"
            _LOGGER.exception("Quatt Stooklijn analysis failed")
            raise

    async def async_scheduled_refresh(self, _now=None) -> None:
        """De dagelijkse analyse (``ANALYSIS_DAILY_HOUR``).

        Niet via ``async_refresh``: mislukt die, dan zet de coordinator
        ``last_update_success`` op False, en worden alle sensoren die op de
        analyse leunen onbeschikbaar, het MPC-advies incluis. De max-water-
        sturing geeft dan na een kwartier het plafond terug. Bij het opstarten
        is dat terecht, want dan is er niets. Hier ligt er een analyse van
        hoogstens een dag oud, en die blijft staan tot de volgende lukt.

        Om dezelfde reden houdt een run zonder bruikbare uitkomst ("no_data")
        een eerdere geslaagde analyse niet tegen: een recorder die even
        niets teruggeeft, mag geen werkend advies wissen.
        """
        previous = self.data
        if previous.analysis_status == "running":
            _LOGGER.debug("Dagelijkse analyse overgeslagen: er draait er al een")
            return
        _LOGGER.info("Dagelijkse analyse gestart")
        previous_status = previous.analysis_status
        previous.analysis_status = "running"
        self.async_set_updated_data(previous)
        try:
            data = await self._async_update_data()
        except Exception:  # noqa: BLE001 — al gelogd in _async_update_data
            self.data = previous
            previous.analysis_status = "error"
            self.async_set_updated_data(previous)
            return
        if data.analysis_status == "no_data" and previous_status == "completed":
            _LOGGER.warning(
                "Dagelijkse analyse vond geen stookdata; de vorige analyse "
                "(%s) blijft staan",
                previous.last_analysis,
            )
            self.data = previous
            previous.analysis_status = previous_status
            self.async_set_updated_data(previous)
            return
        self.async_set_updated_data(data)

    async def _run_analysis(self) -> QuattStooklijnData:
        """Execute the analysis steps."""
        config = self.config

        # Step 1: Fetch Quatt insights data (hybrid: recorder + API)
        _LOGGER.info("Fetching Quatt insights data...")
        temp_entities = config.get(CONF_TEMP_ENTITIES, [])
        df_hourly, df_daily = await async_fetch_quatt_insights(
            self.hass,
            config[CONF_QUATT_START_DATE],
            date.today().isoformat(),
            # None = laat async_fetch_quatt_insights zelf detecteren welke
            # entity-IDs deze installatie gebruikt (zie discovery.py).
            power_entity=config.get(CONF_POWER_ENTITY) or None,
            temp_entity=temp_entities[0] if temp_entities else None,
            power_input_entity=config.get(CONF_POWER_INPUT_ENTITY) or None,
            boiler_heat_entity=config.get(CONF_BOILER_HEAT_ENTITY) or None,
            use_cloud=config.get(
                CONF_QUATT_CLOUD_ENABLED, DEFAULT_QUATT_CLOUD_ENABLED
            ),
            temp_entities=temp_entities,
            heat_energy_entity=config.get(CONF_HEAT_ENERGY_ENTITY) or None,
            electric_energy_entity=config.get(CONF_ELECTRIC_ENERGY_ENTITY) or None,
        )

        # Step 2: Fetch gas data (if enabled)
        df_gas_daily = None
        if config.get(CONF_GAS_ENABLED):
            _LOGGER.info("Fetching gas consumption data...")
            # Een gasperiode die doorloopt in de warmtepomptijd meet warm water,
            # geen verwarming, en drukt het warmteverlies naar nul (GitHub #3:
            # gas t/m 19-11-2025, warmtepomp sinds 18-09-2025). Niet blokkeren:
            # de startdatum van de analyse is niet per se de installatiedatum.
            if str(config[CONF_GAS_END_DATE]) >= str(config[CONF_QUATT_START_DATE]):
                _LOGGER.warning(
                    "Gas period ends %s, on or after the heat pump analysis start "
                    "%s. Gas used while the heat pump heats is mostly hot water; "
                    "end the gas period before the heat pump was installed",
                    config[CONF_GAS_END_DATE], config[CONF_QUATT_START_DATE],
                )
            _, df_gas_daily = await async_fetch_gas_data(
                self.hass,
                config[CONF_GAS_ENTITY],
                config[CONF_GAS_START_DATE],
                config[CONF_GAS_END_DATE],
                config.get(CONF_GAS_CALORIFIC_VALUE, DEFAULT_GAS_CALORIFIC_VALUE),
                config.get(CONF_BOILER_EFFICIENCY, DEFAULT_BOILER_EFFICIENCY),
                config.get(
                    CONF_HOT_WATER_TEMP_THRESHOLD, DEFAULT_HOT_WATER_TEMP_THRESHOLD
                ),
                df_hourly if not df_hourly.empty else None,
                temp_entities=config.get(CONF_TEMP_ENTITIES),
            )

        # Step 3: Fetch live history for knee detection.
        #
        # Beide grootheden komen binnen als kandidatenlijst in plaats van één
        # entity. Een bron kan midden in het venster wegvallen — een
        # Quatt-cloudsensor die op 'unavailable' gaat terwijl OpenQuatt dezelfde
        # meting lokaal blijft opnemen — en dan levert één entity een halve
        # reeks op. De eerste kandidaat blijft leidend; de rest vult alleen de
        # gaten (zie analysis.stooklijn.coalesce_series).
        _LOGGER.info("Fetching live history for stooklijn analysis...")
        hubs = async_config_quatt_hubs(self.hass, config)
        discovered = async_discover_quatt_entities(self.hass, hubs)
        openquatt = async_discover_openquatt_entities(self.hass)
        temp_candidates = async_resolve_candidates(
            self.hass,
            config.get(CONF_TEMP_ENTITIES),
            ROLE_OUTDOOR_TEMP,
            discovered=discovered,
            openquatt=openquatt,
            hubs=hubs,
        )
        power_candidates = async_resolve_candidates(
            self.hass,
            config.get(CONF_POWER_ENTITY),
            ROLE_TOTAL_POWER,
            discovered=discovered,
            openquatt=openquatt,
            hubs=hubs,
        )
        df_ha_merged = await async_fetch_live_history(
            self.hass,
            temp_candidates,
            power_candidates,
            throttle_entity=config.get(CONF_THROTTLE_ENTITY) or None,
        )

        # Step 3b: Update persistent knee data store
        # Primary: extract recorder minute-data (defrost-filtered, accurate).
        # Backfill: also add cold-weather hourly points (API cache, recorder) for
        # historical dates not yet in the store (e.g. cold spells from before
        # the integration was installed that were never in the recorder window).
        await self._knee_store.async_load()
        saved = False
        if df_ha_merged is not None and not df_ha_merged.empty:
            new_days = extract_knee_points_from_recorder(df_ha_merged)
            added = self._knee_store.merge_days(new_days)
            if added > 0:
                _LOGGER.info("Knee data store: added %d new days from recorder", added)
                saved = True

        if not df_hourly.empty:
            hourly_days = await self.hass.async_add_executor_job(
                extract_knee_points_from_hourly, df_hourly
            )
            added_hourly = self._knee_store.merge_days(hourly_days)
            if added_hourly > 0:
                _LOGGER.info(
                    "Knee data store: backfilled %d days from hourly data", added_hourly
                )
                saved = True

        if saved:
            await self._knee_store.async_save()
        else:
            _LOGGER.debug("Knee data store: no new days to add")

        stats = self._knee_store.get_stats()
        _LOGGER.info(
            "Knee data store: %d days, %d hourly points (oldest: %s)",
            stats["total_days"],
            stats["total_points"],
            stats["oldest_date"],
        )
        df_knee_history = self._knee_store.get_as_dataframe()

        # Step 4: Run stooklijn analysis (CPU-heavy, run in executor).
        # The stored best_knee_temp is passed in so the analysis itself can
        # clamp warmer-than-best detections — this way both the reported knee
        # AND the downstream warm-side regression split use the frozen value.
        _LOGGER.info("Running stooklijn calculations...")
        stooklijn_result = await self.hass.async_add_executor_job(
            calculate_stooklijn,
            df_ha_merged,
            df_hourly if not df_hourly.empty else None,
            df_daily if not df_daily.empty else None,
            df_knee_history,
            self._knee_store.best_knee_temp,
            config.get(CONF_MIN_MODULATION, MIN_MODULATION_WATTS),
        )

        # Persist a new best if this run detected a colder knee than ever seen.
        # (The analysis has already clamped warmer detections back to the
        # stored best, so update_best_knee only fires on genuine improvements.)
        if stooklijn_result.knee_temperature is not None:
            if self._knee_store.update_best_knee(stooklijn_result.knee_temperature):
                await self._knee_store.async_save()
                _LOGGER.info(
                    "Knee store: new best knee %.2f°C saved",
                    stooklijn_result.knee_temperature,
                )

        # Step 5: Heat loss analysis
        _LOGGER.info("Running heat loss analysis...")
        heat_loss_hp = await self.hass.async_add_executor_job(
            calculate_heat_loss,
            df_daily if not df_daily.empty else None,
            "heat_pump",
        )

        heat_loss_gas = HeatLossResult()
        if df_gas_daily is not None and not df_gas_daily.empty:
            heat_loss_gas = await self.hass.async_add_executor_job(
                calculate_heat_loss,
                df_gas_daily,
                "gas",
            )

        # Step 6: COP over de hele periode: totale warmte / totale stroom van de
        # stookdagen. Tot v0.10.7-beta.16 het gemiddelde van de dag-COP's, dat
        # zachte dagen met weinig warmte even zwaar liet tellen als koude dagen
        # (testhuis 3,98 tegen 3,39). Zie analysis.utils.cop_energy.
        cop_days = await self.hass.async_add_executor_job(cop_energy, df_daily)
        average_cop = seasonal_cop(cop_days)
        average_cop_days = len(cop_days)

        # Step 6b: Rendement genormaliseerd op buitentemperatuur.
        #
        # De kale dag-COP is onbruikbaar om een wijziging aan te toetsen: hij
        # volgt vooral het weer. Deze maat zet elke stookdag af tegen wat de
        # installatie bij díe buitentemperatuur en in díe seizoenshelft normaal
        # presteerde, tegen een norm waar de beoordeelde dagen zelf niet in
        # zitten. Zie de toelichting boven in cop_performance.py.
        cop_performance = await self.hass.async_add_executor_job(
            calculate_cop_performance,
            df_daily if not df_daily.empty else None,
            DEFAULT_BIN_WIDTH,
            DEFAULT_MIN_DAYS_PER_BIN,
            config.get(CONF_PERFORMANCE_BASELINE_DATE) or None,
        )
        if cop_performance.rolling_30d is not None:
            _LOGGER.info(
                "COP-prestatie: %.3f over de laatste 30 stookdagen (t/m %s) — "
                "norm uit %d stookdagen%s",
                cop_performance.rolling_30d, cop_performance.latest_date,
                cop_performance.reference_days,
                (
                    f" vóór {cop_performance.baseline_date}"
                    if cop_performance.norm_frozen
                    else " (nog niet bevroren: te weinig historie)"
                ),
            )
            if cop_performance.delta_pct is not None:
                _LOGGER.info(
                    "COP-prestatie vóór/ná %s: %+.1f%% over %d van %d "
                    "stookdagen (alleen dezelfde periode van het jaar) — %s",
                    cop_performance.baseline_date, cop_performance.delta_pct,
                    cop_performance.after.days,
                    cop_performance.after_days_total,
                    (
                        "buiten de ruis"
                        if cop_performance.delta_significant
                        else "nog niet van toeval te onderscheiden"
                    ),
                )
            elif cop_performance.after_days_total:
                _LOGGER.info(
                    "COP-prestatie: %d stookdagen ná %s, maar geen daarvan valt "
                    "in dezelfde periode van het jaar als de norm — geen oordeel",
                    cop_performance.after_days_total,
                    cop_performance.baseline_date,
                )

        # Collect data availability stats
        cache_stats = await async_get_cache_stats(self.hass)
        knee_stats = self._knee_store.get_stats()
        computed_data_stats = {
            "daily_days": len(df_daily) if not df_daily.empty else 0,
            "hourly_hours": len(df_hourly) if not df_hourly.empty else 0,
            # Waarvan zoveel uit de recorder, omdat de cloud ze niet had.
            "hourly_recorder_hours": df_hourly.attrs.get("recorder_hours", 0),
            # Per ingestelde energieteller of hij per uur, per dag of niet meetelt.
            "energy_counters": df_hourly.attrs.get("energy_counters", {}),
            "minute_minutes": len(df_ha_merged) if df_ha_merged is not None and not df_ha_merged.empty else 0,
            "throttle_excluded_minutes": (
                df_ha_merged.attrs.get("throttle_excluded_minutes", 0)
                if df_ha_merged is not None else 0
            ),
            # Welke entity hoeveel minuten leverde, plus het gemiddelde verschil
            # met de primaire bron waar ze elkaar overlappen. Zo is in de
            # diagnose-sensor te zien dát er gestitcht is, en of de bronnen het
            # onderling eens waren.
            "temp_sources": (
                df_ha_merged.attrs.get("temp_sources", {})
                if df_ha_merged is not None else {}
            ),
            "power_sources": (
                df_ha_merged.attrs.get("power_sources", {})
                if df_ha_merged is not None else {}
            ),
            "source_offsets": (
                df_ha_merged.attrs.get("source_offsets", {})
                if df_ha_merged is not None else {}
            ),
            "cache_days": cache_stats["total_days"],
            "cache_oldest": cache_stats["oldest_date"],
            "cache_newest": cache_stats["newest_date"],
            "knee_store_days": knee_stats["total_days"],
            "knee_store_points": knee_stats["total_points"],
            "knee_store_oldest": knee_stats["oldest_date"],
            "knee_store_newest": knee_stats["newest_date"],
        }

        # Determine whether the run actually produced usable results. A run
        # can finish cleanly yet compute nothing when there is no heating data
        # to fit — typically a fresh install in summer or missing source
        # sensors. In that case "completed" is misleading (it reads as "click
        # succeeded"), so flag it as "no_data" instead. Any single usable
        # headline output is enough to count as a real result.
        has_output = (
            stooklijn_result.knee_temperature is not None
            or stooklijn_result.slope_local is not None
            or stooklijn_result.slope_api is not None
            or stooklijn_result.slope_optimal is not None
            or heat_loss_hp.heat_loss_coefficient is not None
            or average_cop is not None
        )
        analysis_status = "completed" if has_output else "no_data"

        # Assemble results
        self.data = QuattStooklijnData(
            stooklijn=stooklijn_result,
            heat_loss_hp=heat_loss_hp,
            heat_loss_gas=heat_loss_gas,
            average_cop=average_cop,
            average_cop_days=average_cop_days,
            cop_performance=cop_performance,
            last_analysis=datetime.now(timezone.utc),
            analysis_status=analysis_status,
            data_stats=computed_data_stats,
        )

        if has_output:
            _LOGGER.info("Quatt Stooklijn analysis completed")
        else:
            # Not a failure — the run finished cleanly, there simply was no
            # heating data yet to fit (e.g. summer / fresh install). Logged at
            # info so it doesn't read as something to act on.
            _LOGGER.info(
                "Quatt Stooklijn analysis completed with no heating data yet "
                "to fit; status=no_data"
            )
        return self.data
