"""P_c uit de warmtebalans van de laatste stookdagen (``recent_gain``)."""

from datetime import datetime, timedelta, timezone
import time
from unittest.mock import MagicMock

import numpy as np
import pytest

from custom_components.quatt_stooklijn.analysis.recent_gain import (
    DAYS,
    MIN_DAYS,
    recent_constant_gain,
)
from custom_components.quatt_stooklijn.analysis.thermal_model import (
    P_C_HOLD_DAYS,
    P_C_SOURCE_HELD,
    P_C_SOURCE_RECENT,
    OnlineRCModel,
)
from custom_components.quatt_stooklijn.highres_log import HighResLog

NOW = 1_798_000_000.0
U, G = 280.0, 5.0


def _rows(days, p_c=300.0, t_out=5.0, sun=20.0, heat=None, now=NOW):
    """Huis in balans op 20 °C, vijfminutenmonsters, oudste eerst."""
    q = U * (20.0 - t_out) - p_c - G * sun if heat is None else heat
    n = int(days * 288)
    return [[now - 300 * i - 1, 20.0, t_out, q, sun] for i in range(n)][::-1]


def test_balans_met_zon_eraf():
    assert recent_constant_gain(_rows(14), NOW, U, G) == pytest.approx(300.0)


def test_te_weinig_stookdagen():
    assert recent_constant_gain(_rows(MIN_DAYS - 1), NOW, U, G) is None
    assert recent_constant_gain(_rows(MIN_DAYS), NOW, U, G) == pytest.approx(300.0)


def test_dagen_zonder_stoken_tellen_niet():
    assert recent_constant_gain(_rows(20, heat=0.0), NOW, U, G) is None


def test_alleen_de_laatste_stookdagen():
    oud = _rows(6, p_c=900.0, now=NOW - DAYS * 86400)
    assert recent_constant_gain(oud + _rows(DAYS), NOW, U, G) == pytest.approx(300.0)


def test_halve_dagen_en_nan_tellen_niet():
    rows = _rows(14)
    for r in rows[: 7 * 288 + 10]:      # één dag erbij onder de MIN_SAMPLES-grens
        r[3] = float("nan")
    for r in rows[7 * 288 + 10: 7 * 288 + 60]:
        r[3] = float("nan")
    assert recent_constant_gain(rows, NOW, U, G) is None


@pytest.mark.parametrize("u, g", [(None, G), (0.0, G), (U, None), (U, float("nan"))])
def test_zonder_model_geen_uitspraak(u, g):
    assert recent_constant_gain(_rows(14), NOW, u, g) is None


def test_leeg_logboek():
    assert recent_constant_gain([], NOW, U, G) is None


def test_recent_columns_stopt_bij_since():
    log = HighResLog.from_dict({"samples": [r + [None] for r in _rows(2)]})
    rows = log.recent_columns(5, NOW - 86400)
    assert len(rows) == 288 and all(len(r) == 5 for r in rows)
    assert rows[0][0] > rows[-1][0]


def _sensor(rows, balance_point=17.0):
    from custom_components.quatt_stooklijn.sensor import QuattMpcSensor

    s = QuattMpcSensor.__new__(QuattMpcSensor)
    s._thermal_loaded = s._highres_loaded = True
    s._thermal_store = MagicMock()
    s._thermal_store.model = OnlineRCModel()      # g begint op 5,0
    s._highres_store = MagicMock()
    s._highres_store.log = HighResLog.from_dict({"samples": [r + [None] for r in rows]})
    s.coordinator = MagicMock()
    s.coordinator.data.heat_loss_hp.slope = -U
    s.coordinator.data.heat_loss_hp.balance_point = balance_point
    s._resolve_room_setpoint = lambda: (20.0, "thermostaat")
    return s


def test_sensor_neemt_de_laatste_stookdagen():
    s = _sensor(_rows(14, now=time.time()))
    s._refresh_u_prior()
    p = s._thermal_store.model.params
    assert p["constant_gain_w"] == pytest.approx(300, abs=1)
    assert p["constant_gain_source"] == "laatste stookdagen"
    terug = OnlineRCModel.from_dict(s._thermal_store.model.to_dict())
    assert terug.params["constant_gain_source"] == "laatste stookdagen"


@pytest.mark.parametrize("rows, verwacht", [
    (_rows(3, now=time.time()), U * 3.0),
    # 6.300 W: ketel telt niet mee. De zon gaat er niet af (naspeling 28-12).
    (_rows(14, heat=600.0, t_out=-5.0, now=time.time()), U * 3.0),
])
def test_sensor_valt_terug_op_de_warmteverliesanalyse(rows, verwacht):
    s = _sensor(rows)
    s._refresh_u_prior()
    p = s._thermal_store.model.params
    assert p["constant_gain_w"] == pytest.approx(verwacht, abs=1)
    assert p["constant_gain_source"] == "warmteverliesanalyse"


