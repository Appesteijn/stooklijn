"""Ontdooiteller met buitentemperatuur en luchtvochtigheid (Tweakers 29-11-2026)."""

from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pytest

from custom_components.quatt_stooklijn.defrost import (
    MERGE_GAP_S,
    SAMPLE_MAX_GAP_S,
    DefrostTracker,
    dew_point,
)

T0 = datetime(2026, 11, 29, 0, 0, tzinfo=timezone.utc).timestamp()
TZ = ZoneInfo("Europe/Amsterdam")


def _run(tracker, start, seconds, defrosting, power, t_out=1.0, rh=90.0, step=30):
    ts = start
    while ts < start + seconds:
        tracker.sample(ts, defrosting, power, t_out, rh)
        ts += step
    return ts


class TestTellen:
    def test_een_ontdooiing_met_duur_en_warmte(self):
        t = DefrostTracker()
        ts = _run(t, T0, 600, False, 4000)
        ts = _run(t, ts, 480, True, -3000)            # 8 min, 3 kW uit het water
        ts = _run(t, ts, 600, False, 4000)
        assert len(t.events) == 1
        s = t.summary(T0, ts, ts)
        assert s["aantal"] == 1
        assert s["minuten"] == pytest.approx(8.0, abs=0.6)
        assert s["warmte_kwh"] == pytest.approx(3.0 * 8 / 60, rel=0.08)
        assert s["warmte_pct"] > 0

    def test_kort_gat_in_de_vlag_is_een_ontdooiing(self):
        t = DefrostTracker()
        ts = _run(t, T0, 240, True, -2000)
        ts = _run(t, ts, MERGE_GAP_S - 30, False, 500)
        ts = _run(t, ts, 240, True, -2000)
        assert len(t.events) == 1

    def test_lang_gat_zijn_er_twee(self):
        t = DefrostTracker()
        ts = _run(t, T0, 240, True, -2000)
        ts = _run(t, ts, 3600, False, 4000)
        _run(t, ts, 240, True, -2000)
        assert len(t.events) == 2

    def test_meetgat_wordt_niet_ingevuld(self):
        t = DefrostTracker()
        t.sample(T0, False, 4000, 1.0, 90.0)
        t.sample(T0 + SAMPLE_MAX_GAP_S + 600, False, 4000, 1.0, 90.0)
        assert sum(b["run_s"] for b in t.hours.values()) == 0

    def test_meetgat_midden_in_een_ontdooiing_sluit_hem(self):
        t = DefrostTracker()
        _run(t, T0, 120, True, -2000)
        t.sample(T0 + 3600, False, 4000)
        assert t.events[-1]["end"] is not None
        assert t.events[-1]["end"] < T0 + 200

    def test_draaiuren_alleen_boven_drempel(self):
        t = DefrostTracker()
        ts = _run(t, T0, 3600, False, 100)            # stand-by
        ts = _run(t, ts, 2 * 3600, False, 4000)
        s = t.summary(T0, ts, ts)
        assert s["draaiuren"] == pytest.approx(2.0, abs=0.02)
        assert s["per_draaiuur"] == 0.0


class TestOpslag:
    def test_rondgang(self):
        t = DefrostTracker()
        ts = _run(t, T0, 600, True, -2000)
        _run(t, ts, 600, False, 4000)
        u = DefrostTracker.from_dict(t.to_dict())
        assert len(u.events) == 1 and u.events[0]["end"] is not None
        assert u.summary(T0, ts + 600, ts + 600)["aantal"] == 1
        assert set(u.hours) == set(t.hours)

    def test_open_ontdooiing_bij_stoppen_wordt_gesloten(self):
        t = DefrostTracker()
        _run(t, T0, 300, True, -2000)
        data = t.to_dict()
        u = DefrostTracker.from_dict(data)
        assert u.events[-1]["end"] == pytest.approx(data["last_ts"])

    def test_kapotte_opslag(self):
        assert DefrostTracker.from_dict(None).events == []
        assert DefrostTracker.from_dict({"events": [{"x": 1}], "hours": {"a": {}}}).events == []

    def test_opruimen(self):
        t = DefrostTracker()
        ts = _run(t, T0, 300, True, -2000)
        t.sample(ts, False, 4000)
        t.prune(T0 + 100 * 86400)
        assert t.events == [] and t.hours == {}

    def test_lopende_ontdooiing_blijft_staan(self):
        t = DefrostTracker()
        _run(t, T0, 300, True, -2000)
        t.prune(T0 + 100 * 86400)
        assert len(t.events) == 1


