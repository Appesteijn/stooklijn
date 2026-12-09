"""Shared helpers for Quatt Stooklijn sensor and switch entities."""

from __future__ import annotations

from collections import deque
import math
from datetime import datetime

from .const import (
    DEFROST_HOLD_AFTER_MIN,
    DEFROST_HOLD_MAX_MIN,
    DEFROST_LOOKBACK_MIN,
    DEFROST_RECOVERED_K,
    DEFROST_TRANSIT_MIN,
    DOMAIN,
    FLOW_SMOOTHING_TAU_MIN,
    MIN_FLOW_LPH,
    NOMINAL_FLOW_LPH,
    STARTUP_WARMUP_MIN,
)


def get_device_info(entry_id: str) -> dict:
    """Standard device info dict for all Quatt entities."""
    return {
        "identifiers": {(DOMAIN, entry_id)},
        "name": "Quatt Warmteanalyse",
        "manufacturer": "Quatt",
        "model": "Warmteanalyse",
    }


def is_energy_unit(unit: str) -> bool:
    """Wh, kWh, MWh: een tellerstand, geen vermogen (Tweakers 22-11-2026:
    ``today_energy`` en ``lifetime_energy`` werden stilzwijgend als W gelezen)."""
    return unit.strip().lower() in ("wh", "kwh", "mwh")


def power_unit_factor(unit: str | None) -> float:
    """Omrekenfactor naar W voor een vermogenseenheid (W, kW, MW).

    Alles wat geen kW of MW is, telt als 1: W, maar ook °C, L/h of geen
    eenheid. Zo kan elke meting erdoor zonder dat de aanroeper eerst hoeft te
    weten of het een vermogen is.
    """
    u = str(unit or "").strip().lower()
    if u == "kw":
        return 1000.0
    if u == "mw":
        return 1_000_000.0
    return 1.0


# Een thermostaat als climate-entiteit (Honeywell/Resideo, Tado, Nest, ...)
# heeft geen losse sensoren: de state is de modus ("heat"), de kamertemperatuur
# en het setpoint staan in de attributen. Welke van de twee gelezen wordt, hangt
# af van de rol, dus die geeft de aanroeper mee.
CLIMATE_DOMAIN = "climate"
CLIMATE_ROOM = "current_temperature"
CLIMATE_SETPOINT = "setpoint"


def is_climate(entity_id: str | None) -> bool:
    return isinstance(entity_id, str) and entity_id.startswith(f"{CLIMATE_DOMAIN}.")


def _climate_float(state, climate_attr: str) -> float | None:
    """Kamertemperatuur of setpoint uit de attributen van een climate-entiteit.

    Het setpoint is ``temperature``; in ``heat_cool`` is dat leeg en geldt de
    ondergrens ``target_temp_low``, de stookgrens. Staat de thermostaat uit,
    dan is er geen setpoint, en valt de aanroeper terug zoals bij een sensor
    zonder waarde. Bewust niet de state lezen: "heat" is geen getal.
    """
    if state is None or str(state.state).lower() in ("unknown", "unavailable", ""):
        return None
    attrs = getattr(state, "attributes", None) or {}
    keys = ("temperature", "target_temp_low") if climate_attr == CLIMATE_SETPOINT else (climate_attr,)
    for key in keys:
        raw = attrs.get(key)
        if raw is None or isinstance(raw, bool):
            continue
        try:
            value = float(raw)
        except (ValueError, TypeError):
            continue
        if math.isfinite(value):
            return value
    return None


def get_float_state(
    hass, entity_id: str, *, climate_attr: str = CLIMATE_ROOM,
) -> float | None:
    """Read a float value from a HA entity state.

    Vermogen komt altijd in W terug: de hele integratie rekent in W, maar
    lang niet elke warmtepompintegratie meet in W. Een sensor in kW werd t/m
    v0.10.7-beta.29 als W gelezen, een factor 1000 te laag.

    Een climate-entiteit levert ``climate_attr``: standaard de
    kamertemperatuur, met ``CLIMATE_SETPOINT`` het setpoint.
    """
    state = hass.states.get(entity_id)
    if is_climate(entity_id):
        return _climate_float(state, climate_attr)
    if state is None or state.state in ("unknown", "unavailable", "None", ""):
        return None
    try:
        value = float(state.state)
    except (ValueError, TypeError):
        return None
    # float("nan") en float("inf") slagen gewoon. Een sensor die "nan"
    # doorgeeft, zette het stooklijnadvies op 55,0 °C met status "advies"
    # (min(55, nan) is 55) en het 1R1C blijvend op NaN.
    if not math.isfinite(value):
        return None
    attrs = getattr(state, "attributes", None) or {}
    return value * power_unit_factor(attrs.get("unit_of_measurement"))


