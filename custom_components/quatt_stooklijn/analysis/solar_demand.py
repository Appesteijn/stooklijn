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

**Wind** (sinds v0.10.7-beta.38) loopt ernaast als eigen vraag, met een eigen
scoreblok (``wind_score``) over alleen de dagen waarvan ook de wind bekend is:

    vraag = ... + c · (wind − gemiddelde wind) · (20 °C − T_buiten)

Wind jaagt buitenlucht door kieren: het verlies groeit met wind én met het
temperatuurverschil. U bevat de gemiddelde wind al, daarom telt alleen de
afwijking daarvan. Geen gevoelstemperatuur: die formule is voor huid gemaakt en
geldt alleen onder 10 °C, en ``c`` is per huis te leren. Nagerekend op het
testhuis (216 dagen, 2025–2026, weer achteraf van De Bilt): fout 398 → 379 W
per dag, op de winderige helft 423 → 387 W. Met minder dan 25 leerdagen hielp wind
niet (473 → 485 W), vandaar ``MIN_LEARN_DAYS_WIND``.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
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
#: Met wind erbij zijn er meer dagen nodig: twee effecten die samen optreden
#: (donker weer is vaak winderig). Zie de kop van dit bestand.
MIN_LEARN_DAYS_WIND = 28
#: Binnentemperatuur voor het windverlies (°C). Een graad ernaast scheelt weinig:
#: de geleerde ``c`` vangt het op.
WIND_INDOOR_REF_C = 20.0
#: Een dag telt pas met zoveel uurwaarden. Op een zomertijddag zijn er 23, en de
#: laatste stempel (24:00) valt buiten de ophaling.
MIN_HOURS = 22
#: Terugvullen uit het uurlogboek: alleen verwachtingen van minstens zoveel uur
#: vooruit. Korter is bijna een meting en zou de score te mooi maken.
SEED_MIN_LEAD = 6

# -- het nulpunt van de gepubliceerde warmtevraag (``choose_zero_point``) -----

#: Over zoveel recente gescoorde dagen kiest de warmtevraag zijn nulpunt: kort
#: genoeg om van herfst naar winter mee te gaan (testhuis: nulpunt okt 15,8,
#: dec 19,0 bij dezelfde U), lang genoeg voor donkere én zonnige dagen.
RECENT_DAYS = 14
#: Minder gescoorde dagen in dat venster: het nulpunt van de regelaar blijft.
MIN_CHOICE_DAYS = 7
#: Een variant neemt het pas over als zijn fout zoveel kleiner is dan die van de
#: huidige keus: minstens 50 W, en minstens 10 % ervan. Zo wint een variant niet
#: op ruis, en wisselt de keus niet heen en weer bij bijna gelijke fouten.
CHOICE_MARGIN_W = 50.0
CHOICE_MARGIN_FRACTION = 0.10
#: Het gekozen nulpunt blijft binnen zoveel graden van dat van de regelaar.
#: Testhuis dec 2026: donkere dag 19,9 tegen 17,0, dus 3 K is net ruim.
MAX_ZERO_SHIFT_K = 3.0
#: Zo snel mag het gepubliceerde nulpunt bewegen. Per dag begrenzen zou de
#: zonverwachting uitdoven (die verandert om middernacht); per uur houdt het een
#: wissel of nieuwe dag bij ~280 W per uur, ruim binnen wat de firmware met haar
#: eigen slew-limiter aankan.
ZERO_RAMP_K_PER_HOUR = 1.0

#: De varianten waaruit gekozen wordt, van eenvoudig naar rijk. ``zon_achteraf``
#: hoort er niet bij: die kent de zon van de dag pas achteraf.
CHOICE_VARIANTS = ("vast", "zonder_zon", "met_zon")


def _num(value) -> float | None:
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def _per_day(
    hours: Iterable[tuple[datetime, float | None]]
) -> dict[date, tuple[float, int]]:
    """(som, aantal uren) per lokale dag, alleen dagen met genoeg uren."""
    total: dict[date, float] = {}
    count: dict[date, int] = {}
    for start, value in hours:
        v = _num(value)
        if v is None:
            continue
        day = start.date()
        total[day] = total.get(day, 0.0) + max(0.0, v)
        count[day] = count.get(day, 0) + 1
    return {d: (s, count[d]) for d, s in total.items() if count[d] >= MIN_HOURS}


