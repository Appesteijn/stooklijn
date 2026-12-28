"""Constante warmtewinst (P_c) uit de warmtebalans van de laatste stookdagen.

De warmteverliesanalyse kent één balanspunt voor het hele seizoen. Daaruit
volgt één P_c, en die bevat de gemiddelde zon van dat seizoen. Op het testhuis
was dat ~860 W, terwijl de balans in november 2026 758 W gaf en in december
100-250 W (weinig zon, meer wind). Het 1R1C verwachtte daardoor elk uur een
opwarming die niet kwam. De kamer bleef vlak, dus RLS verklaarde dat met een
steeds zwaarder huis: C van 15.000 naar 17.800 Wh/K in tien dagen, en U mee.

Hier: P_c = U × (kamer − buiten) − geleverde warmte − g × zon, gemiddeld over
de laatste ``DAYS`` stookdagen. De zon gaat eraf omdat het 1R1C hem apart telt.
Wat overblijft is alles wat het model niet kent, ook wind en meetfouten; het
kan dus negatief zijn.

De warmte die het huis zelf opslaat telt niet mee: een graad kamerverschil over
veertien dagen is bij C = 18.000 Wh/K ongeveer 50 W.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from .thermal_model import ANCHOR_MAX_Q_HP_W

#: Zoveel stookdagen middelen. Nagespeeld met 7, 14, 21 en 28: weinig verschil,
#: langer loopt in december achter.
DAYS = 14
#: Minder stookdagen: geen uitspraak, dan geldt de warmteverliesanalyse.
MIN_DAYS = 7
#: Zo ver mag er teruggekeken worden om ze te vinden.
LOOKBACK_DAYS = 21
#: Een etmaal is een stookdag boven ``ANCHOR_MAX_Q_HP_W`` gemiddeld, dezelfde
#: grens waaronder het model een uur niet van U en C laat leren.
#: Een etmaal telt met minstens zoveel vijfminutenmonsters (van de 288).
MIN_SAMPLES = 240

_DAY_S = 86400.0


def heating_days(
    rows: Sequence[Sequence[float]], now_ts: float, lookback_days: int, limit: int | None,
) -> list[np.ndarray]:
    """Daggemiddelden (tijdstip, kamer, buiten, warmte, zon) van de stookdagen,
    nieuwste eerst. Etmalen lopen terug vanaf ``now_ts``."""
    if not len(rows):
        return []
    data = np.asarray([r[:5] for r in rows], dtype=float)
    data = data[np.isfinite(data).all(axis=1)]
    age = np.floor((now_ts - data[:, 0]) / _DAY_S)
    days: list[np.ndarray] = []
    for day in range(lookback_days):
        block = data[age == day]
        if len(block) < MIN_SAMPLES:
            continue
        means = block.mean(axis=0)
        if means[3] < ANCHOR_MAX_Q_HP_W:
            continue
        days.append(means)
        if limit is not None and len(days) == limit:
            break
    return days


def recent_constant_gain(
    rows: Sequence[Sequence[float]], now_ts: float, u: float | None, g: float | None,
) -> float | None:
    """P_c in watt, of None als er te weinig recente stookdagen zijn.

    ``rows``: tijdstip, kamer, buiten, warmte, zon (de eerste vijf kolommen van
    het logboek). Etmalen lopen terug vanaf ``now_ts``, zodat elk etmaal een
    volledige dag-nachtcyclus heeft.
    """
    if u is None or u <= 0 or g is None or not np.isfinite(g):
        return None
    days = heating_days(rows, now_ts, LOOKBACK_DAYS, DAYS)
    if len(days) < MIN_DAYS:
        return None
    return float(np.mean([u * (t_in - t_out) - heat - g * sun
                          for _, t_in, t_out, heat, sun in days]))

