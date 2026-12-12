"""Warmtevraag met de zon van de dag: schaduwmeting, stuurt niets.

De gepubliceerde warmtevraag is ``U · (T_nulpunt − T_buiten)`` met één vast
nulpunt. Gemeten op het testhuis (20-10 t/m 11-12-2026, 53 stookdagen) schuift
dat nulpunt met de zon van de dag: 18,4 °C op een donkere dag, 15,2 °C op een
zonnige. Deze module houdt bij wat het had gescheeld als de vraag de
zonverwachting had gekend:

    vraag = U · (T_0 − T_buiten) − k · zon         [zon in kWh/m² per dag]

U staat vast op de warmteverliesanalyse; ``T_0`` en ``k`` komen uit de
voorafgaande dagen.

**Er worden dagen bewaard, geen voorspellingen** (zoals ``shadow_forecast``):
per dag de zon die de avond ervóór verwacht werd, de laatste verwachting, de
geleverde warmte, de buitentemperatuur en het nulpunt van dat moment. Elke
score wordt daaruit opnieuw berekend, en leert voor een dag alleen van de dagen
ervóór. Zo kan een variant er later bij zonder opnieuw te meten.

Drie ijkpunten, want het verschil met de vaste vraag bewijst nog niets:

* ``vast``: het nulpunt dat echt gepubliceerd werd;
* ``zonder_zon``: hetzelfde leren, maar zonder zon. Het verschil met
  ``met_zon`` is wat de zon kennen oplevert, en niet het bijleren;
* ``zon_achteraf``: met de laatste verwachting van de dag zelf. Wint die wel en
  ``met_zon`` niet, dan ligt het aan de verwachting en niet aan het idee.

De geleverde warmte bevat ook wat de kamerterm van de regelaar deed. Dat maakt
de meting niet schoon: ze zegt hoeveel dichter de vraag bij de levering had
gelegen, niet hoeveel comfort dat oplevert.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta
import math

from ..const import MIN_HEATING_WATTS
from .solar_forecast_log import SolarForecastLog

#: Zo lang blijven dagen bewaard: een heel jaar, zodat twee voorjaren te
#: vergelijken zijn.
KEEP_DAYS = 400
#: Leren van de laatste zoveel dagen: lang genoeg voor spreiding in de zon, kort
#: genoeg om de stand van de zon over het seizoen te volgen. Niet gemeten.
LEARN_DAYS = 60
#: Minder stookdagen: nog geen uitspraak.
MIN_LEARN_DAYS = 14
#: Een dag telt pas met zoveel uurwaarden. Op een zomertijddag zijn er 23, en de
#: laatste stempel (24:00) valt buiten de ophaling.
MIN_HOURS = 22
#: Terugvullen uit het uurlogboek: alleen verwachtingen van minstens zoveel uur
#: vooruit. Korter is bijna een meting en zou de score te mooi maken.
SEED_MIN_LEAD = 6


def _num(value) -> float | None:
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def day_sums(
    hours: Iterable[tuple[datetime, float | None]]
) -> dict[date, float]:
    """Zon per lokale dag (kWh/m²) uit (begin van het uur in lokale tijd, W/m²)."""
    total: dict[date, float] = {}
    count: dict[date, int] = {}
    for start, value in hours:
        v = _num(value)
        if v is None:
            continue
        day = start.date()
        total[day] = total.get(day, 0.0) + max(0.0, v) / 1000.0
        count[day] = count.get(day, 0) + 1
    return {d: s for d, s in total.items() if count[d] >= MIN_HOURS}


@dataclass
class Day:
    """Wat er van één dag bekend is."""

    sun_ahead: float | None = None      # verwacht, vóór het begin van de dag
    sun_latest: float | None = None     # laatste verwachting
    heat_w: float | None = None         # gemiddeld geleverd
    temp: float | None = None           # gemiddelde buitentemperatuur
    zero_point: float | None = None     # het gepubliceerde nulpunt
    seeded: bool = False                # zon teruggevuld uit het uurlogboek

    @property
    def measured(self) -> bool:
        return self.heat_w is not None and self.temp is not None


@dataclass(frozen=True)
class Fit:
    """``T_0`` en ``k``; ``watt_per_kwh`` is 0 voor de variant zonder zon."""

    zero_point: float           # °C bij een dag zonder zon
    watt_per_kwh: float         # W minder vraag per kWh/m² zon
    max_sun: float              # zonnigste dag waarvan geleerd is
    days: int

    def effective_zero_point(self, u: float, sun: float) -> float:
        # Niet doortrekken: zonniger dan ooit geleerd telt als de zonnigste dag.
        return self.zero_point - self.watt_per_kwh * min(sun, self.max_sun) / u

    def demand(self, u: float, temp: float, sun: float) -> float:
        return u * max(0.0, self.effective_zero_point(u, sun) - temp)


def fit(samples: list[tuple[float, float, float]], u: float, with_sun: bool = True) -> Fit | None:
    """Leer uit (zon, warmte, buitentemperatuur) van stookdagen, met U vast."""
    n = len(samples)
    if n < MIN_LEARN_DAYS or u <= 0:
        return None
    sun = [s for s, _h, _t in samples]
    total = [h + u * t for _s, h, t in samples]
    mean_s, mean_y = sum(sun) / n, sum(total) / n
    k = 0.0
    if with_sun:
        var = sum((s - mean_s) ** 2 for s in sun)
        if var > 1e-6:
            k = -sum((s - mean_s) * (y - mean_y) for s, y in zip(sun, total)) / var
        # Zon die de vraag verhoogt bestaat niet; dat is ruis.
        k = max(0.0, k)
    return Fit((mean_y + k * mean_s) / u, k, max(sun), n)


def _stats(errors: list[float]) -> dict:
    n = len(errors)
    if not n:
        return {"dagen": 0}
    return {
        "dagen": n,
        "fout_w": round(sum(abs(e) for e in errors) / n),
        "afwijking_w": round(sum(errors) / n),
    }


VARIANTS = ("vast", "zonder_zon", "met_zon", "zon_achteraf")


class SolarDemandLog:
    """De dagen waarop de schaduwmeting leert en scoort."""

    def __init__(self) -> None:
        self.days: dict[date, Day] = {}

    def __len__(self) -> int:
        return len(self.days)

    # -- vastleggen --------------------------------------------------------

    def record_forecast(
        self, today: date, sums: Mapping[date, float], zero_point: float | None
    ) -> bool:
        """Leg een ophaling vast. Geeft True als er iets veranderde.

        ``sun_ahead`` verandert alleen zolang de dag nog moet beginnen; wat er
        om middernacht staat is de voorspelling waarop gescoord wordt.
        """
        changed = False
        for day, value in sums.items():
            value = round(float(value), 3)
            if day < today:
                continue
            slot = self.days.setdefault(day, Day())
            before = (slot.sun_ahead, slot.sun_latest, slot.zero_point)
            slot.sun_latest = value
            if day > today:
                slot.sun_ahead = value
                slot.seeded = False
            if zero_point is not None and (day > today or slot.zero_point is None):
                slot.zero_point = round(float(zero_point), 2)
            changed |= before != (slot.sun_ahead, slot.sun_latest, slot.zero_point)
        return changed

    def record_measured(self, today: date, rows: Iterable[Mapping]) -> bool:
        """Neem de geleverde warmte per dag over uit de warmteverliesanalyse.

        Alleen dagen waarvan al zon bekend is: zonder zon valt er niets te
        scoren. De lopende dag telt niet.
        """
        changed = False
        for row in rows or ():
            try:
                day = date.fromisoformat(str(row["date"])[:10])
            except (KeyError, TypeError, ValueError):
                continue
            heat, temp = _num(row.get("heat")), _num(row.get("temp"))
            slot = self.days.get(day)
            if slot is None or day >= today or heat is None or temp is None:
                continue
            if (slot.heat_w, slot.temp) != (heat, temp):
                slot.heat_w, slot.temp = heat, temp
                changed = True
        return changed

    def seed(
        self,
        log: SolarForecastLog,
        today: date,
        local: Callable[[float], datetime],
        zero_point: float | None,
    ) -> int:
        """Vul dagen van vóór deze meting uit het uurlogboek van de verwachtingen.

        Dat logboek gaat twaalf uur vooruit, dus de middag van een dag is er
        hooguit vroeg in de ochtend verwacht: iets beter dan de avond ervóór.
        Daarom gemerkt als ``seeded``. Dagen die er al staan blijven.
        """
        ahead: list[tuple[datetime, float | None]] = []
        latest: list[tuple[datetime, float | None]] = []
        for start in log.hours():
            when = local(start)
            lead, value = log.earliest(start) or (None, None)
            if lead is not None and lead >= SEED_MIN_LEAD:
                ahead.append((when, value))
            latest.append((when, log.latest(start)))
        sums, sums_latest = day_sums(ahead), day_sums(latest)
        added = 0
        for day, value in sums.items():
            if day >= today or day in self.days:
                continue
            self.days[day] = Day(
                sun_ahead=round(value, 3),
                sun_latest=round(sums_latest.get(day, value), 3),
                zero_point=round(float(zero_point), 2) if zero_point is not None else None,
                seeded=True,
            )
            added += 1
        return added

    def prune(self, today: date) -> None:
        first = today - timedelta(days=KEEP_DAYS)
        self.days = {d: v for d, v in self.days.items() if d >= first}

    # -- rekenen -----------------------------------------------------------

    def fit_before(self, day: date, u: float, kind: str = "met_zon") -> Fit | None:
        """Wat er vóór ``day`` geleerd kon zijn.

        Alleen stookdagen: op een dag zonder warmtevraag zegt 0 W niet hoeveel
        zon er over was. Scoren doet zo'n dag wel mee.
        """
        samples = []
        first = day - timedelta(days=LEARN_DAYS)
        for d in sorted(self.days):
            slot = self.days[d]
            if not first <= d < day or not slot.measured:
                continue
            sun = slot.sun_latest if kind == "zon_achteraf" else slot.sun_ahead
            if sun is None or slot.heat_w < MIN_HEATING_WATTS:
                continue
            samples.append((sun, slot.heat_w, slot.temp))
        return fit(samples, u, with_sun=kind != "zonder_zon")

    def sun_for(self, day: date) -> tuple[float, bool] | None:
        """(zon, van tevoren verwacht) voor de vraag van ``day``."""
        slot = self.days.get(day)
        if slot is None:
            return None
        if slot.sun_ahead is not None:
            return slot.sun_ahead, True
        return (slot.sun_latest, False) if slot.sun_latest is not None else None

    def score(self, u: float) -> dict:
        """Voorspelde min geleverde warmte per variant, over dezelfde dagen."""
        rows = []
        for day in sorted(self.days):
            slot = self.days[day]
            # Koelen (negatief) is geen warmtevraag.
            if not slot.measured or slot.heat_w < 0 or slot.zero_point is None:
                continue
            if slot.sun_ahead is None or slot.sun_latest is None:
                continue
            fits = {k: self.fit_before(day, u, k) for k in VARIANTS[1:]}
            if any(f is None for f in fits.values()):
                continue
            demand = {"vast": u * max(0.0, slot.zero_point - slot.temp)}
            for name, f in fits.items():
                sun = slot.sun_latest if name == "zon_achteraf" else slot.sun_ahead
                demand[name] = f.demand(u, slot.temp, sun)
            # Zomer: niemand vraagt iets en er komt niets. Dat is geen succes.
            if slot.heat_w < MIN_HEATING_WATTS and max(demand.values()) < MIN_HEATING_WATTS:
                continue
            rows.append((day, slot, demand))

        def block(selection: list) -> dict:
            return {
                name: _stats([dem[name] - s.heat_w for _d, s, dem in selection])
                for name in VARIANTS
            }

        suns = sorted(s.sun_latest for _d, s, _dem in rows)
        median = suns[len(suns) // 2] if suns else None
        months: dict[str, list] = {}
        for row in rows:
            months.setdefault(row[0].strftime("%Y-%m"), []).append(row)
        return {
            "dagen": len(rows),
            "waarvan_teruggevuld": sum(1 for _d, s, _dem in rows if s.seeded),
            "alle": block(rows),
            "donker": block([r for r in rows if r[1].sun_latest < median]),
            "zonnig": block([r for r in rows if r[1].sun_latest >= median]),
            "per_maand": {m: block(sel) for m, sel in months.items()},
            "laatste_dagen": [
                {
                    "datum": d.isoformat(),
                    "zon_verwacht": s.sun_ahead,
                    "zon_laatst": s.sun_latest,
                    "geleverd_w": round(s.heat_w),
                    **{f"{name}_w": round(dem[name]) for name in VARIANTS},
                }
                for d, s, dem in rows[-30:]
            ],
        }

    # -- opslag ------------------------------------------------------------

    def to_dict(self) -> dict:
        return {
            "days": {
                d.isoformat(): [
                    s.sun_ahead, s.sun_latest, s.heat_w, s.temp, s.zero_point, s.seeded,
                ]
                for d, s in sorted(self.days.items())
            }
        }

    @classmethod
    def from_dict(cls, data: Mapping | None) -> SolarDemandLog:
        out = cls()
        days = data.get("days") if isinstance(data, Mapping) else None
        for key, row in (days.items() if isinstance(days, Mapping) else ()):
            try:
                day = date.fromisoformat(key)
                ahead, latest, heat, temp, zero, seeded = row
            except (TypeError, ValueError):
                continue
            out.days[day] = Day(
                _num(ahead), _num(latest), _num(heat), _num(temp), _num(zero), bool(seeded)
            )
        return out