def day_sums(
    hours: Iterable[tuple[datetime, float | None]]
) -> dict[date, float]:
    """Zon per lokale dag (kWh/m²) uit (begin van het uur in lokale tijd, W/m²)."""
    return {d: s / 1000.0 for d, (s, _n) in _per_day(hours).items()}


def day_means(
    hours: Iterable[tuple[datetime, float | None]]
) -> dict[date, float]:
    """Gemiddelde wind per lokale dag (m/s) uit (tijdstip in lokale tijd, m/s)."""
    return {d: s / n for d, (s, n) in _per_day(hours).items()}


@dataclass
class Day:
    """Wat er van één dag bekend is."""

    sun_ahead: float | None = None      # verwacht, vóór het begin van de dag
    sun_latest: float | None = None     # laatste verwachting
    heat_w: float | None = None         # gemiddeld geleverd
    temp: float | None = None           # gemiddelde buitentemperatuur
    zero_point: float | None = None     # het gepubliceerde nulpunt
    seeded: bool = False                # zon teruggevuld uit het uurlogboek
    wind_ahead: float | None = None     # m/s, verwacht vóór het begin van de dag
    wind_latest: float | None = None    # m/s, laatste verwachting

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


def _wind_drive(wind: float, mean_wind: float, temp: float) -> float:
    """Afwijkende wind maal temperatuurverschil (m/s · K)."""
    return (wind - mean_wind) * max(0.0, WIND_INDOOR_REF_C - temp)


@dataclass(frozen=True)
class WindFit:
    """Zon en wind samen geleerd, met U vast."""

    zero_point: float           # °C bij een dag zonder zon en met gemiddelde wind
    watt_per_kwh: float         # W minder vraag per kWh/m² zon
    watt_per_k_ms: float        # W/K meer verlies per m/s wind
    mean_wind: float            # m/s over de leerdagen
    max_sun: float
    min_wind: float
    max_wind: float
    days: int

    def demand(self, u: float, temp: float, sun: float, wind: float) -> float:
        # Niet doortrekken buiten wat geleerd is, net als bij de zon.
        wind = min(max(wind, self.min_wind), self.max_wind)
        return max(0.0, (
            u * (self.zero_point - temp)
            - self.watt_per_kwh * min(sun, self.max_sun)
            + self.watt_per_k_ms * _wind_drive(wind, self.mean_wind, temp)
        ))


def fit_wind(
    samples: list[tuple[float, float, float, float]], u: float
) -> WindFit | None:
    """Leer uit (zon, wind, warmte, buitentemperatuur) van stookdagen."""
    n = len(samples)
    if n < MIN_LEARN_DAYS_WIND or u <= 0:
        return None
    sun = [s for s, _w, _h, _t in samples]
    winds = [w for _s, w, _h, _t in samples]
    mean_wind = sum(winds) / n
    drive = [_wind_drive(w, mean_wind, t) for _s, w, _h, t in samples]
    total = [h + u * t for _s, _w, h, t in samples]
    ms, md, my = sum(sun) / n, sum(drive) / n, sum(total) / n

    def cov(a: list[float], ma: float, b: list[float], mb: float) -> float:
        return sum((x - ma) * (y - mb) for x, y in zip(a, b))

    ss, dd = cov(sun, ms, sun, ms), cov(drive, md, drive, md)
    sd = cov(sun, ms, drive, md)
    sy, dy = cov(sun, ms, total, my), cov(drive, md, total, my)
    # Elk effect alleen: het antwoord als het andere de verkeerde kant op wijst.
    k = max(0.0, -sy / ss) if ss > 1e-6 else 0.0
    c = max(0.0, dy / dd) if dd > 1e-6 else 0.0
    det = ss * dd - sd * sd
    if det > 1e-6 * ss * dd:
        k2, c2 = (dy * sd - sy * dd) / det, (dy * ss - sy * sd) / det
        if k2 >= 0 and c2 >= 0:
            k, c = k2, c2
        elif c2 < 0:
            # Wind die warmte oplevert bestaat niet: dan alleen zon.
            c = 0.0
        else:
            k = 0.0
    elif ss > 1e-6:
        # Zon en wind niet te scheiden: niets aan de wind toeschrijven.
        c = 0.0
    return WindFit(
        (my + k * ms - c * md) / u, k, c, mean_wind,
        max(sun), min(winds), max(winds), n,
    )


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
#: Varianten van het windblok. ``met_zon`` leert daar van dezelfde dagen als de
#: windvariant, anders meet het verschil ook het aantal leerdagen.
WIND_VARIANTS = ("met_zon", "met_zon_en_wind", "wind_achteraf")


