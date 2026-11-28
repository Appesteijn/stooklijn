"""Zonplanner in de naspeler (MPC_ZON_PLAN.md, stap 3)."""

from __future__ import annotations

import numpy as np
import pytest

from custom_components.quatt_stooklijn.analysis.model_benchmark import (
    resample,
    resample_with_start,
)
from custom_components.quatt_stooklijn.analysis.replay import (
    SUN_VARIANTS,
    replay_sun_planner,
)
from custom_components.quatt_stooklijn.analysis.solar_forecast_log import SolarForecastLog
from custom_components.quatt_stooklijn.analysis.sun_planner import (
    POWER_HOUSE_KP_W_PER_K,
    SunPlanner,
    power_house,
)
from custom_components.quatt_stooklijn.analysis.thermal_model_2r2c import (
    TwoStateParams,
    discretize,
)

HUIS = TwoStateParams(U=280.0, Ci=12000.0, Cm=50000.0, Hm=3000.0, g=8.0,
                      P_int=600.0, alpha=1.0)
T_BAL = 17.0
SP = 20.0
CAP = 8000.0


def _evenwicht(t_out: float, power: float) -> np.ndarray:
    """Toestand [kamer, massa] in rust bij dit weer en vermogen, zonder zon."""
    # Massa = kamer in rust (geen verlies vanuit de massa naar buiten).
    t = t_out + (power + HUIS.P_int) / HUIS.U
    return np.array([t, t])


def _kosten(planner: SunPlanner, x0, t_out, sol, P_kw) -> float:
    T = planner.free_room(x0, t_out, sol) + planner.G @ P_kw
    w = np.where(T < SP, planner.w_below, planner.w_above)
    return float(np.sum(w * (T - SP) ** 2) + P_kw @ planner._smooth @ P_kw)


class TestPowerHouse:
    def test_binnen_de_band_alleen_feedforward(self):
        assert power_house(20.2, 20.0, 3000.0, CAP) == 3000.0
        assert power_house(19.95, 20.0, 3000.0, CAP) == 3000.0

    def test_fout_tot_de_rand_niet_tot_het_doel(self):
        """oq_power_house_demand_logic.h: e = rand − kamer, niet doel − kamer."""
        assert power_house(19.7, 20.0, 3000.0, CAP) == pytest.approx(
            3000.0 + POWER_HOUSE_KP_W_PER_K * 0.2)
        assert power_house(20.5, 20.0, 3000.0, CAP) == pytest.approx(
            3000.0 - POWER_HOUSE_KP_W_PER_K * 0.2)

    def test_begrensd(self):
        assert power_house(25.0, 20.0, 1000.0, CAP) == 0.0
        assert power_house(15.0, 20.0, 3000.0, CAP) == CAP


class TestSunPlanner:
    def test_responsie_per_kw(self):
        """Eén kW gedurende een uur warmt de kamer zoveel als het 2R2C zegt.
        (Het prototype rekende per mW; dan zet de planner alles op vol.)"""
        p = SunPlanner(HUIS, CAP)
        Ad, Bd = discretize(HUIS, 1.0)
        assert p.G[0, 0] == pytest.approx(Bd[0, 2] * 1000.0)
        assert p.G[5, 2] == pytest.approx((Ad @ Ad @ Ad @ Bd[:, 2])[0] * 1000.0)
        assert p.G[2, 5] == 0.0

    def test_in_rust_houdt_hij_het_setpoint_met_het_verlies(self):
        t_out = 5.0
        stationair = HUIS.U * (SP - t_out) - HUIS.P_int
        x0 = _evenwicht(t_out, stationair)
        P, T = SunPlanner(HUIS, CAP).plan(x0, np.full(24, t_out), np.zeros(24), SP)
        assert np.max(np.abs(T - SP)) < 0.02
        assert P == pytest.approx(np.full(24, stationair), rel=0.02)

    def test_minder_stoken_voor_en_tijdens_de_zon(self):
        t_out = 5.0
        stationair = HUIS.U * (SP - t_out) - HUIS.P_int
        x0 = _evenwicht(t_out, stationair)
        sun = np.zeros(24)
        sun[4:9] = 500.0  # 4 kW zon: bijna het hele verlies
        planner = SunPlanner(HUIS, CAP)
        P0, T0 = planner.plan(x0, np.full(24, t_out), np.zeros(24), SP)
        P1, T1 = planner.plan(x0, np.full(24, t_out), sun, SP)
        # De werkelijke kamer met de zon: met het plan zonder zon schiet hij door.
        free = planner.free_room(x0, np.full(24, t_out), sun)
        door0 = free + planner.G @ (P0 / 1000.0)
        door1 = free + planner.G @ (P1 / 1000.0)
        assert door0.max() > SP + 0.3
        assert door1.max() < door0.max() - 0.2
        assert P1[4:9].sum() < P0[4:9].sum() - 5000.0
        # Vóór de zon al terug: de massa mag iets afkoelen.
        assert P1[2:4].mean() < P0[2:4].mean()

    def test_optimaal_binnen_de_grenzen(self):
        """Geen enkele stap per uur (binnen 0..capaciteit) maakt het goedkoper."""
        rng = np.random.default_rng(4)
        t_out = 3.0 + rng.normal(0, 2, 24)
        sun = np.clip(rng.normal(150, 200, 24), 0, None)
        x0 = np.array([19.6, 19.9])
        planner = SunPlanner(HUIS, CAP)
        P, _ = planner.plan(x0, t_out, sun, SP)
        Pk = P / 1000.0
        best = _kosten(planner, x0, t_out, sun, Pk)
        for i in range(24):
            for d in (-0.05, 0.05):
                q = Pk.copy()
                q[i] = min(CAP / 1000.0, max(0.0, q[i] + d))
                assert _kosten(planner, x0, t_out, sun, q) >= best - 1e-6
        assert np.all(P >= 0) and np.all(P <= CAP + 1e-6)

    def test_te_warm_dan_uit(self):
        x0 = np.array([22.0, 22.0])
        P, _ = SunPlanner(HUIS, CAP).plan(x0, np.full(24, 12.0), np.zeros(24), SP)
        assert P[0] == 0.0