class TestWeer:
    def test_dauwpunt(self):
        assert dew_point(20.0, 50.0) == pytest.approx(9.3, abs=0.1)
        assert dew_point(1.0, 100.0) == pytest.approx(1.0, abs=0.05)
        assert dew_point(None, 80) is None and dew_point(5.0, 0) is None

    def test_tabel_per_draaiuur(self):
        """Vochtig: elk uur een ontdooiing. Droog: geen. Per draaiuur, per vak."""
        t = DefrostTracker()
        ts = T0
        for _ in range(6):
            ts = _run(t, ts, 480, True, -2000, t_out=1.0, rh=95.0)
            ts = _run(t, ts, 3120, False, 4000, t_out=1.0, rh=95.0)
        for _ in range(6):
            ts = _run(t, ts, 3600, False, 4000, t_out=1.0, rh=70.0)
        rows = {r["vocht"]: r for r in t.table(T0)}
        assert rows["≥95"]["per_draaiuur"] == pytest.approx(1.0, abs=0.05)
        assert rows["<75"]["per_draaiuur"] == 0.0
        assert all(r["buiten"] == "0 tot 2" for r in rows.values())

    def test_vak_met_te_weinig_uren_valt_weg(self):
        t = DefrostTracker()
        ts = _run(t, T0, 2 * 3600, False, 4000, rh=80.0)
        assert t.table(T0) == []

    def test_per_dag_lokaal(self):
        t = DefrostTracker()
        _run(t, T0, 600, True, -2000)
        dagen = t.per_day(datetime.fromtimestamp(T0 + 3600, timezone.utc), TZ)
        assert dagen[0]["datum"] == "2026-11-29" and dagen[0]["aantal"] == 1

    def test_laatste(self):
        t = DefrostTracker()
        _run(t, T0, 300, True, -2000)
        last = t.last_event(T0 + 300, TZ)
        assert last["bezig"] is True and last["start"].startswith("2026-11-29T01:00")


class _St:
    def __init__(self, state, **attrs):
        self.state = state
        self.attributes = attrs


class TestSensor:
    def _sensor(self, options, states):
        from unittest.mock import MagicMock

        from custom_components.quatt_stooklijn.defrost import QuattDefrostSensor

        s = QuattDefrostSensor.__new__(QuattDefrostSensor)
        s.hass = MagicMock()
        s.hass.states.get = lambda e: states.get(e)
        s._entry = MagicMock()
        s._entry.data = {}
        s._entry.options = options
        return s

    def test_eigen_vochtsensor_gaat_voor(self):
        s = self._sensor(
            {"outdoor_humidity_entity": "sensor.buiten_vocht", "weather_entity": "weather.home"},
            {"sensor.buiten_vocht": _St("82"), "weather.home": _St("rainy", humidity=95)},
        )
        assert s._humidity() == (82.0, "sensor.buiten_vocht")

    def test_anders_de_weer_entity(self):
        s = self._sensor(
            {"outdoor_humidity_entity": "sensor.buiten_vocht", "weather_entity": "weather.home"},
            {"sensor.buiten_vocht": _St("unavailable"), "weather.home": _St("rainy", humidity=95)},
        )
        assert s._humidity() == (95.0, "weather.home")

    def test_niets_bruikbaar(self):
        s = self._sensor({"weather_entity": "weather.home"}, {"weather.home": _St("rainy")})
        assert s._humidity() == (None, None)

    @pytest.mark.asyncio
    async def test_state_alleen_bij_wissel_of_om_de_tien_tikken(self, monkeypatch):
        from unittest.mock import AsyncMock, MagicMock

        import custom_components.quatt_stooklijn.sensor as sensor_mod
        from custom_components.quatt_stooklijn.defrost import STATE_EVERY_TICKS

        s = self._sensor({}, {})
        s._tracker = DefrostTracker()
        s._backfill = None
        s._store = MagicMock()
        s._store.async_save = AsyncMock()
        s._coordinator = MagicMock()
        s._power = lambda: 4000.0
        s._outdoor = lambda: 1.0
        s.async_write_ha_state = MagicMock()
        defrost = {"aan": False}
        monkeypatch.setattr(sensor_mod, "_defrosting", lambda *a: defrost["aan"])
        for _ in range(STATE_EVERY_TICKS - 1):
            await s._async_tick()
        assert s.async_write_ha_state.call_count == 0
        defrost["aan"] = True
        await s._async_tick()
        assert s.async_write_ha_state.call_count == 1
        s._store.async_save.assert_awaited()


