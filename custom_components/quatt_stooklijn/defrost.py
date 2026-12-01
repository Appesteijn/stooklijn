"""Ontdooiingen tellen, met buitentemperatuur en luchtvochtigheid erbij.

Tweakers 29-11-2026: "waarom wordt het aantal defrosts niet getoond, dat is een
van de belangrijkste maten voor de prestatie" en "luchtvochtigheid bepaalt het
aantal defrosts". Rijp ontstaat op de buitenunit als de verdamper onder 0 °C en
onder het dauwpunt van de lucht zit; de meeste ontdooiingen vallen daardoor
rond −2 tot +5 °C met vochtige lucht, niet bij droge vorst.

Herkennen gaat zoals in ``ReturnHold`` (CLAUDE.md, "Ontdooiingen horen niet in
het advies"): een ontdooivlag van Quatt of OpenQuatt, óf een thermisch vermogen
onder ``DEFROST_POWER_W``. Op het testhuis ving het vermogen 128 van 128
ontdooiingen; de Quatt-vlag stond een week uit. Bij een duo telt een ontdooiing
van beide units tegelijk als één.

Per ontdooiing: duur en de warmte die de pomp uit het water haalde (het
negatieve thermische vermogen). Geen "deel van de draaitijd": de vlag staat
~6 minuten vóór de omkering aan terwijl de pomp nog levert, en bij een duo
draait de andere unit door. Testhuis 28/29-11 (24 uur, −2,4 °C): 49
ontdooiingen, mediaan 8,5 min, 1,6 kWh = 1,3 % van de geleverde warmte; de
vlag gaat uit vóór het negatieve vermogen, alleen de vlag gaf 0,2 kWh. Per uur: draaiminuten, geleverde warmte,
gemiddelde buitentemperatuur en luchtvochtigheid. Daaruit de kaart: per dag,
en per buitentemperatuur en vochtigheid het aantal ontdooiingen per draaiuur.
Per draaiuur, want bij kou draait de pomp meer uren en ontdooit hij dus vaker,
ook als het per uur niet erger wordt.

De luchtvochtigheid komt uit een eigen buitensensor (optie), anders uit het
attribuut ``humidity`` van de weer-entity.
"""

from __future__ import annotations

import logging
import math
from datetime import datetime, timedelta, tzinfo