def get_effective_flow(flow_lph: float | None) -> float:
    """Return flow rate with fallback to nominal when HP is off or unavailable."""
    if flow_lph is not None and flow_lph >= MIN_FLOW_LPH:
        return flow_lph
    return NOMINAL_FLOW_LPH


class FlowSmoother:
    """Gladgestreken debiet voor de aanvoeradviezen, één per installatie.

    De adviezen rekenen aanvoer = retour + vraag / (1,16 × debiet). Na elke
    pompstart loopt het debiet een paar minuten op vanaf ~200 l/h, en met dat
    momentane getal werd het temperatuurverschil vier keer te groot. Wat telt is
    het debiet waarmee de pomp normaal draait.

    Daarom een tijdgebaseerd gemiddelde (``FLOW_SMOOTHING_TAU_MIN``) dat alleen
    meetelt zolang de pomp draait, en als effectief debiet het hoogste van het
    momentane en dat gemiddelde. Een vaste vervangwaarde (bijvoorbeeld 800 l/h
    onder een grens) zou een installatie die normaal op 500 l/h draait
    structureel verkeerd doorrekenen; het gemiddelde past zich aan elk systeem
    aan. Het hoogste van de twee, zodat een debiet dat stijgt meteen meetelt.
    """

    def __init__(
        self,
        tau_minutes: float = FLOW_SMOOTHING_TAU_MIN,
        warmup_minutes: float = STARTUP_WARMUP_MIN,
    ) -> None:
        self._tau_s = tau_minutes * 60.0
        self._warmup_s = warmup_minutes * 60.0
        # Start van de huidige draaiperiode: na een gemeten stilstand, of de
        # eerste meting na een herstart als de pomp dan al draait. Of die net
        # gestart is, is dan onbekend; dan telt hij als opstarten. Tweakers
        # 08-12-2026: HA herstartte terwijl de pomp aanging (retour 20,4),
        # het advies rekende op de koude retour en schreef 29 °C, de CiC hing
        # een half uur op 27-28 °C en de kamer zakte 0,4 K. Het hoogste van
        # retour en afgiftemodel kost bij een pomp die al lang draait hooguit
        # de afwijking van het afgiftemodel (~0,4 K), 90 minuten lang.
        self._running_since: datetime | None = None
        self._seen_stop = False
        self._seen_any = False
        self._average: float | None = None
        # Laatste draaiende meting: die geldt tot de volgende (nulde-orde-houd).
        self._prev_flow: float | None = None
        self._prev_at: datetime | None = None

    @property
    def average(self) -> float | None:
        """Het gemiddelde debiet tijdens draaien, of None als er nog niets is."""
        return self._average

    def update(self, flow_lph: float | None, now: datetime) -> None:
        """Verwerk een meting. Vaker aanroepen met dezelfde waarde is onschadelijk."""
        if self._prev_flow is not None and self._prev_at is not None:
            dt = (now - self._prev_at).total_seconds()
            if dt > 0 and self._average is not None:
                alpha = 1.0 - math.exp(-dt / self._tau_s)
                self._average += alpha * (self._prev_flow - self._average)
        if flow_lph is not None and flow_lph >= MIN_FLOW_LPH:
            if self._average is None:
                self._average = float(flow_lph)
            if self._running_since is None and (self._seen_stop or not self._seen_any):
                self._running_since = now
            self._seen_any = True
            self._prev_flow, self._prev_at = float(flow_lph), now
        else:
            if flow_lph is not None:
                self._seen_any = True
                # Alleen een gemeten stilstand. Een sensor die even wegvalt is
                # geen stop, en de start erna geen koude start.
                self._seen_stop = True
                self._running_since = None
            # Stilstand telt niet mee: na de herstart begint het tellen opnieuw
            # vanaf de eerste draaiende meting, niet vanaf de laatste van vóór.
            self._prev_flow = self._prev_at = None

    def warming_up(self, now: datetime) -> bool:
        """Draait de pomp korter dan ``STARTUP_WARMUP_MIN`` na een stilstand
        (of na de eerste meting sinds een herstart)?

        Dan is de retour nog water dat stilstond, en zegt
        ``retour + vraag / (1,16 · debiet)`` te weinig; zie ``supply_temp_for``.
        """
        if self._running_since is None:
            return False
        return (now - self._running_since).total_seconds() < self._warmup_s

    def effective(self, flow_lph: float | None) -> float:
        """Het debiet waarmee een advies hoort te rekenen."""
        if flow_lph is not None and flow_lph >= MIN_FLOW_LPH:
            if self._average is None:
                return float(flow_lph)
            return max(float(flow_lph), self._average)
        # Pomp staat stil: het normale debiet van déze installatie, en pas als
        # dat nog onbekend is het nominale.
        return self._average if self._average is not None else NOMINAL_FLOW_LPH