class TestTerugblik:
    def _hist(self):
        """Twee uur: om :10 een ontdooiing (vlag 6 min, daarna 1 min negatief)."""
        from custom_components.quatt_stooklijn.defrost import replay_history

        power, flag = [], []
        for h in range(2):
            base = T0 + h * 3600
            power += [(base, 4000.0), (base + 960, -2500.0), (base + 1020, 4000.0)]
            flag += [(base + 600, True), (base + 960, False)]
        t_out = [(T0, 1.0)]
        rh = [(T0, 92.0)]
        return replay_history(T0, T0 + 2 * 3600, power, [flag], t_out, rh)

    def test_vlag_en_vermogen_samen_een_ontdooiing(self):
        h = self._hist()
        assert len(h.events) == 2
        s = h.summary(T0, T0 + 7200, T0 + 7200)
        # Per ontdooiing 6 min vlag + 1 min negatief vermogen.
        assert s["minuten"] == pytest.approx(2 * 7.0, abs=1.0)
        assert s["warmte_kwh"] == pytest.approx(2 * 2.5 / 60, rel=0.1)
        assert s["vocht_pct"] == 92 and s["buiten_c"] == 1.0

    def test_onbekend_vermogen(self):
        from custom_components.quatt_stooklijn.defrost import replay_history

        h = replay_history(T0, T0 + 3600, [(T0, None)], [], [], [])
        assert h.events == [] and h.summary(T0, T0 + 3600, T0 + 3600)["draaiuren"] == 0

    def test_lopende_ontdooiing_op_het_eind_gesloten(self):
        from custom_components.quatt_stooklijn.defrost import replay_history

        h = replay_history(T0, T0 + 600, [(T0, -2000.0)], [])
        assert h.events[-1]["end"] is not None

    def test_samenvoegen_voor_live(self):
        from custom_components.quatt_stooklijn.defrost import merge_before

        history = self._hist()
        live = DefrostTracker()
        _run(live, T0 + 7200, 1800, False, 4000)
        merge_before(history, live)
        assert len(live.events) == 2
        assert live.summary(T0, T0 + 9000, T0 + 9000)["draaiuren"] == pytest.approx(2.5, abs=0.05)

    def test_doorlopende_ontdooiing_telt_een_keer(self):
        from custom_components.quatt_stooklijn.defrost import merge_before, replay_history

        history = replay_history(T0, T0 + 300, [(T0, -2000.0)], [])
        live = DefrostTracker()
        _run(live, T0 + 330, 120, True, -2000)
        _run(live, T0 + 450, 300, False, 4000)
        merge_before(history, live)
        assert len(live.events) == 1
        assert sum(b["starts"] for b in live.hours.values()) == 1

    def test_overlappend_uur_opgeteld(self):
        from custom_components.quatt_stooklijn.defrost import merge_before

        history, live = DefrostTracker(), DefrostTracker()
        _run(history, T0, 1200, False, 4000)
        _run(live, T0 + 1500, 1200, False, 4000)
        merge_before(history, live)
        assert live.hours[int(T0)]["run_s"] == pytest.approx(1170 + 1170, abs=60)


class TestHistorieOphalen:
    def test_reeksen_en_vocht_uit_het_weer(self, monkeypatch):
        from types import SimpleNamespace

        import homeassistant.components.recorder.history as hist

        from custom_components.quatt_stooklijn.defrost import _fetch_history

        t = datetime.fromtimestamp(T0, timezone.utc)

        def row(state, **attrs):
            return SimpleNamespace(state=state, last_changed=t, last_updated=t, attributes=attrs)

        data = {
            "sensor.p": [row("4000"), row("unavailable")],
            "sensor.t": [row("1.5")],
            "binary_sensor.f": [row("on"), row("off")],
            "sensor.rh": [row("unknown")],
        }
        monkeypatch.setattr(hist, "state_changes_during_period",
                            lambda hass, s, e, eid, no_attributes=True: {eid: data.get(eid, [])},
                            raising=False)
        monkeypatch.setattr(hist, "get_significant_states",
                            lambda hass, s, e, ids, significant_changes_only=False:
                            {ids[0]: [row("rainy", humidity=93)]},
                            raising=False)
        out = _fetch_history(None, t, t, "sensor.p", "sensor.t", ["binary_sensor.f"],
                             "sensor.rh", "weather.home")
        assert [v for _, v in out["power"]] == [4000.0, None]
        assert out["t_out"][0][1] == 1.5
        assert [v for _, v in out["flags"][0]] == [True, False]
        assert out["rh"][0][1] == 93.0                    # eigen sensor leeg: weer