from homeassistant.components.sensor import (
    ENTITY_ID_FORMAT,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.helpers.entity import async_generate_entity_id
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
import homeassistant.util.dt as dt_util

from .const import (
    CONF_OUTDOOR_HUMIDITY_ENTITY,
    CONF_POWER_ENTITY,
    CONF_TEMP_ENTITIES,
    CONF_WEATHER_ENTITY,
    DOMAIN,
)
from .discovery import ROLE_OUTDOOR_TEMP, ROLE_TOTAL_POWER
from .helpers import get_device_info, get_float_state
from .sources import async_source_entity

_LOGGER = logging.getLogger(__name__)

#: Een gat tussen twee monsters langer dan dit wordt niet ingevuld (herstart,
#: onbereikbare bron): beter een paar minuten te weinig dan een uur verzonnen.
SAMPLE_MAX_GAP_S = 180.0
#: Twee ontdooiperiodes met minder dan dit ertussen zijn één ontdooiing. De
#: vlag kan kort uitvallen, en het vermogen gaat rond de omkering even boven
#: de drempel.
MERGE_GAP_S = 120.0
#: Boven dit thermisch vermogen draait de pomp (een ontdooiing telt ook als
#: draaien: hij hoort bij het draaien).
RUNNING_W = 500.0
#: Zo lang blijven ontdooiingen en uurregels bewaard.
KEEP_DAYS = 90
#: Dagen op de kaart.
DAYS_SHOWN = 30
#: Een uur telt mee in de tabel als de pomp er minstens zo lang in draaide.
TABLE_MIN_RUN_S = 1800.0
#: En een vak in de tabel pas vanaf zoveel draaiuren.
TABLE_MIN_HOURS = 5.0
#: Buitentemperatuur in vakken van zoveel K.
TABLE_T_STEP = 2.0
#: Grenzen van de vochtvakken (%).
TABLE_RH_EDGES = (75.0, 85.0, 95.0)


def dew_point(t_c: float | None, rh_pct: float | None) -> float | None:
    """Dauwpunt (Magnus), of None."""
    if t_c is None or rh_pct is None or not 0 < rh_pct <= 100:
        return None
    a, b = 17.62, 243.12
    g = math.log(rh_pct / 100.0) + a * t_c / (b + t_c)
    return round(b * g / (a - g), 1)


def _hour(ts: float) -> int:
    return int(ts // 3600) * 3600


def _rh_band(rh: float) -> str:
    lo = None
    for edge in TABLE_RH_EDGES:
        if rh < edge:
            return f"<{edge:.0f}" if lo is None else f"{lo:.0f}–{edge:.0f}"
        lo = edge
    return f"≥{TABLE_RH_EDGES[-1]:.0f}"


class DefrostTracker:
    """Ontdooiingen en uurregels uit monsters (tijd, ontdooit, vermogen, weer)."""

    def __init__(self) -> None:
        #: ``{"start": ts, "end": ts | None, "kwh": float}``, oudste eerst.
        self.events: list[dict] = []
        #: uur (UTC-seconden) → sommen; zie ``_bucket``.
        self.hours: dict[int, dict] = {}
        self._last_ts: float | None = None
        self._last_def = False
        self._last_power: float | None = None

    # -- invoer -----------------------------------------------------------

    def _bucket(self, ts: float) -> dict:
        return self.hours.setdefault(_hour(ts), {
            "run_s": 0.0, "def_s": 0.0, "starts": 0, "kwh_def": 0.0,
            "kwh_heat": 0.0, "t_sum": 0.0, "t_n": 0, "rh_sum": 0.0, "rh_n": 0,
        })

    def sample(
        self,
        ts: float,
        defrosting: bool,
        power_w: float | None,
        t_out: float | None = None,
        rh: float | None = None,
    ) -> bool:
        """Verwerk een monster. True als er een ontdooiing begon of eindigde."""
        changed = False
        last = self._last_ts
        if last is not None and 0 < ts - last <= SAMPLE_MAX_GAP_S:
            # De toestand van het vorige monster gold tot nu (linker rechthoek).
            dt = ts - last
            b = self._bucket(last)
            p = self._last_power
            if self._last_def:
                b["def_s"] += dt
                if p is not None and p < 0:
                    kwh = -p * dt / 3.6e6
                    b["kwh_def"] += kwh
                    if self.events and self.events[-1]["end"] is None:
                        self.events[-1]["kwh"] += kwh
            if self._last_def or (p is not None and p > RUNNING_W):
                b["run_s"] += dt
            if p is not None and p > 0:
                b["kwh_heat"] += p * dt / 3.6e6
        elif last is not None and self._last_def and self.events and self.events[-1]["end"] is None:
            # Gat in de meting midden in een ontdooiing: sluit hem op het
            # laatste moment dat we hem zagen.
            self.events[-1]["end"] = last
            changed = True

        open_event = bool(self.events) and self.events[-1]["end"] is None
        if defrosting and not open_event:
            prev = self.events[-1] if self.events else None
            if prev is not None and ts - prev["end"] <= MERGE_GAP_S:
                prev["end"] = None
            else:
                self.events.append({"start": ts, "end": None, "kwh": 0.0})
                self._bucket(ts)["starts"] += 1
            changed = True
        elif not defrosting and open_event:
            self.events[-1]["end"] = ts
            changed = True

        b = self._bucket(ts)
        if t_out is not None and math.isfinite(t_out):
            b["t_sum"] += t_out
            b["t_n"] += 1
        if rh is not None and math.isfinite(rh):
            b["rh_sum"] += rh
            b["rh_n"] += 1
        self._last_ts, self._last_def, self._last_power = ts, defrosting, power_w
        return changed

    def prune(self, now_ts: float) -> None:
        cutoff = now_ts - KEEP_DAYS * 86400
        self.events = [e for e in self.events if (e["end"] or now_ts) >= cutoff]
        for h in [h for h in self.hours if h < cutoff]:
            del self.hours[h]

    # -- opslag -----------------------------------------------------------

    def to_dict(self) -> dict:
        return {
            "events": [
                {"start": e["start"], "end": e["end"], "kwh": round(e["kwh"], 4)}
                for e in self.events
            ],
            "hours": {str(h): {k: (round(v, 4) if isinstance(v, float) else v)
                               for k, v in b.items()}
                      for h, b in self.hours.items()},
            "last_ts": self._last_ts,
            "last_def": self._last_def,
        }

    @classmethod
    def from_dict(cls, data: dict | None) -> DefrostTracker:
        t = cls()
        if not isinstance(data, dict):
            return t
        for e in data.get("events") or []:
            try:
                t.events.append({"start": float(e["start"]),
                                 "end": None if e.get("end") is None else float(e["end"]),
                                 "kwh": float(e.get("kwh") or 0.0)})
            except (KeyError, TypeError, ValueError):
                continue
        for h, b in (data.get("hours") or {}).items():
            try:
                t.hours[int(h)] = {**t._bucket(int(h)), **b}
            except (TypeError, ValueError):
                continue
        # Een ontdooiing die openstond bij het stoppen: dicht op het laatste
        # monster. Bij het opstarten weten we niet hoe lang hij nog liep.
        last = data.get("last_ts")
        if t.events and t.events[-1]["end"] is None:
            t.events[-1]["end"] = float(last) if last is not None else t.events[-1]["start"]
        return t

    # -- uitlezen ---------------------------------------------------------

    @staticmethod
    def _minutes(e: dict, now_ts: float) -> float:
        return ((e["end"] if e["end"] is not None else now_ts) - e["start"]) / 60.0

    def summary(self, since_ts: float, until_ts: float, now_ts: float) -> dict:
        """Ontdooiingen en uren in [since, until)."""
        evs = [e for e in self.events if since_ts <= e["start"] < until_ts]
        hrs = [b for h, b in self.hours.items() if since_ts <= h < until_ts]
        run_s = sum(b["run_s"] for b in hrs)
        heat = sum(b["kwh_heat"] for b in hrs)
        kwh_def = sum(b["kwh_def"] for b in hrs)
        t_n = sum(b["t_n"] for b in hrs)
        rh_n = sum(b["rh_n"] for b in hrs)
        return {
            "aantal": len(evs),
            "minuten": round(sum(self._minutes(e, now_ts) for e in evs), 1),
            "warmte_kwh": round(kwh_def, 2),
            "draaiuren": round(run_s / 3600.0, 1),
            "geleverd_kwh": round(heat, 1),
            "warmte_pct": round(100.0 * kwh_def / heat, 1) if heat > 0 else None,
            "per_draaiuur": round(len(evs) / (run_s / 3600.0), 2) if run_s >= 3600 else None,
            "buiten_c": round(sum(b["t_sum"] for b in hrs) / t_n, 1) if t_n else None,
            "vocht_pct": round(sum(b["rh_sum"] for b in hrs) / rh_n) if rh_n else None,
        }

    def per_day(self, now: datetime, tz: tzinfo, days: int = DAYS_SHOWN) -> list[dict]:
        """Per lokale dag, nieuwste eerst; alleen dagen met gegevens."""
        today = now.astimezone(tz).replace(hour=0, minute=0, second=0, microsecond=0)
        out = []
        now_ts = now.timestamp()
        for i in range(days):
            start = today - timedelta(days=i)
            # Lokale middernacht van de volgende dag, ook over een zomertijdwissel.
            end = (start + timedelta(days=1, hours=3)).replace(hour=0)
            s = self.summary(start.timestamp(), end.timestamp(), now_ts)
            if s["draaiuren"] == 0 and s["aantal"] == 0 and s["buiten_c"] is None:
                continue
            out.append({"datum": start.date().isoformat(), **s})
        return out

    def table(self, since_ts: float) -> list[dict]:
        """Ontdooiingen per draaiuur, per buitentemperatuur en vochtigheid."""
        cells: dict[tuple[float, str], list[float]] = {}
        for h, b in self.hours.items():
            if h < since_ts or b["run_s"] < TABLE_MIN_RUN_S or not b["t_n"] or not b["rh_n"]:
                continue
            t = b["t_sum"] / b["t_n"]
            rh = b["rh_sum"] / b["rh_n"]
            key = (math.floor(t / TABLE_T_STEP) * TABLE_T_STEP, _rh_band(rh))
            cell = cells.setdefault(key, [0.0, 0.0])
            cell[0] += b["starts"]
            cell[1] += b["run_s"] / 3600.0
        rows = []
        for (t_lo, band), (starts, hours) in sorted(cells.items()):
            if hours < TABLE_MIN_HOURS:
                continue
            rows.append({
                "buiten": f"{t_lo:.0f} tot {t_lo + TABLE_T_STEP:.0f}",
                "vocht": band,
                "per_draaiuur": round(starts / hours, 2),
                "draaiuren": round(hours, 1),
            })
        return rows

    def last_event(self, now_ts: float, tz: tzinfo) -> dict | None:
        if not self.events:
            return None
        e = self.events[-1]
        return {
            "start": datetime.fromtimestamp(e["start"], tz).isoformat(),
            "bezig": e["end"] is None,
            "minuten": round(self._minutes(e, now_ts), 1),
            "warmte_kwh": round(e["kwh"], 3),
        }


# --------------------------------------------------------------------------- #
#  Terugblik uit de recorder                                                   #
# --------------------------------------------------------------------------- #

#: Zover terug bij de eerste start. De recorder bewaart ruwe states standaard
#: tien dagen (``purge_keep_days``); wat er niet meer is, komt er niet.
BACKFILL_DAYS = 10
#: Stap bij het naspelen: dezelfde als live.
BACKFILL_STEP_S = 30.0


class _Cursor:
    """Waarde van een stapfunctie ``[(ts, waarde), ...]`` op oplopende tijden."""

    def __init__(self, series):
        self._s = sorted(series or [], key=lambda p: p[0])
        self._i = -1

    def at(self, ts: float):
        s = self._s
        while self._i + 1 < len(s) and s[self._i + 1][0] <= ts:
            self._i += 1
        return s[self._i][1] if self._i >= 0 else None


def replay_history(
    start_ts: float,
    end_ts: float,
    power: list,
    flags: list[list],
    t_out: list | None = None,
    rh: list | None = None,
    step_s: float = BACKFILL_STEP_S,
) -> DefrostTracker:
    """Speel recorderhistorie na in een nieuwe tracker, op dezelfde regels als
    live: ontdooien = een vlag aan óf vermogen onder ``DEFROST_POWER_W``.

    Elke reeks is ``[(ts, waarde)]``; vermogen en temperaturen als float of
    None (onbekend), vlaggen als bool. Een ontdooiing die op ``end_ts`` nog
    loopt, wordt daar gesloten.
    """
    from .const import DEFROST_POWER_W

    tracker = DefrostTracker()
    p_cur, t_cur, rh_cur = _Cursor(power), _Cursor(t_out), _Cursor(rh)
    flag_curs = [_Cursor(f) for f in flags]
    ts = start_ts
    while ts < end_ts:
        p = p_cur.at(ts)
        defrosting = any(c.at(ts) for c in flag_curs) or (
            p is not None and p < DEFROST_POWER_W)
        tracker.sample(ts, defrosting, p, t_cur.at(ts), rh_cur.at(ts))
        ts += step_s
    if tracker.events and tracker.events[-1]["end"] is None:
        tracker.events[-1]["end"] = ts - step_s
    tracker._last_ts = None
    return tracker


def merge_before(history: DefrostTracker, live: DefrostTracker) -> None:
    """Zet de terugblik vóór de live gegevens (``live`` wordt aangevuld).

    De tijdvakken sluiten op elkaar aan: uren die in beide voorkomen worden
    opgeteld. Eindigt de terugblik met een ontdooiing die live meteen
    doorloopt, dan is dat er één, niet twee.
    """
    events = list(history.events)
    live_events = list(live.events)
    if events and live_events and events[-1]["end"] is not None and (
        live_events[0]["start"] - events[-1]["end"] <= MERGE_GAP_S
    ):
        first = live_events.pop(0)
        events[-1] = {"start": events[-1]["start"], "end": first["end"],
                      "kwh": events[-1]["kwh"] + first["kwh"]}
        bucket = live.hours.get(_hour(first["start"]))
        if bucket is not None and bucket["starts"] > 0:
            bucket["starts"] -= 1
    live.events = events + live_events
    for h, b in history.hours.items():
        if h not in live.hours:
            live.hours[h] = dict(b)
            continue
        target = live.hours[h]
        for k, v in b.items():
            target[k] = target.get(k, 0) + v


# --------------------------------------------------------------------------- #
#  Sensor                                                                      #
# --------------------------------------------------------------------------- #

#: Hoe vaak er gemeten wordt. Een ontdooiing duurt ~8 minuten; op 30 s klopt
#: begin en duur tot op een halve minuut.
SAMPLE_INTERVAL = timedelta(seconds=30)
#: Uitgestelde opslag tussen twee ontdooiingen (de uurregels lopen door).
SAVE_DELAY_S = 300
#: De state (en dus de kaart) om de zoveel tikken bijwerken: 10 × 30 s.
STATE_EVERY_TICKS = 10
STORAGE_VERSION = 1


def _float(v) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _fetch_history(hass, start, end, power_e, temp_e, flag_es, rh_e, weather_e) -> dict:
    """Recorderhistorie als reeksen ``[(ts, waarde)]``; in de executor."""
    from homeassistant.components.recorder.history import (
        get_significant_states,
        state_changes_during_period,
    )

    def changes(entity_id):
        if not entity_id:
            return []
        rows = state_changes_during_period(
            hass, start, end, entity_id, no_attributes=True
        ).get(entity_id, [])
        return [(r.last_changed.timestamp(), r.state) for r in rows]

    rh: list = [(t, _float(v)) for t, v in changes(rh_e)]
    if not any(v is not None for _, v in rh) and weather_e:
        # Luchtvochtigheid is een attribuut van de weer-entity: alleen alle
        # states (ook zonder statewissel) dragen hem.
        rows = get_significant_states(
            hass, start, end, [weather_e], significant_changes_only=False
        ).get(weather_e, [])
        rh = [(r.last_updated.timestamp(), _float((r.attributes or {}).get("humidity")))
              for r in rows]
    return {
        "power": [(t, _float(v)) for t, v in changes(power_e)],
        "t_out": [(t, _float(v)) for t, v in changes(temp_e)],
        "flags": [[(t, v == "on") for t, v in changes(e)] for e in flag_es],
        "rh": rh,
    }


class QuattDefrostSensor(SensorEntity):
    """Ontdooiingen vandaag; per dag en per weer in de attributen."""

    _attr_has_entity_name = True
    _attr_translation_key = "defrosts"
    _attr_icon = "mdi:snowflake-melt"
    # Telt op over de dag en begint om middernacht opnieuw: de statistiek
    # leest dat als een reset, en geeft zo een som per dag/week/maand.
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    # Alleen het aantal hoort in de recorder; de rest verandert elke meting en
    # is groot (30 dagen, de tabel).
    _unrecorded_attributes = frozenset({
        "vandaag", "laatste_24_uur", "laatste_7_dagen", "laatste", "nu",
        "per_dag", "per_buiten_en_vocht", "terugblik",
    })

    def __init__(self, hass, coordinator, entry) -> None:
        self._coordinator = coordinator
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_defrosts"
        self._attr_device_info = get_device_info(entry.entry_id)
        self.entity_id = async_generate_entity_id(
            ENTITY_ID_FORMAT, "quatt_warmteanalyse_ontdooiingen", hass=hass
        )
        self._store = Store(hass, STORAGE_VERSION, f"{DOMAIN}.defrosts_{entry.entry_id}")
        self._tracker = DefrostTracker()
        self._loaded = False
        self._now: dict = {}
        #: Uitkomst van de terugblik; None = nog niet gedaan.
        self._backfill: dict | None = None

    # -- bronnen ----------------------------------------------------------

    def _cfg(self) -> dict:
        return {**self._entry.data, **self._entry.options}

    def _power(self) -> float | None:
        entity = async_source_entity(
            self.hass, self._entry.entry_id, ROLE_TOTAL_POWER,
            config=self._cfg(), conf_key=CONF_POWER_ENTITY,
        )
        return get_float_state(self.hass, entity) if entity else None

    def _outdoor(self) -> float | None:
        entity = async_source_entity(
            self.hass, self._entry.entry_id, ROLE_OUTDOOR_TEMP,
            config=self._cfg(), conf_key=CONF_TEMP_ENTITIES,
        )
        return get_float_state(self.hass, entity) if entity else None

    def _humidity(self) -> tuple[float | None, str | None]:
        """Buitenluchtvochtigheid (%) en waar hij vandaan komt."""
        cfg = self._cfg()
        own = cfg.get(CONF_OUTDOOR_HUMIDITY_ENTITY)
        if own:
            value = get_float_state(self.hass, own)
            if value is not None and 0 < value <= 100:
                return value, own
        weather = cfg.get(CONF_WEATHER_ENTITY)
        state = self.hass.states.get(weather) if weather else None
        if state is not None:
            try:
                value = float((state.attributes or {}).get("humidity"))
            except (TypeError, ValueError):
                value = None
            if value is not None and 0 < value <= 100:
                return value, weather
        return None, None

    # -- lifecycle --------------------------------------------------------

    def _snapshot(self) -> dict:
        return {**self._tracker.to_dict(), "terugblik": self._backfill}

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        stored = await self._store.async_load() or {}
        self._tracker = DefrostTracker.from_dict(stored)
        self._backfill = stored.get("terugblik")
        self._loaded = True
        self.async_on_remove(
            async_track_time_interval(self.hass, self._async_tick, SAMPLE_INTERVAL)
        )
        if self._backfill is None:
            self.hass.async_create_background_task(
                self._async_backfill(), f"{DOMAIN} ontdooiingen terugblik"
            )
        self.async_write_ha_state()

    async def _async_backfill(self) -> None:
        """Eén keer: de laatste ``BACKFILL_DAYS`` uit de recorder naspelen.

        Gaat mis (recorder nog niet klaar, database op slot), dan volgende
        start opnieuw; de live teller loopt intussen gewoon.
        """
        from homeassistant.components.recorder import get_instance

        # Laat: sensor.py importeert deze module.
        from .sensor import _defrost_entities

        end = dt_util.utcnow()
        start = end - timedelta(days=BACKFILL_DAYS)
        cfg = self._cfg()
        power_e = async_source_entity(
            self.hass, self._entry.entry_id, ROLE_TOTAL_POWER,
            config=cfg, conf_key=CONF_POWER_ENTITY,
        )
        temp_e = async_source_entity(
            self.hass, self._entry.entry_id, ROLE_OUTDOOR_TEMP,
            config=cfg, conf_key=CONF_TEMP_ENTITIES,
        )
        flag_es = list(_defrost_entities(self.hass, self._coordinator, self._entry))
        rh_e = cfg.get(CONF_OUTDOOR_HUMIDITY_ENTITY) or None
        weather_e = cfg.get(CONF_WEATHER_ENTITY) or None
        if not power_e and not flag_es:
            self._backfill = {"reden": "geen vermogen en geen ontdooivlag"}
            await self._store.async_save(self._snapshot())
            return
        try:
            series = await get_instance(self.hass).async_add_executor_job(
                _fetch_history, self.hass, start, end,
                power_e, temp_e, flag_es, rh_e, weather_e,
            )
            history = await self.hass.async_add_executor_job(
                replay_history, start.timestamp(), end.timestamp(),
                series["power"], series["flags"], series["t_out"], series["rh"],
            )
        except Exception:  # noqa: BLE001
            _LOGGER.warning("Ontdooiingen: terugblik uit de recorder mislukt", exc_info=True)
            return
        merge_before(history, self._tracker)
        self._tracker.prune(end.timestamp())
        first = min((t for t, _ in series["power"]), default=None)
        self._backfill = {
            "van": dt_util.utc_from_timestamp(max(first, start.timestamp())).isoformat()
            if first is not None else None,
            "tot": end.isoformat(),
            "ontdooiingen": len(history.events),
        }
        _LOGGER.info(
            "Ontdooiingen: terugblik uit de recorder, %d ontdooiingen sinds %s",
            len(history.events), self._backfill["van"],
        )
        await self._store.async_save(self._snapshot())
        self.async_write_ha_state()

    async def _async_tick(self, _now=None) -> None:
        # Laat: sensor.py importeert deze module.
        from .sensor import _defrosting

        now = dt_util.utcnow()
        try:
            defrosting = _defrosting(self.hass, self._coordinator, self._entry)
        except Exception:  # noqa: BLE001
            _LOGGER.debug("Ontdooitoestand niet te bepalen", exc_info=True)
            return
        t_out = self._outdoor()
        rh, source = self._humidity()
        self._now = {
            "buiten_c": round(t_out, 2) if t_out is not None else None,
            "vocht_pct": rh, "dauwpunt_c": dew_point(t_out, rh),
            "vochtbron": source,
        }
        changed = self._tracker.sample(now.timestamp(), defrosting, self._power(), t_out, rh)
        self._tracker.prune(now.timestamp())
        if changed:
            await self._store.async_save(self._snapshot())
        else:
            self._store.async_delay_save(self._snapshot, SAVE_DELAY_S)
        # Elke state-wissel is een rij in de recorder, ook als alleen de
        # attributen veranderen. Daarom: bij een begin of eind, en verder om
        # de STATE_EVERY_TICKS tikken.
        self._ticks = getattr(self, "_ticks", 0) + 1
        if changed or self._ticks >= STATE_EVERY_TICKS:
            self._ticks = 0
            self.async_write_ha_state()

    # -- weergave ---------------------------------------------------------

    def _today_start(self) -> datetime:
        return dt_util.now().replace(hour=0, minute=0, second=0, microsecond=0)

    @property
    def native_value(self) -> int | None:
        if not self._loaded:
            return None
        start = self._today_start().timestamp()
        return sum(1 for e in self._tracker.events if e["start"] >= start)

    @property
    def extra_state_attributes(self) -> dict:
        if not self._loaded:
            return {}
        now = dt_util.utcnow()
        now_ts = now.timestamp()
        tz = dt_util.get_default_time_zone()
        today = self._today_start()
        t = self._tracker
        return {
            "vandaag": t.summary(today.timestamp(), now_ts + 1, now_ts),
            "laatste_24_uur": t.summary(now_ts - 86400, now_ts + 1, now_ts),
            "laatste_7_dagen": t.summary(now_ts - 7 * 86400, now_ts + 1, now_ts),
            "laatste": t.last_event(now_ts, tz),
            "nu": self._now,
            "per_dag": t.per_day(now, tz),
            "per_buiten_en_vocht": t.table(now_ts - KEEP_DAYS * 86400),
            "terugblik": self._backfill,
        }