class SolarDemandLog:
    """De dagen waarop de schaduwmeting leert en scoort."""

    def __init__(self) -> None:
        self.days: dict[date, Day] = {}

    def __len__(self) -> int:
        return len(self.days)

    def copy(self) -> SolarDemandLog:
        """Een kopie om buiten de event loop mee te rekenen.

        ``Day`` wordt ter plekke bijgewerkt (``record_measured``), dus de dagen
        zelf worden ook gekopieerd, niet alleen de dict.
        """
        out = SolarDemandLog()
        out.days = {d: replace(s) for d, s in self.days.items()}
        return out

    # -- vastleggen --------------------------------------------------------

    def record_forecast(
        self,
        today: date,
        sums: Mapping[date, float],
        zero_point: float | None,
        winds: Mapping[date, float] | None = None,
    ) -> bool:
        """Leg een ophaling vast. Geeft True als er iets veranderde.

        ``sun_ahead`` verandert alleen zolang de dag nog moet beginnen; wat er
        om middernacht staat is de voorspelling waarop gescoord wordt. Voor de
        wind geldt hetzelfde; ontbreekt die, dan blijft staan wat er stond.
        """
        changed = False
        for day, value in sums.items():
            value = round(float(value), 3)
            if day < today:
                continue
            slot = self.days.setdefault(day, Day())
            before = replace(slot)
            slot.sun_latest = value
            if day > today:
                slot.sun_ahead = value
                slot.seeded = False
            if zero_point is not None and (day > today or slot.zero_point is None):
                slot.zero_point = round(float(zero_point), 2)
            wind = _num((winds or {}).get(day))
            if wind is not None:
                slot.wind_latest = round(wind, 2)
                if day > today:
                    slot.wind_ahead = slot.wind_latest
            changed |= before != slot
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

    def _wind_samples(
        self, day: date, kind: str
    ) -> list[tuple[float, float, float, float]]:
        first = day - timedelta(days=LEARN_DAYS)
        return [
            (
                s.sun_ahead,
                s.wind_latest if kind == "wind_achteraf" else s.wind_ahead,
                s.heat_w,
                s.temp,
            )
            for d, s in sorted(self.days.items())
            if first <= d < day
            and s.measured
            and s.heat_w >= MIN_HEATING_WATTS
            and None not in (s.sun_ahead, s.wind_ahead, s.wind_latest)
        ]

    def wind_fit_before(
        self, day: date, u: float, kind: str = "met_zon_en_wind"
    ) -> WindFit | None:
        """Als ``fit_before``, met de wind erbij."""
        return fit_wind(self._wind_samples(day, kind), u)

    def wind_days(self, day: date) -> int:
        """Stookdagen met een windverwachting waarvan ``day`` kan leren."""
        return len(self._wind_samples(day, "met_zon_en_wind"))

    def wind_for(self, day: date) -> tuple[float, bool] | None:
        """(wind in m/s, van tevoren verwacht) voor de vraag van ``day``."""
        slot = self.days.get(day)
        if slot is None:
            return None
        if slot.wind_ahead is not None:
            return slot.wind_ahead, True
        return (slot.wind_latest, False) if slot.wind_latest is not None else None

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
            # De laatste RECENT_DAYS gescoorde dagen: hierop kiest de
            # warmtevraag zijn nulpunt (``choose_zero_point``).
            "recent": block(rows[-RECENT_DAYS:]),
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

    def wind_score(self, u: float) -> dict:
        """Voegt wind iets toe aan de zon? Alle varianten over dezelfde dagen.

        Staat los van ``score``: de wind wordt later gemeten dan de zon, en mag
        de dagen van die meting niet verminderen.
        """
        rows = []
        for day in sorted(self.days):
            slot = self.days[day]
            if not slot.measured or slot.heat_w < 0:
                continue
            if None in (slot.sun_ahead, slot.wind_ahead, slot.wind_latest):
                continue
            ahead = self.wind_fit_before(day, u)
            after = self.wind_fit_before(day, u, "wind_achteraf")
            sun_only = fit(
                [(s, h, t) for s, _w, h, t in self._wind_samples(day, "met_zon_en_wind")], u
            )
            if ahead is None or after is None or sun_only is None:
                continue
            demand = {
                "met_zon": sun_only.demand(u, slot.temp, slot.sun_ahead),
                "met_zon_en_wind": ahead.demand(
                    u, slot.temp, slot.sun_ahead, slot.wind_ahead),
                "wind_achteraf": after.demand(
                    u, slot.temp, slot.sun_ahead, slot.wind_latest),
            }
            if slot.heat_w < MIN_HEATING_WATTS and max(demand.values()) < MIN_HEATING_WATTS:
                continue
            rows.append((day, slot, demand))

        def block(selection: list) -> dict:
            return {
                name: _stats([dem[name] - s.heat_w for _d, s, dem in selection])
                for name in WIND_VARIANTS
            }

        winds = sorted(s.wind_latest for _d, s, _dem in rows)
        median = winds[len(winds) // 2] if winds else None
        months: dict[str, list] = {}
        for row in rows:
            months.setdefault(row[0].strftime("%Y-%m"), []).append(row)
        return {
            "dagen": len(rows),
            "alle": block(rows),
            "rustig": block([r for r in rows if r[1].wind_latest < median]),
            "winderig": block([r for r in rows if r[1].wind_latest >= median]),
            "per_maand": {m: block(sel) for m, sel in months.items()},
            "laatste_dagen": [
                {
                    "datum": d.isoformat(),
                    "wind_verwacht": s.wind_ahead,
                    "wind_laatst": s.wind_latest,
                    "geleverd_w": round(s.heat_w),
                    **{f"{name}_w": round(dem[name]) for name in WIND_VARIANTS},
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
            },
            # Apart en niet als extra kolommen: een oudere versie verwacht er zes
            # en zou na een downgrade alle dagen weggooien.
            "wind": {
                d.isoformat(): [s.wind_ahead, s.wind_latest]
                for d, s in sorted(self.days.items())
                if s.wind_latest is not None
            },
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
        winds = data.get("wind") if isinstance(data, Mapping) else None
        for key, row in (winds.items() if isinstance(winds, Mapping) else ()):
            try:
                slot = out.days.get(date.fromisoformat(key))
                ahead, latest = row
            except (TypeError, ValueError):
                continue
            if slot is not None:
                slot.wind_ahead, slot.wind_latest = _num(ahead), _num(latest)
        return out


@dataclass(frozen=True)
class Refit:
    """Alles wat de schaduwsensor opnieuw uitrekent als er een dag of U bijkomt."""

    fit: Fit | None
    fit_no_sun: Fit | None
    score: dict
    fit_wind: WindFit | None
    wind_score: dict


def refit(log: SolarDemandLog, day: date, u: float) -> Refit:
    """Modellen en scores voor ``day``. Voor de executor: met een vol logboek
    (``KEEP_DAYS``) kosten de twee scores samen 0,4–0,7 s, want ze leren voor
    elke gescoorde dag een model uit de 60 dagen ervoor. Geef een kopie mee
    (``SolarDemandLog.copy``); het origineel verandert op de event loop.
    """
    return Refit(
        fit=log.fit_before(day, u),
        fit_no_sun=log.fit_before(day, u, "zonder_zon"),
        score=log.score(u),
        fit_wind=log.wind_fit_before(day, u),
        wind_score=log.wind_score(u),
    )


# -- het nulpunt van de gepubliceerde warmtevraag ------------------------------


@dataclass(frozen=True)
class ZeroPointChoice:
    """Welk nulpunt de warmtevraag publiceert, en waarom.

    ``zero_point`` is het doel; de sensor beweegt er met hoogstens
    ``ZERO_RAMP_K_PER_HOUR`` naartoe (``ramp_zero_point``).
    """

    variant: str                    # een van CHOICE_VARIANTS
    zero_point: float               # °C, binnen MAX_ZERO_SHIFT_K van de basis
    reason: str                     # in gewone taal, voor attribuut en actielog
    errors: dict                    # fout_w per variant over de recente dagen
    days: int                       # gescoorde dagen in het recente venster
    clamped: bool = False           # tegen MAX_ZERO_SHIFT_K aan


def _margin(error: float) -> float:
    return max(CHOICE_MARGIN_W, CHOICE_MARGIN_FRACTION * error)


def choose_zero_point(
    base_zero: float,
    score: Mapping | None,
    fit_with_sun: Fit | None,
    fit_no_sun: Fit | None,
    sun_today: float | None,
    u: float | None,
) -> ZeroPointChoice:
    """Kies het nulpunt op de score van de laatste ``RECENT_DAYS`` dagen.

    ``base_zero`` is het nulpunt van de regelaar (of het gemeten balanspunt):
    een seizoensgemiddelde, met de gemiddelde zon van de periode waarover het
    bepaald is erin. Op het testhuis past bij dezelfde U in oktober 15,8 °C en in
    december 19,0; met het vaste 17,0 lag de vraag in december gemiddeld 709 W
    onder de levering, en vulde de comfortterm van de firmware het gat door de
    kamer op setpoint − 0,15 K te laten hangen (analyse 02-01-2027).

    Volgorde van eenvoudig naar rijk: ``vast`` blijft, tenzij ``zonder_zon``
    duidelijk beter scoort; ``met_zon`` neemt het over als hij op zijn beurt
    duidelijk beter is dan wat er dan staat. "Duidelijk" is ``_margin``.
    Zonder zonverwachting voor vandaag valt ``met_zon`` af.
    """
    recent = (score or {}).get("recent") or {}
    errors = {
        name: (recent.get(name) or {}).get("fout_w")
        for name in CHOICE_VARIANTS
    }
    days = int((recent.get("vast") or {}).get("dagen") or 0)

    def result(variant: str, zero: float, reason: str) -> ZeroPointChoice:
        low, high = base_zero - MAX_ZERO_SHIFT_K, base_zero + MAX_ZERO_SHIFT_K
        bounded = min(max(zero, low), high)
        return ZeroPointChoice(
            variant, round(bounded, 2), reason, errors, days,
            clamped=abs(bounded - zero) > 1e-9,
        )

    if not u or u <= 0:
        return result("vast", base_zero, "nog geen warmteverliescoëfficiënt")
    if days < MIN_CHOICE_DAYS or errors["vast"] is None:
        return result(
            "vast", base_zero,
            f"nog te weinig gescoorde dagen ({days} van {MIN_CHOICE_DAYS})",
        )

    variant, error = "vast", float(errors["vast"])
    no_sun_err = errors["zonder_zon"]
    if fit_no_sun is not None and no_sun_err is not None and no_sun_err <= error - _margin(error):
        variant, error = "zonder_zon", float(no_sun_err)

    sun_err = errors["met_zon"]
    sun_beats = (
        fit_with_sun is not None
        and sun_err is not None
        and sun_err <= error - _margin(error)
    )
    if sun_beats and sun_today is None:
        reden_extra = "; met zon scoort beter, maar er is geen zonverwachting voor vandaag"
    else:
        reden_extra = ""
    if sun_beats and sun_today is not None:
        variant, error = "met_zon", float(sun_err)

    def fmt(name: str) -> str:
        value = errors.get(name)
        return f"{name.replace('_', ' ')} {value} W" if value is not None else ""

    fouten = ", ".join(x for x in (fmt(n) for n in CHOICE_VARIANTS) if x)
    if variant == "vast":
        return result(
            "vast", base_zero,
            f"vast nulpunt scoort niet duidelijk slechter ({fouten}, {days} dagen){reden_extra}",
        )
    if variant == "zonder_zon":
        return result(
            "zonder_zon", fit_no_sun.zero_point,
            f"geleerd nulpunt zonder zon scoort beter ({fouten}, {days} dagen){reden_extra}",
        )
    return result(
        "met_zon", fit_with_sun.effective_zero_point(u, sun_today),
        f"nulpunt met de zonverwachting van vandaag scoort het best ({fouten}, {days} dagen)",
    )


def ramp_zero_point(current: float | None, target: float, elapsed_s: float) -> float:
    """Beweeg van ``current`` naar ``target`` met hoogstens ZERO_RAMP_K_PER_HOUR.

    Zonder vorige waarde (eerste keer, na een herstart) meteen het doel: de
    firmware begrenst de stap zelf met haar slew-limiter, en na een herstart
    is er geen vorige gepubliceerde waarde die we zouden kunnen voortzetten.
    """
    if current is None or not math.isfinite(current):
        return target
    step = ZERO_RAMP_K_PER_HOUR * max(0.0, elapsed_s) / 3600.0
    if target > current:
        return min(target, current + step)
    return max(target, current - step)
