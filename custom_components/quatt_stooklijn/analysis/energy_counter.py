"""Warmte en stroom uit energietellers (kWh), voor warmtepompen zonder vermogenssensor.

Veel merken leveren geen warmtevermogen in W, wel een teller in kWh. De recorder
houdt van zo'n teller de toename per uur bij; Wh in één uur is het gemiddelde
vermogen in W over dat uur.

Niet elke teller is per uur bruikbaar. Nagerekend op het testhuis (OpenQuatt
heeft beide, 3.123 uren, augustus t/m december 2026; grovere tellers nagebootst):

===================  =================  ==================
teller               fout per uur (sd)  fout per dag (sd)
===================  =================  ==================
OpenQuatt            ~0 W (mediaan)     ~0 W (mediaan)
stappen van 200 Wh   79 W               4 W
stappen van 1 kWh    421 W              16 W
ververst elke 3 uur  4.922 W            48 W
ververst elke 6 uur  7.671 W            123 W
ververst elke dag    16.061 W           483 W
===================  =================  ==================

De vriescurve is een bovenrand van uren, dus die wordt van een grove teller te
hoog. En een teller die eens per dag ververst, zet de warmte vaak bij de
verkeerde dag en dus bij de verkeerde buitentemperatuur.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from homeassistant.util import dt as dt_util

from .gas import stats_rows_to_series

#: Stapgroottes (Wh) die per uur te grof zijn.
COARSE_STEPS_WH = (1000, 500, 250)
#: Aandeel van de toenames dat een veelvoud van de stap moet zijn.
COARSE_SHARE = 0.95
#: Op de dagen met de meeste energie draait een warmtepomp vrijwel de hele dag.
#: Telt de teller dan in minder uren op, dan ververst hij te weinig.
MIN_ACTIVE_HOURS = 18
#: Bij zo weinig verversingen per dag hoort de energie niet zeker bij die dag.
MIN_ACTIVE_HOURS_DAILY = 3
#: Zoveel dagen met energie zijn nodig om de teller te kunnen beoordelen.
MIN_DAYS_TO_JUDGE = 4
#: Een dag met minder uurrijen (eerste dag, storing) telt niet; 22 laat de
#: zomertijdwisseling door.
MIN_ROWS_PER_DAY = 22
#: Hoger is geen verbruik maar een sprong van de teller.
MAX_STEP_WH = 200_000.0

FINE = "per uur en per dag"
COARSE = "alleen per dag: telt in te grote stappen"
SPARSE = "alleen per dag: ververst te weinig"
TOO_SPARSE = "niet gebruikt: ververst maar een of twee keer per dag"
TOO_SHORT = "alleen per dag: nog te weinig dagen om te beoordelen"
NO_DATA = "geen statistiek gevonden"


@dataclass
class EnergyCounter:
    """Wat een teller aan de analyse levert, en waarom niet meer dan dat."""

    status: str = NO_DATA
    #: Wh per lokale dag ("YYYY-MM-DD").
    daily: dict[str, float] = field(default_factory=dict)
    #: Gemiddeld W per uur, index in UTC (naïef); None als hij te grof is.
    hourly: pd.Series | None = None


def _status(changes: pd.Series, days: pd.Series) -> str:
    totals = changes.groupby(days).sum()
    totals = totals[totals > 0]
    if len(totals) < MIN_DAYS_TO_JUDGE:
        return TOO_SHORT
    busiest = totals[totals >= totals.quantile(0.75)].index
    active = float((changes > 0).groupby(days).sum().loc[busiest].median())
    if active < MIN_ACTIVE_HOURS_DAILY:
        return TOO_SPARSE
    if active < MIN_ACTIVE_HOURS:
        return SPARSE
    steps = changes[changes > 0].to_numpy()
    for size in COARSE_STEPS_WH:
        rest = steps % size
        if (np.minimum(rest, size - rest) <= 1.0).mean() >= COARSE_SHARE:
            return COARSE
    return FINE


def read_counter(rows: list[dict] | None) -> EnergyCounter:
    """Beoordeel een teller uit zijn uurrijen (``change`` in Wh) en zet hem om.

    Een teller die terugloopt of een onmogelijke sprong maakt (vervangen,
    gereset zonder dat HA het herkende), kost de hele dag: hoeveel er die dag
    echt bij kwam is niet meer te zien.
    """
    changes = stats_rows_to_series(rows, "change")
    if changes is None:
        return EnergyCounter()
    changes = changes[~changes.index.duplicated(keep="last")]
    days = pd.Series(
        [dt_util.as_local(ts.tz_localize("UTC").to_pydatetime()).strftime("%Y-%m-%d")
         for ts in changes.index],
        index=changes.index,
    )
    wrong = (changes < 0) | (changes > MAX_STEP_WH)
    keep = ~days.isin(set(days[wrong]))
    changes, days = changes[keep], days[keep]
    if changes.empty:
        return EnergyCounter()

    status = _status(changes, days)
    if status == TOO_SPARSE:
        return EnergyCounter(status)
    per_day = changes.groupby(days)
    totals = per_day.sum()[per_day.count() >= MIN_ROWS_PER_DAY]
    return EnergyCounter(
        status,
        {day: float(wh) for day, wh in totals.items()},
        changes if status == FINE else None,
    )