class ReturnHold:
    """De retour waar een aanvoeradvies mee rekent, met ontdooiingen eruit.

    Een advies is ``retour + vraag / (1,16 · debiet)``. Tijdens en na een
    ontdooiing is de retour afgekoeld water dat de warmtepomp er zelf uit heeft
    gehaald, en dan zakte het advies mee terwijl het huis niets anders nodig
    had. Wie het advies volgt (de max-water-bijsturing leest het eens per half
    uur) kreeg dan een plafond dat net na het ontdooien knijpt.

    Daarom: bij een ontdooiing de hoogste retour van de minuten ervoor vasthouden
    (``DEFROST_LOOKBACK_MIN``), en rekenen met de hoogste van die waarde en de
    gemeten retour. Losgelaten als de retour hersteld is, als de laatste
    ontdooiing ``DEFROST_HOLD_AFTER_MIN`` voorbij is, of na
    ``DEFROST_HOLD_MAX_MIN``. Nooit lager dan gemeten: een retour die echt
    stijgt telt meteen mee.

    Eén per installatie, gedeeld door alle adviezen, zoals ``FlowSmoother``.
    Vaker aanroepen op hetzelfde moment verandert niets.
    """

    def __init__(
        self,
        lookback_min: float = DEFROST_LOOKBACK_MIN,
        after_min: float = DEFROST_HOLD_AFTER_MIN,
        max_min: float = DEFROST_HOLD_MAX_MIN,
        recovered_k: float = DEFROST_RECOVERED_K,
        transit_min: float = DEFROST_TRANSIT_MIN,
    ) -> None:
        self._lookback_s = lookback_min * 60.0
        self._transit_s = transit_min * 60.0
        self._after_s = after_min * 60.0
        self._max_s = max_min * 60.0
        self._recovered_k = recovered_k
        # Retourmetingen buiten een ontdooiing, nieuwste achteraan.
        self._recent: deque[tuple[datetime, float]] = deque()
        self._held: float | None = None
        self._since: datetime | None = None
        self._last_defrost: datetime | None = None

    @property
    def held(self) -> float | None:
        """De vastgehouden retour, of None als er niets wordt vastgehouden."""
        return self._held

    def update(self, t_return: float | None, defrosting: bool, now: datetime) -> None:
        """Verwerk de toestand van nu."""
        if defrosting:
            self._last_defrost = now
            if self._held is None:
                values = [v for _, v in self._recent]
                if t_return is not None:
                    values.append(t_return)
                if values:
                    self._held = max(values)
                    self._since = now
            elif t_return is not None and t_return > self._held:
                # De vlag gaat ~6 minuten vóór de omkering aan, en in die
                # minuten stijgt de retour soms nog. Koud water is altijd
                # lager, dus alleen omhoog en alleen zolang de ontdooiing loopt.
                self._held = t_return
            return

        if self._held is not None:
            since_defrost = (now - self._last_defrost).total_seconds()
            # Het koude water moet nog rond: vlak na het einde staat de retour
            # nog op de oude waarde, en dat is geen herstel.
            recovered = (
                since_defrost >= self._transit_s
                and t_return is not None
                and t_return >= self._held - self._recovered_k
            )
            quiet = since_defrost >= self._after_s
            too_old = (now - self._since).total_seconds() >= self._max_s
            if not (recovered or quiet or too_old):
                return
            self._held = self._since = None
            # Wat er tijdens het vasthouden binnenkwam was afgekoeld water.
            self._recent.clear()

        if t_return is not None:
            self._recent.append((now, t_return))
        while self._recent and (now - self._recent[0][0]).total_seconds() > self._lookback_s:
            self._recent.popleft()

    def effective(self, t_return: float | None) -> float | None:
        """De retour voor het advies. None blijft None: geen meting is geen meting."""
        if t_return is None or self._held is None:
            return t_return
        return max(t_return, self._held)


def resolve_own_entity_id(
    hass, platform: str, entry_id: str, unique_suffix: str
) -> str | None:
    """Zoek de entity-ID van een eigen entiteit op via de entity registry.

    Een hardcoded entity-ID breekt zodra de gebruiker de entiteit hernoemt of
    een tweede config-entry aanmaakt; de unique_id blijft wel stabiel. Geeft
    None terug als de entiteit (nog) niet bestaat — bijvoorbeeld omdat de
    bijbehorende optie uitstaat.
    """
    from homeassistant.helpers import entity_registry as er

    return er.async_get(hass).async_get_entity_id(
        platform, DOMAIN, f"{entry_id}_{unique_suffix}"
    )