def _logboek(dagen=8, piek_zon=600.0, seed=3):
    """Vijfminutenlogboek van HUIS onder de Power House-firmware."""
    rng = np.random.default_rng(seed)
    n = dagen * 288
    dt = 5 / 60
    Ad, Bd = discretize(HUIS, dt)
    t0 = 1_795_000_000 - 1_795_000_000 % 3600 + 1800  # half uur: niet op een heel uur
    x = np.array([SP, SP])
    rows = []
    for k in range(n):
        uur = (t0 + 300 * k) / 3600.0 % 24
        t_out = 4.0 + 3.0 * np.sin(2 * np.pi * (uur - 9) / 24) + rng.normal(0, 0.2)
        sol = max(0.0, piek_zon * np.sin(np.pi * (uur - 8) / 8)) if 8 <= uur <= 16 else 0.0
        ff = HUIS.U * max(0.0, T_BAL - t_out)
        q = power_house(x[0], SP, ff, CAP)
        rows.append([t0 + 300 * k, round(x[0] + rng.normal(0, 0.01), 2),
                     round(t_out, 2), round(q), round(sol, 1), None])
        x = Ad @ x + Bd @ np.array([t_out, sol, q, 1.0])
    return rows


class TestNaspelerZonplanner:
    def test_zonplanner_schiet_minder_door(self):
        r = replay_sun_planner(HUIS, _logboek(), HUIS.U, T_BAL, setpoint=SP, days=5)
        v = r["varianten"]
        assert set(v) == {"firmware", "zonplanner", "zonplanner_zonder_zon"}
        assert v["firmware"]["boven_setpoint_kh"] > 5.0
        assert v["zonplanner"]["boven_setpoint_kh"] < 0.5 * v["firmware"]["boven_setpoint_kh"]
        # De zon kennen levert iets op bovenop het plannen zelf.
        assert (v["zonplanner"]["boven_setpoint_kh"]
                < v["zonplanner_zonder_zon"]["boven_setpoint_kh"])
        assert v["zonplanner"]["energie_kwh"] < v["firmware"]["energie_kwh"]
        assert v["zonplanner"]["te_koud_kh"] == 0.0
        assert r["setpoint_c"] == SP
        assert r["uren"] > 100

    def test_firmware_zonder_planner_is_het_logboek(self):
        """Dezelfde firmware op hetzelfde huis: zelfde energie als gelogd."""
        rows = _logboek()
        r = replay_sun_planner(HUIS, rows, HUIS.U, T_BAL, setpoint=SP, days=5)
        last = rows[-1][0]
        gelogd = sum(row[3] for row in rows if row[0] >= last - r["uren"] * 3600) / 12000.0
        assert r["varianten"]["firmware"]["energie_kwh"] == pytest.approx(gelogd, rel=0.03)

    def test_verwachting_gelijk_aan_de_zon_is_perfect(self):
        rows = _logboek()
        log = SolarForecastLog()
        by_hour: dict[int, list[float]] = {}
        for row in rows:
            by_hour.setdefault(int(row[0] // 3600 * 3600), []).append(row[4])
        hours = sorted(by_hour)
        for h in hours:
            # Elk uur een ophaling voor de komende 12 uur, met de echte zon.
            log.record(h + 60, [(s, float(np.mean(by_hour[s])))
                                for s in hours if h <= s <= h + 12 * 3600])
        r = replay_sun_planner(HUIS, rows, HUIS.U, T_BAL, setpoint=SP, forecasts=log, days=5)
        v = r["varianten"]
        assert v["zonplanner_verwacht"]["uren_verwacht"] > 0
        assert v["zonplanner_verwacht"]["boven_setpoint_kh"] == pytest.approx(
            v["zonplanner"]["boven_setpoint_kh"], abs=0.3)

    def test_zonder_verwachtingen_geen_verwachtvariant(self):
        assert any(v.sun == "verwacht" for v in SUN_VARIANTS)
        r = replay_sun_planner(HUIS, _logboek(), HUIS.U, T_BAL, setpoint=SP, days=5)
        assert "zonplanner_verwacht" not in r["varianten"]

    def test_setpoint_uit_de_kamer_als_er_geen_is(self):
        """Dan de mediaan van de gemeten kamer (hier boven SP: de firmware laat
        de zon oplopen tot de rand van de band)."""
        rows = _logboek()
        r = replay_sun_planner(HUIS, rows, HUIS.U, T_BAL, days=5)
        venster = [x[:5] for x in rows if x[0] >= rows[-1][0] - (5 + 1) * 86400]
        segs = resample_with_start(venster, 5 / 60, max_fill_hours=0.5)
        verwacht = np.median(np.concatenate([s[0] for s, _ in segs]))
        assert r["setpoint_c"] == pytest.approx(verwacht, abs=0.01)
        assert r["setpoint_c"] > SP

    def test_te_weinig_logboek(self):
        assert "reden" in replay_sun_planner(HUIS, _logboek(dagen=2), HUIS.U, T_BAL)
        assert "reden" in replay_sun_planner(HUIS, [], HUIS.U, T_BAL)


class TestResampleMetBegin:
    def test_zelfde_reeksen_en_begin_op_de_bak(self):
        rows = _logboek(dagen=3)
        # Een gat van twee uur breekt de reeks.
        rows = [r for r in rows if not (rows[300][0] <= r[0] < rows[324][0])]
        plain = resample(rows, 1.0)
        met = resample_with_start(rows, 1.0)
        assert len(met) == len(plain) == 2
        for (seg, start), ref in zip(met, plain):
            for a, b in zip(seg, ref):
                np.testing.assert_array_equal(a, b)
            assert start % 3600 == 0
        assert met[0][1] == rows[0][0] // 3600 * 3600
        # Het laatste uur van de tweede reeks is het uur van het laatste monster.
        seg, start = met[1]
        assert start + (len(seg[0]) - 1) * 3600 == rows[-1][0] // 3600 * 3600
        assert start > rows[299][0]


class TestKoppeling:
    def test_naspeler_draagt_de_zonplanner(self):
        from custom_components.quatt_stooklijn.sensor import _run_replay

        rows = [r + [None] * 4 + [SP] for r in _logboek(dagen=10)]
        out = _run_replay(HUIS.to_dict(), rows, HUIS.U, T_BAL)
        assert "varianten" in out
        assert "firmware" in out["zonplanner"]["varianten"]
        assert out["zonplanner"]["setpoint_c"] == SP

    def test_fout_in_de_zonplanner_kost_alleen_de_zonplanner(self, monkeypatch):
        from custom_components.quatt_stooklijn.analysis import replay as mod
        from custom_components.quatt_stooklijn.sensor import _run_replay

        def boem(*a, **k):
            raise RuntimeError("boem")

        monkeypatch.setattr(mod, "replay_sun_planner", boem)
        out = _run_replay(HUIS.to_dict(), _logboek(dagen=10), HUIS.U, T_BAL)
        assert "varianten" in out and "zonplanner" not in out

    def test_setpoint_uit_het_logboek(self):
        from custom_components.quatt_stooklijn.highres_log import COLUMNS
        from custom_components.quatt_stooklijn.sensor import _logged_setpoint

        i = COLUMNS.index("setpoint")
        rows = [[1_795_000_000 + 300 * k] + [0.0] * (len(COLUMNS) - 1) for k in range(10)]
        assert _logged_setpoint(rows) == 0.0
        for k, r in enumerate(rows):
            r[i] = 20.0 if k < 7 else 18.0
        assert _logged_setpoint(rows) == 20.0
        for r in rows:
            r[i] = float("nan")
        assert _logged_setpoint(rows) is None
        assert _logged_setpoint([r[:6] for r in rows]) is None