class TestVasthouden:
    """Analyse 28-12-2026, §1c: niet terugspringen zodra de stookdagen opraken."""

    def _na(self, s, dagen_later: float):
        nu = time.time() + dagen_later * 86400
        s._highres_store.log = HighResLog.from_dict(
            {"samples": [r + [None] for r in _rows(3, now=nu)]})
        with pytest.MonkeyPatch.context() as mp:
            from custom_components.quatt_stooklijn import sensor as sensor_mod
            mp.setattr(sensor_mod.dt_util, "utcnow",
                       lambda: datetime.fromtimestamp(nu, timezone.utc))
            s._refresh_u_prior()
        return s._thermal_store.model.params

    def test_houdt_de_laatste_waarde_vast(self):
        s = _sensor(_rows(14, now=time.time()))
        s._refresh_u_prior()
        p = self._na(s, 5)
        assert p["constant_gain_w"] == pytest.approx(300, abs=1)
        assert p["constant_gain_source"] == P_C_SOURCE_HELD
        # Ook een tweede uur, en na een herstart.
        s._thermal_store.model = OnlineRCModel.from_dict(s._thermal_store.model.to_dict())
        p = self._na(s, 6)
        assert p["constant_gain_source"] == P_C_SOURCE_HELD

    def test_na_een_maand_de_warmteverliesanalyse(self):
        s = _sensor(_rows(14, now=time.time()))
        s._refresh_u_prior()
        p = self._na(s, P_C_HOLD_DAYS + 1)
        assert p["constant_gain_w"] == pytest.approx(U * 3.0)
        assert p["constant_gain_source"] == "warmteverliesanalyse"

    def test_nooit_een_waarde_dan_meteen_de_analyse(self):
        s = _sensor(_rows(3, now=time.time()))
        assert not s._thermal_store.model.hold_recent_p_c(time.time())
        s._refresh_u_prior()
        assert s._thermal_store.model.params["constant_gain_source"] == "warmteverliesanalyse"

    def test_opslag_van_beta42_krijgt_het_moment_van_de_laatste_update(self):
        m = OnlineRCModel()
        m.set_p_c_anchor(300.0, P_C_SOURCE_RECENT)
        m._prev_timestamp = datetime.fromtimestamp(NOW, timezone.utc)
        data = m.to_dict()
        del data["p_c_recent_at"]
        terug = OnlineRCModel.from_dict(data)
        assert terug.hold_recent_p_c(NOW + 86400)
        assert not OnlineRCModel.from_dict(data).hold_recent_p_c(
            NOW + (P_C_HOLD_DAYS + 1) * 86400)

    def test_bronwissel_staat_in_het_log(self, caplog):
        import logging

        m = OnlineRCModel()
        m.set_p_c_anchor(300.0, P_C_SOURCE_RECENT, at=NOW)
        with caplog.at_level(logging.INFO):
            m.set_p_c_anchor(840.0)
            m.set_p_c_anchor(840.0)
        regels = [r.getMessage() for r in caplog.records if "bron van P_c" in r.getMessage()]
        assert regels == ["RC model: bron van P_c laatste stookdagen → warmteverliesanalyse "
                          "(300 → 840 W)"]


def test_minder_warmtewinst_in_de_winter_maakt_het_huis_niet_zwaarder():
    """Testhuis 26-12-2026: P_c zakte van ~850 naar ~150 W, het vaste anker
    bleef staan en C liep weg. Zelfde huis, zelfde ruis, beide ankers."""
    c_true = 14000.0

    def speel(recent: bool) -> float:
        rng = np.random.default_rng(3)
        m = OnlineRCModel()
        m.initialise_from_batch(U)
        m.set_u_prior(U)
        m.set_p_c_anchor(850.0)
        t0 = datetime(2026, 11, 1, tzinfo=timezone.utc)
        t_in, rows, q_prev = 20.0, [], None
        for h in range(24 * 60):
            now = t0 + timedelta(hours=h)
            p_c = 850.0 if h < 24 * 30 else 150.0
            t_out = 6.0 + 3.0 * np.sin(2 * np.pi * h / 24) + 3.0 * np.sin(h / 55.0)
            q = max(0.0, U * (20.0 - t_out) - 850.0 + 3000.0 * (20.0 - t_in)
                    + rng.normal(0, 700))
            if recent and h % 24 == 0:
                p = recent_constant_gain(rows, now.timestamp(), U, 0.0)
                if p is not None:
                    m.set_p_c_anchor(p)
            m.update(t_in, t_out, q, 0.0, now, q_hp_interval_w=q_prev)
            rows += [[now.timestamp() + 300 * i + 1, t_in, t_out, q, 0.0] for i in range(12)]
            t_in += (q + p_c - U * (t_in - t_out)) / c_true
            q_prev = q
        return m.raw_params["C"]

    vast, recent = speel(False), speel(True)
    assert abs(recent - c_true) < abs(vast - c_true)
    assert recent == pytest.approx(c_true, rel=0.10)
