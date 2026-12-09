"""Sensor "Sturingseffect": meet per instelling van de knoppen wat sturen oplevert.

Het rekenwerk staat in ``analysis/steering_effect.py``; hier alleen het
bemonsteren, het afsluiten van een dag en het bewaren.

Elke vijf minuten wordt vastgelegd hoe de knoppen staan — de max.
aanvoertemperatuur (uit, welke bron, of gepauzeerd omdat de warmtevraag Power
House aanstuurt), de geluidsniveaucompensatie (uit, of welke bron) en de
warmtevraagkoppeling naar OpenQuatt Power House — samen met kamer, setpoint,
buiten, stroom, warmte, gas, aanvoer en de ingestelde max. aanvoertemperatuur. Om middernacht wordt
de dag afgesloten met het aantal compressorstarts uit de starttelling.

De sensor stuurt niets. Hij is er om een keuze tussen bronnen te maken op
comfort en verbruik, niet op gelijkenis met wat de CiC zelf deed.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

from homeassistant.components.sensor import ENTITY_ID_FORMAT, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import async_generate_entity_id
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .advice_sources import is_fallback, valid_source
from .analysis.steering_effect import (
    BOILER_ASSIST,
    CEILING_TOLERANCE_K,
    COLD_K,
    DEFAULT_BASE_TEMP,
    FALLBACK_1R1C,
    KEEP_DAYS,
    PAUSED,
    MIN_DEGREE_DAYS,
    WARM_K,
    Day,
    Sample,
    config_key,
    config_label,
    counts_for_comparison,
    migrate_config,
    state_name,
    summarize,
)
from .ch_max_water import heat_demand_entity, max_water_paused
from .const import (
    SOURCE_NAMES,
    CONF_CH_MAX_WATER_ENABLED,
    CONF_CH_MAX_WATER_ENTITY,
    CONF_SOUND_LEVEL_ENABLED,
    CONF_SOUND_LEVEL_SOURCE,
    DEFAULT_SOUND_LEVEL_SOURCE,
    DOMAIN,
    MIN_FLOW_LPH,
)
from .discovery import (
    ROLE_BOILER_HEAT,
    ROLE_FLOW_RATE,
    ROLE_RETURN_TEMP,
    ROLE_INDOOR_TEMP,
    ROLE_OUTDOOR_TEMP,
    ROLE_POWER_INPUT,
    ROLE_SUPPLY_TEMP,
    ROLE_TOTAL_POWER,
    ROLE_CH_MAX_WATER,
    async_entity_has_value,
    async_heat_demand_link,
    async_openquatt_node_entities,
    async_quatt_hub,
    async_resolve_setting_entity,
)
from .helpers import get_device_info, get_float_state, resolve_own_entity_id
from .sources import ROLE_CONF_KEYS, async_source_entity, climate_attr_for

_LOGGER = logging.getLogger(__name__)

SAMPLE_INTERVAL = timedelta(minutes=5)
STORAGE_VERSION = 1
#: Uiterlijk zo lang na de eerste nieuwe meting wordt weggeschreven; bij het
#: afsluiten van HA meteen (final write van de Store).
SAVE_DELAY_S = 30 * 60
#: Zoveel afgesloten dagen staan in het attribuut ``dagen``.
DAYS_SHOWN = 14
#: Een balanspunt buiten dit bereik is geen huis maar een mislukte fit.
BASE_TEMP_RANGE = (8.0, 24.0)


class QuattSteeringEffectSensor(SensorEntity):
    """Wat de knoppen opleveren, per instelling. State: de instelling van nu."""

    _attr_has_entity_name = True
    _attr_translation_key = "steering_effect"
    _attr_icon = "mdi:scale-balance"
    # De lijsten zijn voor de kaart, niet voor de recorder: ze veranderen elke
    # vijf minuten en zouden de database bij elke meting een kopie geven.
    _unrecorded_attributes = frozenset({"vandaag", "dagen", "per_instelling"})

    def __init__(self, hass: HomeAssistant, coordinator, entry: ConfigEntry,
                 mpc_sensor=None, starts_sensor=None) -> None:
        self._coordinator = coordinator
        self._entry = entry
        self._mpc = mpc_sensor
        self._starts_sensor = starts_sensor
        self._attr_unique_id = f"{entry.entry_id}_steering_effect"
        self._attr_device_info = get_device_info(entry.entry_id)
        self.entity_id = async_generate_entity_id(
            ENTITY_ID_FORMAT, "quatt_warmteanalyse_sturingseffect", hass=hass
        )
        self._store = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.steering_effect_{entry.entry_id}"
        )
        self._days: list[dict] = []
        self._day: Day | None = None
        self._last_ts: datetime | None = None
        self._config_now: str | None = None
        # Voor de kaart "Sturing: wat past bij jouw installatie", bijgewerkt
        # bij elke meting (zie _sample).
        self._knobs: dict | None = None
        # De laatste meting met de stand van de knoppen, voor het meetlogboek
        # van de MPC-sensor (zie QuattMpcSensor._async_highres_sample).
        self.last_sample: Sample | None = None
        self.last_sample_at: datetime | None = None
        self.last_knob_states: tuple[str, str, bool] | None = None
        self._regelaar: str | None = None
        self._boiler_measured = False
        #: Opslaan pas na een geslaagde lezing, anders overschrijft de eerste
        #: opslag na een mislukte lezing maanden aan dagen met niets.
        self._loaded = False
        #: Er staat al een uitgestelde opslag klaar. Opnieuw inplannen zou de
        #: timer opschuiven, waardoor hij nooit afgaat.
        self._save_pending = False

    # -- levenscyclus ------------------------------------------------------

    async def async_added_to_hass(self) -> None:
        try:
            data = await self._store.async_load()
        except Exception:
            _LOGGER.warning(
                "Sturingseffect: opslag onleesbaar; er wordt niets weggeschreven",
                exc_info=True,
            )
            data = None
        else:
            self._loaded = True
        if isinstance(data, dict):
            self._days = [_migrated_record(r) for r in (data.get("days") or [])][-KEEP_DAYS:]
            if data.get("current"):
                try:
                    self._day = Day.from_dict(data["current"])
                except (KeyError, TypeError, ValueError):
                    self._day = None
                else:
                    _migrate_day(self._day)
            ts = data.get("last_ts")
            self._last_ts = dt_util.parse_datetime(ts) if ts else None

        self.async_on_remove(
            async_track_time_interval(self.hass, self._async_sample, SAMPLE_INTERVAL)
        )

    # -- meten -------------------------------------------------------------

    async def _async_sample(self, _now=None) -> None:
        now = dt_util.utcnow()
        today = dt_util.as_local(now).date().isoformat()
        minutes = SAMPLE_INTERVAL.total_seconds() / 60.0
        if self._day is None:
            self._day = Day(date=today)
        elif self._day.date != today:
            await self._async_close_day()
            self._day = Day(date=today)
        elif self._last_ts is not None:
            minutes = max(0.0, (now - self._last_ts).total_seconds() / 60.0)

        sample = self._sample()
        self.last_sample, self.last_sample_at = sample, now
        self._config_now = sample.config
        self._day.add(sample, minutes, MIN_FLOW_LPH)
        self._last_ts = now
        self._schedule_save()
        self.async_write_ha_state()

    def _sample(self) -> Sample:
        cfg = {**self._entry.data, **self._entry.options}
        demand = self._demand_link_active()
        max_water, ceiling = self._ceiling_state(cfg, demand)
        setpoint = None
        if self._mpc is not None:
            try:
                setpoint = self._mpc._resolve_room_setpoint()[0]
            except Exception:  # noqa: BLE001 — meten mag nooit de sensor breken
                setpoint = None
        sound = self._sound_state(cfg)
        self.last_knob_states = (max_water, sound, demand)
        self._knobs = {
            "max_aanvoertemperatuur": {"stand": max_water, "naam": state_name(max_water)},
            "soundslider": {"stand": sound, "naam": state_name(sound)},
            "warmtevraag_naar_openquatt": demand,
        }
        self._regelaar = self._controller_kind(cfg, demand)
        p_gas = self._value(ROLE_BOILER_HEAT, cfg)
        self._boiler_measured = p_gas is not None
        return Sample(
            config=config_key(max_water, sound, demand),
            t_indoor=self._value(ROLE_INDOOR_TEMP, cfg),
            setpoint=setpoint,
            t_outdoor=self._value(ROLE_OUTDOOR_TEMP, cfg),
            p_el_w=self._value(ROLE_POWER_INPUT, cfg),
            p_heat_w=self._value(ROLE_TOTAL_POWER, cfg),
            p_gas_w=p_gas,
            supply=self._value(ROLE_SUPPLY_TEMP, cfg),
            t_return=self._value(ROLE_RETURN_TEMP, cfg),
            ceiling=ceiling,
            flow_lph=self._value(ROLE_FLOW_RATE, cfg),
            base_temp=self._base_temp(),
        )

    def _value(self, role: str, cfg: dict) -> float | None:
        entity_id = async_source_entity(
            self.hass, self._entry.entry_id, role,
            config=cfg, conf_key=ROLE_CONF_KEYS.get(role),
        )
        if role == ROLE_INDOOR_TEMP:
            from .room_temperature import room_value

            return room_value(self.hass, self._entry.entry_id, entity_id)
        if not entity_id:
            return None
        return get_float_state(self.hass, entity_id, climate_attr=climate_attr_for(role))

    def _base_temp(self) -> float:
        """Graaddagbasis: het balanspunt van het huis, anders 18 °C."""
        data = getattr(self._coordinator, "data", None)
        bp = getattr(getattr(data, "heat_loss_hp", None), "balance_point", None)
        if isinstance(bp, (int, float)) and BASE_TEMP_RANGE[0] <= bp <= BASE_TEMP_RANGE[1]:
            return float(bp)
        return DEFAULT_BASE_TEMP

    # -- stand van de knoppen ---------------------------------------------

    def _demand_link_active(self) -> bool:
        """Stuurt de warmtevraag OpenQuatt Power House nu rechtstreeks aan?"""
        entity_id = heat_demand_entity(self.hass, self._entry.entry_id)
        if not async_entity_has_value(self.hass, entity_id):
            return False
        return async_heat_demand_link(self.hass, entity_id).active

    def _controller_kind(self, cfg: dict, demand: bool) -> str | None:
        """Welke regelaar de knoppen bedienen: ``cic``, ``openquatt``,
        ``openquatt_power_house`` of None als het niet vast te stellen is.

        "In Power House" is alleen zeker als de warmtevraag-koppeling actief
        is. OpenQuatt kan ook zonder die koppeling in Power House staan, maar
        dat meldt hij niet; dan blijft het ``openquatt`` en toont de kaart de
        algemene waarschuwing in plaats van een gok.
        """
        if demand:
            return "openquatt_power_house"
        entity = async_resolve_setting_entity(
            self.hass, cfg, CONF_CH_MAX_WATER_ENTITY, ROLE_CH_MAX_WATER
        )
        if not entity or not async_entity_has_value(self.hass, entity):
            return None
        if entity in async_openquatt_node_entities(self.hass):
            return "openquatt"
        if async_quatt_hub(self.hass, entity):
            return "cic"
        return None

    def _boiler_assists(self) -> bool | None:
        """Sprong de ketel de afgelopen twee weken bij? None zonder ketelmeting."""
        if not self._boiler_measured:
            return None
        records = list(self._days[-DAYS_SHOWN:])
        if self._day is not None:
            records.append(self._day.record(None))
        return sum(r.get("kwh_gas") or 0.0 for r in records) > 0.5

    def _ceiling_state(self, cfg: dict, demand: bool) -> tuple[str, float | None]:
        """Stand van de max. aanvoertemperatuur, en wat er nu op de regelaar staat."""
        if not cfg.get(CONF_CH_MAX_WATER_ENABLED, False):
            return "uit", None
        ctrl = self.hass.data.get(DOMAIN, {}).get(f"{self._entry.entry_id}_ch_max_water")
        if ctrl is None:
            return "uit", None
        if max_water_paused(self.hass, self._entry.entry_id):
            # Tijdelijk uit met de schakelaar: telt als "uit", ook voor
            # BalanceBias (die leert alleen als het advies het plafond stuurt).
            return "uit", None
        if demand:
            # De controller treedt dan terug (zie ChMaxWaterController._async_tick).
            return PAUSED, None
        limit_entity = ctrl.target_entity or ctrl._resolve_number_entity()
        ceiling = get_float_state(self.hass, limit_entity) if limit_entity else None
        if getattr(ctrl, "boiler_assist_active", False):
            # Eigen maximum terug voor ketelhulp: de eigen waarde van de gebruiker staat
            # erop, dus wel meten wat er staat, maar als eigen stand.
            return BOILER_ASSIST, ceiling
        return self._effective(ctrl._source), ceiling

    def _sound_state(self, cfg: dict) -> str:
        """Uit, of de bron van de compensatie. Alleen als de switch echt aan staat."""
        if not cfg.get(CONF_SOUND_LEVEL_ENABLED, False):
            return "uit"
        switch_id = resolve_own_entity_id(
            self.hass, "switch", self._entry.entry_id, "sound_level_compensation"
        )
        state = self.hass.states.get(switch_id) if isinstance(switch_id, str) else None
        if state is None or state.state != "on":
            return "uit"
        return self._effective(
            valid_source(cfg.get(CONF_SOUND_LEVEL_SOURCE), DEFAULT_SOUND_LEVEL_SOURCE)
        )

    def _effective(self, source: str) -> str:
        """De bron zoals hij nu werkelijk stuurt: 1R1C kan op MPC terugvallen."""
        if source == "1r1c" and is_fallback(self.hass, self._entry.entry_id, source):
            return FALLBACK_1R1C
        return source

    # -- dag afsluiten en bewaren -----------------------------------------

    def _starts(self, date: str, until: datetime | None = None) -> int | None:
        if self._starts_sensor is None:
            return None
        start = dt_util.start_of_local_day(datetime.fromisoformat(date).date())
        end = until or start + timedelta(days=1)
        try:
            return self._starts_sensor.starts_between(start, end)
        except Exception:  # noqa: BLE001
            return None

    async def _async_close_day(self) -> None:
        day = self._day
        if day is None or day.minutes <= 0:
            return
        self._days.append(day.record(self._starts(day.date)))
        self._days = self._days[-KEEP_DAYS:]
        _LOGGER.debug("Sturingseffect: dag %s afgesloten", day.date)
        if self._loaded:
            await self._store.async_save(self._snapshot())
            self._save_pending = False

    def _snapshot(self) -> dict:
        self._save_pending = False
        return {
            "days": self._days,
            "current": self._day.to_dict() if self._day else None,
            "last_ts": self._last_ts.isoformat() if self._last_ts else None,
        }

    def _schedule_save(self) -> None:
        if self._loaded and not self._save_pending:
            self._save_pending = True
            self._store.async_delay_save(self._snapshot, SAVE_DELAY_S)

    # -- tonen -------------------------------------------------------------

    # Bewaard wordt de sleutel (``config_key``); de naam ontstaat pas hier.
    # Zo blijft een hernoemde bron één groep in de geschiedenis.

    @property
    def native_value(self) -> str | None:
        return config_label(self._config_now) if self._config_now else None

    @property
    def extra_state_attributes(self) -> dict:
        vandaag = None
        if self._day is not None:
            vandaag = _labelled(self._day.record(self._starts(self._day.date, dt_util.utcnow())))
        return {
            "per_instelling": {
                config_label(key): stats for key, stats in summarize(self._days).items()
            },
            "vandaag": vandaag,
            "dagen": [_labelled(r) for r in self._days[-DAYS_SHOWN:]],
            "dagen_gemeten": len(self._days),
            # Voor de keuzehulp op het tabblad Systeem.
            "regelaar": self._regelaar,
            "knoppen": self._knobs,
            # De namen van alle bronnen, zodat de keuzehulp een bron kan noemen
            # die nu niet aanstaat zonder een eigen tabel (CLAUDE.md).
            "bron_namen": dict(SOURCE_NAMES),
            "ketel_springt_bij": self._boiler_assists(),
            "dagen_in_vergelijk": sum(1 for r in self._days if counts_for_comparison(r)),
            "drempels": {
                "te_koud_k": COLD_K,
                "te_warm_k": WARM_K,
                "max_aanvoer_marge_k": CEILING_TOLERANCE_K,
                "min_graaddagen": MIN_DEGREE_DAYS,
                "graaddag_basis_c": round(self._base_temp(), 1),
            },
        }


def _labelled(record: dict) -> dict:
    """Een dagverslag met de naam van de instelling in plaats van de sleutel."""
    return {**record, "instelling": config_label(record.get("instelling"))}


def _migrated_record(record: dict) -> dict:
    """Een bewaard dagverslag met de sleutel in plaats van het oude label."""
    if not isinstance(record, dict):
        return record
    return {**record, "instelling": migrate_config(record.get("instelling"))}


def _migrate_day(day: Day) -> None:
    """De lopende dag: zijn minuten per instelling onder de sleutel tellen."""
    merged: dict[str, float] = {}
    for label, minutes in day.config_minutes.items():
        key = migrate_config(label)
        merged[key] = merged.get(key, 0.0) + minutes
    day.config_minutes = merged
