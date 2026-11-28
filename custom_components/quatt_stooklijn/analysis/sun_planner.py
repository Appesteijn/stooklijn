"""Zonplanner: het vermogen per uur, 24 uur vooruit, met het 2R2C en de zon.

MPC_ZON_PLAN.md, stap 3: eerst offline, in de naspeler (``replay.replay_sun_planner``).
Er stuurt nog niets op.

De planner kiest per uur een vermogen P en rekent met het 2R2C wat de kamer
doet. Het model is lineair, dus de kamer is ``T = T_vrij + G·P``: ``T_vrij`` is
de kamer zonder warmtepomp (weer, zon, begintoestand), ``G`` de stapresponsie
op vermogen. De kosten:

- kwadratisch onder het setpoint (``W_BELOW``), zwaarder dan erboven
  (``W_ABOVE``): te koud is erger dan te warm;
- een straf op sprongen tussen opeenvolgende uren (``W_SMOOTH``), tegen
  pendelen en omdat de firmware toch maar met minuten kan stijgen en dalen;
- geen prijs, geen COP (fase 1 van het plan).

Het vermogen ligt tussen 0 en de capaciteit. Het minimumvermogen telt niet:
daaronder pendelt de installatie, en gemiddeld over een uur levert hij dan
toch wat er gevraagd werd.

Oplossen: herwogen kleinste kwadraten met een actieve set op de grenzen. 24
variabelen, enkele millisecondes. Geen scipy (manifest).

De firmware van OpenQuatt (Power House) zit eromheen als ``power_house``:
``P = feedforward + Kp·e``, met ``e`` de afstand tot de rand van de
comfortband (``oq_power_house_demand_logic.h``), 0 erbinnen. De planner levert
de feedforward (het plan) en het doel van de band (de geplande kamer); wijkt
de kamer meer dan de band af van het plan, dan corrigeert de firmware.
"""

from __future__ import annotations

import numpy as np

from .thermal_model_2r2c import TwoStateParams, discretize

#: Hoe ver de planner vooruit kijkt, in uren (één blok per uur).
PLAN_HOURS = 24
#: Gewicht per K² onder het setpoint.
W_BELOW = 4.0
#: Gewicht per K² boven het setpoint.
W_ABOVE = 1.0
#: Gewicht per kW² sprong tussen twee uren.
W_SMOOTH = 0.02
#: Het geplande doel wijkt hoogstens zoveel af van het setpoint (K). Het
#: vangnet uit het plan (stap 6): nooit ver onder het setpoint op grond van zon.
PLAN_TARGET_BOUNDS_K = (-0.3, 0.5)

#: Power House van OpenQuatt, zoals op het testhuis ingesteld.
POWER_HOUSE_KP_W_PER_K = 3000.0
COMFORT_BELOW_K = 0.1
COMFORT_ABOVE_K = 0.3

_MAX_ITER = 30


def power_house(
    t_room: float,
    target: float,
    feedforward_w: float,
    capacity_w: float,
    kp: float = POWER_HOUSE_KP_W_PER_K,
    below_k: float = COMFORT_BELOW_K,
    above_k: float = COMFORT_ABOVE_K,
) -> float:
    """Het vermogen dat de firmware vraagt: feedforward plus Kp maal de
    afstand tot de rand van de band ``[doel − below, doel + above]``.

    Zonder stijg- en daaltijd (8/3 min) en zonder comfortgeheugen; op
    vijfminutenstappen doet de stijgtijd er weinig toe, en het geheugen bouwt
    alleen op bij een blijvend tekort.
    """
    lo, hi = target - below_k, target + above_k
    if t_room < lo:
        e = lo - t_room
    elif t_room > hi:
        e = hi - t_room
    else:
        e = 0.0
    return float(min(capacity_w, max(0.0, feedforward_w + kp * e)))


class SunPlanner:
    """Het plan per uur voor één 2R2C."""

    def __init__(
        self,
        params: TwoStateParams,
        capacity_w: float,
        hours: int = PLAN_HOURS,
        w_below: float = W_BELOW,
        w_above: float = W_ABOVE,
        w_smooth: float = W_SMOOTH,
    ) -> None:
        self.hours = hours
        self.capacity_kw = max(0.0, capacity_w) / 1000.0
        self.w_below, self.w_above = w_below, w_above
        self.Ad, self.Bd = discretize(params, 1.0)
        # G[k, j]: kamer aan het eind van uur k door 1 kW in uur j.
        resp = np.empty(hours)
        x = self.Bd[:, 2] * 1000.0
        for k in range(hours):
            resp[k] = x[0]
            x = self.Ad @ x
        idx = np.subtract.outer(np.arange(hours), np.arange(hours))
        self.G = np.where(idx >= 0, resp[np.clip(idx, 0, None)], 0.0)
        D = np.diff(np.eye(hours), axis=0)
        self._smooth = w_smooth * D.T @ D

    def free_room(self, x0, t_out, solar) -> np.ndarray:
        """De kamer aan het eind van elk uur zonder warmtepomp."""
        out = np.empty(self.hours)
        x = np.asarray(x0, dtype=float)
        for k in range(self.hours):
            x = self.Ad @ x + self.Bd @ np.array([t_out[k], solar[k], 0.0, 1.0])
            out[k] = x[0]
        return out

    def plan(self, x0, t_out, solar, setpoint: float) -> tuple[np.ndarray, np.ndarray]:
        """Vermogen per uur (W) en de geplande kamer aan het eind van elk uur.

        ``x0`` = [kamer, massa] nu; ``t_out`` en ``solar`` per uur, minstens
        ``hours`` lang.
        """
        Tf = self.free_room(x0, t_out, solar)
        G, cap, n = self.G, self.capacity_kw, self.hours
        P = np.zeros(n)
        at_lo = np.zeros(n, dtype=bool)
        at_hi = np.zeros(n, dtype=bool)
        for _ in range(_MAX_ITER):
            T = Tf + G @ P
            w = np.where(T < setpoint, self.w_below, self.w_above)
            A = G.T @ (w[:, None] * G) + self._smooth + 1e-9 * np.eye(n)
            b = G.T @ (w * (setpoint - Tf))
            fixed = at_lo | at_hi
            Pn = np.where(at_hi, cap, 0.0)
            free = ~fixed
            if free.any():
                rhs = b[free] - A[np.ix_(free, fixed)] @ Pn[fixed]
                Pn[free] = np.linalg.solve(A[np.ix_(free, free)], rhs)
            grad = A @ Pn - b
            new_lo = (at_lo & (grad >= 0)) | (Pn < 0)
            new_hi = (at_hi & (grad <= 0)) | (Pn > cap)
            Pn = np.clip(Pn, 0.0, cap)
            done = (np.array_equal(new_lo, at_lo) and np.array_equal(new_hi, at_hi)
                    and np.allclose(Pn, P, atol=1e-6))
            at_lo, at_hi, P = new_lo, new_hi, Pn
            if done:
                break
        return P * 1000.0, Tf + G @ P
