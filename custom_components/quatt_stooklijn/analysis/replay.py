"""Naspeler: het advies in een gesloten lus op het eigen logboek.

Het sturingseffect meet achteraf, per dag, wat een instelling deed. Dat kost
weken A/B voordat er iets te zeggen valt, en het weer verschilt per dag. De
naspeler rekent dezelfde dagen opnieuw door met een andere regelaar: het
goedgekeurde 2R2C is het huis, de gemeten buitentemperatuur en zon zijn het
weer, en de adviesformule (warmteverlies plus inhaalterm) bepaalt elk uur het
vermogen. Zo zijn inhaalfactoren en bronnen in één nacht naast elkaar te
zetten, op hetzelfde weer.

Wat het níét is: een meting. Het antwoord is zo goed als het 2R2C, en dat
mag alleen meedoen als de modelvergelijking het goedkeurde voor gebruik
(beide toetsen en de afkoeling). Het sturingseffect blijft de controle achteraf.

Varianten (``VARIANTS``): de inhaalfactor 0 is "Buitentemperatuur" (geen
kamerterm), 10 is wat "Buitentemperatuur + kamer" nu doet. "voorspellend"
rekent de inhaalterm op de kamer over ``PREDICT_HOURS`` uur in plaats van nu,
met het weer dat daar komt (in de naspeler het gemeten weer, dus een perfecte
verwachting: een bovengrens voor wat dat oplevert).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .model_benchmark import MIN_BUCKET_COVERAGE, resample, resample_with_start
from .sun_planner import (
    COMFORT_ABOVE_K,
    COMFORT_BELOW_K,
    PLAN_TARGET_BOUNDS_K,
    SunPlanner,
    power_house,
)
from .thermal_model import cap_demand
from .thermal_model_2r2c import TwoStateParams, discretize, track_hidden_state

#: Hoeveel dagen logboek de naspeler doorrekent.
REPLAY_DAYS = 21
#: Inlooptijd per stuk logboek voor de massatemperatuur, in uren.
BURN_IN_HOURS = 24
#: Kortste stuk dat meedoet, in uren (na de inlooptijd).
MIN_SEGMENT_HOURS = 48
#: Hoe ver vooruit de voorspellende variant kijkt.
PREDICT_HOURS = 3
#: Te koud: zoveel onder het doel.
COLD_MARGIN_K = 0.5
#: Te warm: zoveel boven het doel.
WARM_MARGIN_K = 1.0


@dataclass(frozen=True)
class Variant:
    name: str
    catchup_factor: float
    predictive: bool = False


VARIANTS = (
    Variant("buitentemperatuur", 0.0),
    Variant("inhaalfactor_5", 5.0),
    Variant("inhaalfactor_10", 10.0),
    Variant("inhaalfactor_20", 20.0),
    Variant("voorspellend_10", 10.0, predictive=True),
)


def _segments(rows: list[list[float]], days: float):
    if not rows:
        return []
    last = max(r[0] for r in rows)
    recent = [r[:5] for r in rows if r[0] >= last - days * 86400]
    return [s for s in resample(recent, 1.0, MIN_BUCKET_COVERAGE)
            if len(s[0]) >= BURN_IN_HOURS + MIN_SEGMENT_HOURS]


def _demand(v: Variant, u: float, t_bal: float, target: float, t_room: float,
            t_out: float, capacity: float) -> float:
    stationary = u * max(0.0, t_bal - t_out)
    if stationary <= 0:
        return 0.0
    q = stationary + v.catchup_factor * u * (target - t_room)
    return float(max(0.0, cap_demand(q, stationary, capacity, v.catchup_factor * u)))


def replay(
    params: TwoStateParams,
    rows: list[list[float]],
    u: float,
    balance_point: float,
    days: float = REPLAY_DAYS,
    variants: tuple[Variant, ...] = VARIANTS,
) -> dict:
    """Reken elke variant door op de laatste ``days`` dagen van het logboek.

    Het doel is de mediaan van de gemeten kamer over die dagen: wat het huis
    werkelijk aanhield. Het vermogen is begrensd op het hoogste gemeten
    uurvermogen. Geeft per variant energie en comfort, plus hetzelfde voor
    wat er werkelijk gebeurde.
    """
    segs = _segments(rows, days)
    if not segs:
        return {"reden": "te weinig aaneengesloten logboek"}
    all_ti = np.concatenate([s[0][BURN_IN_HOURS:] for s in segs])
    all_q = np.concatenate([s[3] for s in segs])
    target = float(np.median(all_ti))
    capacity = float(np.max(all_q)) if np.max(all_q) > 0 else 0.0
    if capacity <= 0:
        return {"reden": "geen stookuren in het venster"}
    Ad, Bd = discretize(params, 1.0)

    def metrics(ti: np.ndarray, q: np.ndarray) -> dict:
        err = ti - target
        return {
            "energie_kwh": round(float(q.sum()) / 1000.0, 1),
            "kamer_rmse_k": round(float(np.sqrt(np.mean(err ** 2))), 3),
            "te_koud_pct": round(100.0 * float(np.mean(err < -COLD_MARGIN_K)), 1),
            "te_warm_pct": round(100.0 * float(np.mean(err > WARM_MARGIN_K)), 1),
        }

    out: dict = {
        "doel_c": round(target, 2),
        "dagen": days,
        "uren": int(sum(len(s[0]) - BURN_IN_HOURS for s in segs)),
        "werkelijk": metrics(all_ti, np.concatenate([s[3][BURN_IN_HOURS:] for s in segs])),
        "varianten": {},
    }
    for v in variants:
        ti_all, q_all = [], []
        for t_in, t_out, sol, q_meas in segs:
            tm = track_hidden_state(params, t_in, t_out, sol, q_meas, 1.0)
            x = np.array([t_in[BURN_IN_HOURS], tm[BURN_IN_HOURS]])
            for k in range(BURN_IN_HOURS, len(t_in)):
                room_for_control = x[0]
                if v.predictive:
                    # Vooruitkijken met alleen het warmteverlies als vermogen:
                    # waar gaat de kamer heen als de inhaalterm niets doet?
                    y = x.copy()
                    for j in range(k, min(len(t_in), k + PREDICT_HOURS)):
                        q_st = u * max(0.0, balance_point - t_out[j])
                        y = Ad @ y + Bd @ np.array([t_out[j], sol[j], q_st, 1.0])
                    room_for_control = y[0]
                q = _demand(v, u, balance_point, target, room_for_control, t_out[k], capacity)
                ti_all.append(x[0])
                q_all.append(q)
                x = Ad @ x + Bd @ np.array([t_out[k], sol[k], q, 1.0])
        out["varianten"][v.name] = metrics(np.array(ti_all), np.array(q_all))
    # Beste op comfort, zonder meer energie dan de huidige stand (factor 10).
    ref = out["varianten"].get("inhaalfactor_10")
    kandidaten = {
        n: m for n, m in out["varianten"].items()
        if ref is None or m["energie_kwh"] <= ref["energie_kwh"] * 1.02
    }
    out["beste"] = min(kandidaten, key=lambda n: kandidaten[n]["kamer_rmse_k"]) if kandidaten else None
    return out


# --------------------------------------------------------------------------- #
#  Zonplanner (MPC_ZON_PLAN.md, stap 3)                                        #
# --------------------------------------------------------------------------- #
#
# Anders dan de varianten hierboven rekent dit op vijf minuten, met de
# firmware van OpenQuatt (Power House) als regelaar: dat is de lus die het
# plan straks uitvoert, en de band van −0,1/+0,3 K is op uurstappen niet te
# zien. Het huis is het goedgekeurde 2R2C; de planner kent dezelfde
# parameters en de echte toestand (ook de massa). Een bovengrens dus, net als
# de rest van de naspeler.

#: Stap van het huis en de firmware, in uren.
SUN_DT_HOURS = 5.0 / 60.0
#: Gaten tot zolang worden overbrugd (zoals bij het leren op vijf minuten).
SUN_MAX_FILL_HOURS = 0.5


@dataclass(frozen=True)
class SunVariant:
    name: str
    planner: bool
    #: Welke zon de planner kent: ``perfect`` (wat er kwam), ``verwacht``
    #: (de bewaarde Open-Meteo-verwachting × ``lead_factor``), ``geen``.
    sun: str = "perfect"


SUN_VARIANTS = (
    SunVariant("firmware", planner=False),
    SunVariant("zonplanner", planner=True, sun="perfect"),
    SunVariant("zonplanner_verwacht", planner=True, sun="verwacht"),
    SunVariant("zonplanner_zonder_zon", planner=True, sun="geen"),
)


def _hour_means(series: np.ndarray, start: int, steps_per_hour: int, hours: int) -> np.ndarray:
    """Uurgemiddelden vanaf ``start``; voorbij het eind de laatste waarde."""
    n = len(series)
    out = np.empty(hours)
    for i in range(hours):
        a = min(n - 1, start + i * steps_per_hour)
        out[i] = float(np.mean(series[a:min(n, a + steps_per_hour)]))
    return out


def replay_sun_planner(
    params: TwoStateParams,
    rows: list[list[float]],
    u: float,
    balance_point: float,
    setpoint: float | None = None,
    forecasts=None,
    lead_factor: float | None = None,
    days: float = REPLAY_DAYS,
    variants: tuple[SunVariant, ...] = SUN_VARIANTS,
) -> dict:
    """Doorschieten boven het setpoint, met en zonder zonplanner.

    ``firmware`` is OpenQuatt zoals nu: feedforward uit de
    warmteverliesanalyse (U·(balanspunt − buiten), de benadering van zijn
    eigen huismodel), band rond het setpoint. De planners geven de firmware
    elk uur het geplande vermogen als feedforward en de geplande kamer als
    doel. ``zonplanner_zonder_zon`` is dezelfde planner zonder zon: het
    verschil met ``zonplanner`` is wat het kennen van de zon oplevert, los
    van het plannen zelf.

    ``forecasts``: een ``SolarForecastLog``; uren zonder bewaarde
    verwachting rekenen met de zon die kwam (``uren_verwacht`` telt hoeveel
    er wél een verwachting hadden).
    """
    steps_h = int(round(1.0 / SUN_DT_HOURS))
    if not rows:
        return {"reden": "te weinig aaneengesloten logboek"}
    last = max(r[0] for r in rows)
    burn_s = BURN_IN_HOURS * 3600
    recent = [r[:5] for r in rows if r[0] >= last - days * 86400 - burn_s]
    segs = [
        (s, start) for s, start in resample_with_start(
            recent, SUN_DT_HOURS, MIN_BUCKET_COVERAGE, SUN_MAX_FILL_HOURS)
        if len(s[0]) >= (BURN_IN_HOURS + MIN_SEGMENT_HOURS) * steps_h
    ]
    if not segs:
        return {"reden": "te weinig aaneengesloten logboek"}
    all_q = np.concatenate([np.nan_to_num(s[3]) for s, _ in segs])
    capacity = float(np.max(all_q))
    if capacity <= 0:
        return {"reden": "geen stookuren in het venster"}
    if setpoint is None or not np.isfinite(setpoint):
        setpoint = float(np.median(np.concatenate([s[0] for s, _ in segs])))
    Ad, Bd = discretize(params, SUN_DT_HOURS)
    lo_t = setpoint + PLAN_TARGET_BOUNDS_K[0]
    hi_t = setpoint + PLAN_TARGET_BOUNDS_K[1]
    factor = lead_factor if lead_factor is not None else 1.0

    def run(v: SunVariant):
        planner = SunPlanner(params, capacity) if v.planner else None
        H = planner.hours if planner else 0
        T_all, P_all = [], []
        hours_fc = 0
        for (t_in, t_out, sol, q), start in segs:
            sol = np.nan_to_num(sol)
            q = np.nan_to_num(q)
            tm = track_hidden_state(params, t_in, t_out, sol, q, SUN_DT_HOURS)
            n = len(t_in)
            k0 = BURN_IN_HOURS * steps_h
            # De planner rekent in klokuren: begin op een heel uur.
            while k0 < n and (start + k0 * SUN_DT_HOURS * 3600) % 3600 > 1:
                k0 += 1
            x = np.array([t_in[k0], tm[k0]]) if k0 < n else None
            plan_p = plan_t = 0.0
            start_t = setpoint
            for k in range(k0, n):
                j = (k - k0) % steps_h
                if planner is not None and j == 0:
                    to = _hour_means(t_out, k, steps_h, H)
                    so = _hour_means(sol, k, steps_h, H)
                    if v.sun == "geen":
                        so[:] = 0.0
                    elif v.sun == "verwacht" and forecasts is not None:
                        hour0 = int(round(start + k * SUN_DT_HOURS * 3600))
                        for i in range(H):
                            # Zon voor stap i: vooruitkijktijd i+1 (zie
                            # shadow_forecast); verder dan het log: niets.
                            fc = forecasts.at(hour0 + i * 3600, i + 1)
                            if fc is not None:
                                so[i] = fc * factor
                                hours_fc += 1
                    p, t = planner.plan(x, to, so, setpoint)
                    plan_p, plan_t, start_t = float(p[0]), float(t[0]), float(x[0])
                if planner is None:
                    ff = u * max(0.0, balance_point - t_out[k])
                    power = power_house(x[0], setpoint, ff, capacity)
                else:
                    target = start_t + (plan_t - start_t) * (j + 1) / steps_h
                    target = min(hi_t, max(lo_t, target))
                    power = power_house(x[0], target, plan_p, capacity)
                T_all.append(x[0])
                P_all.append(power)
                x = Ad @ x + Bd @ np.array([t_out[k], sol[k], power, 1.0])
        return np.array(T_all), np.array(P_all), hours_fc

    def metrics(T: np.ndarray, P: np.ndarray) -> dict:
        e = T - setpoint
        h = SUN_DT_HOURS
        above = float(np.maximum(0.0, e).sum() * h)
        return {
            "energie_kwh": round(float(P.sum()) * h / 1000.0, 1),
            "kamer_gem_k": round(float(e.mean()), 3),
            "boven_band_kh": round(float(np.maximum(0.0, e - COMFORT_ABOVE_K).sum() * h), 1),
            "boven_setpoint_kh": round(above, 1),
            # Wat de warmte boven het setpoint extra wegliet: U × graaduren.
            "verlies_boven_setpoint_kwh": round(u * above / 1000.0, 1),
            "onder_band_kh": round(float(np.maximum(0.0, -COMFORT_BELOW_K - e).sum() * h), 1),
            "te_koud_kh": round(float(np.maximum(0.0, -0.3 - e).sum() * h), 2),
            "max_k": round(float(e.max()), 2),
            "min_k": round(float(e.min()), 2),
        }

    out: dict = {"setpoint_c": round(setpoint, 2), "dagen": days, "varianten": {}}
    for v in variants:
        if v.sun == "verwacht" and forecasts is None:
            continue
        T, P, hours_fc = run(v)
        if not len(T):
            continue
        m = metrics(T, P)
        if v.sun == "verwacht":
            m["uren_verwacht"] = hours_fc
        out["varianten"][v.name] = m
    if not out["varianten"]:
        return {"reden": "te weinig aaneengesloten logboek"}
    out["uren"] = round(sum(
        (len(s[0]) - BURN_IN_HOURS * steps_h) * SUN_DT_HOURS for s, _ in segs), 1)
    return out
