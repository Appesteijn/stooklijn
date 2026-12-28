"""Schaduwmeting: warmtevraag met de zonverwachting van de dag."""

from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta, timezone
import json
import math
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from zoneinfo import ZoneInfo

import pytest

import custom_components.quatt_stooklijn.sensor as sensor_mod
from custom_components.quatt_stooklijn.analysis.heat_loss import (
    HeatLossResult,
    calculate_heat_loss,
)
from custom_components.quatt_stooklijn.analysis.solar_demand import (
    MIN_LEARN_DAYS,
    MIN_LEARN_DAYS_WIND,
    Day,
    SolarDemandLog,
    day_means,
    day_sums,
    fit,
    fit_wind,
    refit,
)
from custom_components.quatt_stooklijn.analysis.solar_forecast_log import SolarForecastLog
from custom_components.quatt_stooklijn.coordinator import QuattStooklijnData
from custom_components.quatt_stooklijn.sensor import QuattSolarDemandSensor

from tests.test_mpc_attributen_json import json_bytes

AMS = ZoneInfo("Europe/Amsterdam")
U, T0, K = 280.0, 18.5, 400.0      # K in W per kWh/m²
VAST = 16.5
START = date(2026, 11, 1)


def _zon(i):
    return 0.3 + 1.2 * ((i * 7) % 10) / 10


def _temp(i):
    return 4.0 + 3.0 * math.sin(i)


def _huis(dagen=40, verwacht=None):
    """Een huis dat precies doet wat het model zegt."""
    log = SolarDemandLog()
    for i in range(dagen):
        zon = _zon(i)
        log.days[START + timedelta(days=i)] = Day(
            sun_ahead=verwacht(i) if verwacht else zon, sun_latest=zon,
            heat_w=U * (T0 - _temp(i)) - K * zon, temp=_temp(i), zero_point=VAST)
    return log


class TestDagsom:
    def test_lokale_dag_in_kwh(self):
        uren = [(datetime(2026, 12, 12, h, tzinfo=AMS), 100.0 if 10 <= h < 15 else 0.0)
                for h in range(24)]
        assert day_sums(uren) == {date(2026, 12, 12): pytest.approx(0.5)}

    def test_halve_dag_telt_niet(self):
        assert day_sums([(datetime(2026, 12, 12, h), 100.0) for h in range(12)]) == {}


class TestLeren:
    def test_vindt_nulpunt_en_zon_terug(self):
        f = _huis().fit_before(START + timedelta(days=40), U)
        assert f.zero_point == pytest.approx(T0)
        assert f.watt_per_kwh == pytest.approx(K)

    def test_te_weinig_dagen(self):
        log = _huis(MIN_LEARN_DAYS - 1)
        assert log.fit_before(START + timedelta(days=60), U) is None

    def test_leert_niet_van_de_dag_zelf_of_later(self):
        log = _huis()
        dag = START + timedelta(days=20)
        voor = log.fit_before(dag, U)
        for d in log.days:
            if d >= dag:
                log.days[d].heat_w = 9999.0
        assert log.fit_before(dag, U) == voor

    def test_zon_verhoogt_de_vraag_nooit(self):
        f = fit([(s, 2000 + 500 * s, 5.0) for s in range(20)], U)
        assert f.watt_per_kwh == 0.0

    def test_niet_doortrekken_boven_de_zonnigste_dag(self):
        f = _huis().fit_before(START + timedelta(days=40), U)
        assert f.demand(U, 5.0, 9.0) == f.demand(U, 5.0, f.max_sun)

    def test_dag_zonder_warmte_leert_niet_mee(self):
        log = _huis()
        voor = log.fit_before(START + timedelta(days=40), U)
        log.days[START + timedelta(days=39)].heat_w = 0.0
        na = log.fit_before(START + timedelta(days=40), U)
        assert na.days == voor.days - 1 and na.zero_point == pytest.approx(T0)


class TestScore:
    def test_juiste_zon_geen_fout(self):
        s = _huis().score(U)
        assert s["dagen"] == 40 - MIN_LEARN_DAYS
        assert s["alle"]["met_zon"]["fout_w"] == 0
        assert s["alle"]["vast"]["fout_w"] > 100
        assert s["alle"]["zonder_zon"]["fout_w"] > 50
        assert s["donker"]["vast"]["afwijking_w"] < s["zonnig"]["vast"]["afwijking_w"]

    def test_slechte_verwachting_is_te_onderscheiden(self):
        s = _huis(verwacht=lambda i: _zon(i + 3)).score(U)["alle"]
        assert s["zon_achteraf"]["fout_w"] == 0
        assert s["met_zon"]["fout_w"] > 50

    def test_alle_varianten_over_dezelfde_dagen(self):
        log = _huis()
        log.days[START + timedelta(days=30)].sun_ahead = None
        s = log.score(U)
        assert {v["dagen"] for v in s["alle"].values()} == {s["dagen"]}

    def test_zonnige_dag_zonder_warmte_telt_zomer_en_koelen_niet(self):
        log = _huis()
        n = log.score(U)["dagen"]
        extra = START + timedelta(days=40)
        log.days[extra] = Day(1.5, 1.5, 0.0, 10.0, VAST)      # vast vraagt, niets nodig
        assert log.score(U)["dagen"] == n + 1
        log.days[extra] = Day(1.5, 1.5, 0.0, 25.0, VAST)      # zomer
        assert log.score(U)["dagen"] == n
        log.days[extra] = Day(1.5, 1.5, -500.0, 10.0, VAST)   # koelen
        assert log.score(U)["dagen"] == n

    def test_leeg(self):
        assert SolarDemandLog().score(U)["dagen"] == 0


class TestVastleggen:
    def test_verwachting_ligt_om_middernacht_vast(self):
        log, d = SolarDemandLog(), START
        log.record_forecast(d - timedelta(days=1), {d: 1.0}, 16.5)
        log.record_forecast(d - timedelta(days=1), {d: 1.2}, 16.5)
        assert log.record_forecast(d, {d: 0.4}, 17.0)
        dag = log.days[d]
        assert (dag.sun_ahead, dag.sun_latest, dag.zero_point) == (1.2, 0.4, 16.5)
        assert log.sun_for(d) == (1.2, True)

    def test_pas_overdag_gestart(self):
        log = SolarDemandLog()
        log.record_forecast(START, {START: 0.8}, 16.5)
        assert log.sun_for(START) == (0.8, False)

    def test_lopende_dag_en_onbekende_dag_krijgen_geen_meting(self):
        log = SolarDemandLog()
        log.record_forecast(START, {START: 0.8}, 16.5)
        rij = [{"date": START.isoformat(), "heat": 2000, "temp": 5},
               {"date": "2026-10-01", "heat": 2000, "temp": 5}, {"date": None}]
        assert not log.record_measured(START, rij)
        assert log.record_measured(START + timedelta(days=1), rij)
        assert log.days[START].heat_w == 2000 and len(log) == 1

    def test_rondreis_json(self):
        log = _huis(3)
        terug = SolarDemandLog.from_dict(json.loads(json.dumps(log.to_dict())))
        assert terug.days == log.days
        assert len(SolarDemandLog.from_dict({"days": {"x": [1], "2026-11-01": None}})) == 0

    def test_terugvullen_gebruikt_de_vroegste_verwachting(self):
        uurlog = SolarForecastLog()
        begin = datetime(2026, 11, 10, tzinfo=AMS)
        for h in range(24):
            start = int((begin + timedelta(hours=h)).timestamp())
            uurlog._f[start] = {0: 50.0, 12: 100.0}
        lokaal = lambda ts: datetime.fromtimestamp(ts, AMS)  # noqa: E731
        log = SolarDemandLog()
        assert log.seed(uurlog, date(2026, 11, 12), lokaal, 16.5) == 1
        dag = log.days[date(2026, 11, 10)]
        assert (dag.sun_ahead, dag.sun_latest, dag.seeded) == (2.4, 1.2, True)
        # Alleen korte vooruitkijktijden: geen eerlijke voorspelling, dus niet.
        for slot in uurlog._f.values():
            slot.pop(12)
        assert SolarDemandLog().seed(uurlog, date(2026, 11, 12), lokaal, 16.5) == 0


def test_warmteverliesanalyse_geeft_alle_dagen_met_datum():
    import pandas as pd

    df = pd.DataFrame(
        {"avg_temperatureOutside": [5.0, 6.0, 20.0], "totalHeatPerHour": [3000.0, 2800.0, 0.0]},
        index=pd.to_datetime(["2026-12-01", "2026-12-02", "2026-12-03"]))
    assert calculate_heat_loss(df).days[-1] == {"date": "2026-12-03", "temp": 20.0, "heat": 0.0}


C, V = 14.0, 4.0      # W/K per m/s, en de wind waarbij U geldt


def _wind(i):
    return 1.0 + (i * 3) % 7


def _huis_wind(dagen=60, verwacht=None):
    log = _huis(dagen)
    for i, dag in enumerate(log.days.values()):
        dag.heat_w += C * (_wind(i) - V) * (20.0 - dag.temp)
        dag.wind_latest = _wind(i)
        dag.wind_ahead = verwacht(i) if verwacht else _wind(i)
    return log


class TestWind:
    NA = START + timedelta(days=60)

    def test_vindt_zon_en_wind_terug(self):
        f = _huis_wind().wind_fit_before(self.NA, U)
        # De wind is gecentreerd op het gemiddelde van de leerdagen, niet op V;
        # dat verschil maal het temperatuurverschil past niet precies in T_0.
        assert f.watt_per_k_ms == pytest.approx(C, rel=0.02)
        assert f.watt_per_kwh == pytest.approx(K, rel=0.02)
        assert f.demand(U, 5.0, 1.0, 6.0) == pytest.approx(
            U * (T0 - 5.0) - K + C * 2.0 * 15.0, abs=5)

    def test_te_weinig_dagen(self):
        log = _huis_wind(MIN_LEARN_DAYS_WIND - 1)
        assert log.wind_fit_before(self.NA, U) is None
        assert log.wind_days(self.NA) == MIN_LEARN_DAYS_WIND - 1

    def test_wind_levert_nooit_warmte(self):
        rijen = [(_zon(i), _wind(i), U * (T0 - 5.0) - K * _zon(i) - 100 * _wind(i), 5.0)
                 for i in range(40)]
        f = fit_wind(rijen, U)
        zon = fit([(s, h, t) for s, _w, h, t in rijen], U)
        assert f.watt_per_k_ms == 0.0
        assert f.watt_per_kwh == pytest.approx(zon.watt_per_kwh)
        assert f.zero_point == pytest.approx(zon.zero_point)

    def test_constante_wind_is_alleen_zon(self):
        f = fit_wind([(_zon(i), 3.0, 3000 - K * _zon(i), 5.0) for i in range(40)], U)
        assert f.watt_per_k_ms == 0.0 and f.watt_per_kwh == pytest.approx(K)

    def test_zon_en_wind_niet_te_scheiden(self):
        f = fit_wind([(_zon(i), 6.0 - _zon(i), 3000 - K * _zon(i), 5.0)
                      for i in range(40)], U)
        assert f.watt_per_k_ms == 0.0 and f.watt_per_kwh == pytest.approx(K)

    def test_niet_doortrekken_boven_de_hardste_wind(self):
        f = _huis_wind().wind_fit_before(self.NA, U)
        assert f.demand(U, 5.0, 1.0, 20.0) == f.demand(U, 5.0, 1.0, f.max_wind)

    def test_score_wint_en_verandert_de_zon_niet(self):
        log = _huis_wind()
        s = log.wind_score(U)
        assert s["dagen"] == 60 - MIN_LEARN_DAYS_WIND
        assert s["alle"]["met_zon_en_wind"]["fout_w"] < 10
        assert s["alle"]["met_zon"]["fout_w"] > 100
        voor = log.score(U)
        for dag in log.days.values():
            dag.wind_ahead = dag.wind_latest = None
        assert log.score(U) == voor and log.wind_score(U)["dagen"] == 0

    def test_slechte_windverwachting_is_te_onderscheiden(self):
        s = _huis_wind(verwacht=lambda i: _wind(i + 2)).wind_score(U)["alle"]
        assert s["wind_achteraf"]["fout_w"] < 10 < 50 < s["met_zon_en_wind"]["fout_w"]

    def test_wind_ligt_om_middernacht_vast(self):
        log, gisteren = SolarDemandLog(), START - timedelta(days=1)
        log.record_forecast(gisteren, {START: 1.0}, 16.5, {START: 5.0})
        assert log.record_forecast(START, {START: 1.0}, 16.5, {START: 8.0})
        assert not log.record_forecast(START, {START: 1.0}, 16.5, {})
        assert (log.days[START].wind_ahead, log.days[START].wind_latest) == (5.0, 8.0)
        assert log.wind_for(START) == (5.0, True)

    def test_opslag_heen_en_terug_en_oude_opslag(self):
        log = _huis_wind(3)
        data = json.loads(json.dumps(log.to_dict()))
        assert SolarDemandLog.from_dict(data).days == log.days
        # Zes kolommen, zoals beta.35 t/m beta.37 ze lezen en schrijven.
        assert all(len(rij) == 6 for rij in data["days"].values())
        del data["wind"]
        oud = SolarDemandLog.from_dict(data)
        assert len(oud) == 3 and oud.wind_for(START) is None

    def test_daggemiddelde(self):
        uren = [(datetime(2026, 12, 12, h), float(h % 2)) for h in range(24)]
        assert day_means(uren) == {date(2026, 12, 12): 0.5}


class TestSensor:
    NU = datetime(2026, 12, 12, 10, 0, tzinfo=AMS)

    def _sensor(self, monkeypatch, log=None, controller=None, t_out=5.0):
        monkeypatch.setattr(sensor_mod.dt_util, "now", lambda *a: self.NU)

        class _Fake(QuattSolarDemandSensor):
            _outdoor_entity = "sensor.buiten"

            def _openquatt(self):
                return controller or {}

        s = _Fake.__new__(_Fake)
        dagen = [{"date": d.isoformat(), "heat": v.heat_w, "temp": v.temp}
                 for d, v in (log or SolarDemandLog()).days.items()]
        s.coordinator = SimpleNamespace(data=QuattStooklijnData(heat_loss_hp=HeatLossResult(
            heat_loss_coefficient=U, balance_point=VAST, days=dagen)))
        vandaag = self.NU.replace(hour=0)
        s._mpc = SimpleNamespace(
            _solar_forecast_loaded=True, solar_forecast_log=SolarForecastLog(),
            forecast_hours=lambda: [
                (vandaag + timedelta(hours=h), 100.0 if 10 <= h % 24 < 20 else 0.0)
                for h in range(47)],
            wind_hours=lambda: [(vandaag + timedelta(hours=h), 6.0) for h in range(48)])
        s.hass = MagicMock()
        staat = SimpleNamespace(state=str(t_out), attributes={},
                                last_reported=datetime.now(timezone.utc),
                                last_updated=datetime.now(timezone.utc))
        s.hass.states.get = lambda e: staat if e == "sensor.buiten" else None
        s._store = MagicMock()
        s._stale_logged = False
        s._log, s._loaded, s._seeded = log or SolarDemandLog(), True, False
        s._score = s._fit_key = s._fit = s._fit_no_sun = None
        s._fit_wind = s._wind_score = None
        s._refit_job = s._refit_task = None
        s.async_write_ha_state = MagicMock()
        s.executor_calls = []

        async def executor(func, *args):
            s.executor_calls.append(func)
            return func(*args)

        def create_task(coro):
            # Meteen uitvoeren: de tests lezen de uitkomst na _collect().
            asyncio.run(coro)
            return SimpleNamespace(done=lambda: True)

        s.hass.async_add_executor_job = executor
        s.hass.async_create_task = create_task
        return s

    def test_vraag_met_zon(self, monkeypatch):
        s = self._sensor(monkeypatch, _huis())
        s._collect()
        assert s.native_value == round(U * (T0 - 5.0) - K * 1.0)
        a = s.extra_state_attributes
        assert a["gekoppeld"] is False and a["reden"] is None
        assert a["vraag_vast_w"] == round(U * (VAST - 5.0))
        assert a["zon_verwacht_kwh_m2"] == 1.0 and a["zon_van_tevoren"] is False
        assert a["score"]["dagen"] > 0
        json_bytes(a)
        s._store.async_delay_save.assert_called_once()

    def test_tweede_keer_geen_nieuws_geen_schrijfactie(self, monkeypatch):
        s = self._sensor(monkeypatch, _huis())
        s._collect()
        score = s._score
        s._collect()
        s._store.async_delay_save.assert_called_once()
        assert s._score is score

    def test_rekenen_loopt_via_de_executor(self, monkeypatch):
        s = self._sensor(monkeypatch, _huis())
        taken = []
        s.hass.async_create_task = lambda coro: taken.append(coro) or SimpleNamespace(
            done=lambda: False)
        with patch.object(SolarDemandLog, "score", side_effect=AssertionError("op de loop")):
            s._collect()
        # Op de loop alleen vastleggen en kopiëren; het rekenen is een taak.
        assert len(taken) == 1 and s._score is None
        asyncio.run(taken[0])
        assert s.executor_calls == [refit]
        assert s._score is not None and s._score["dagen"] > 0
        s.async_write_ha_state.assert_called_once()

    def test_nieuwere_opdracht_wint(self, monkeypatch):
        s = self._sensor(monkeypatch, _huis())
        s.hass.async_create_task = lambda coro: (coro.close(), SimpleNamespace(done=lambda: False))[1]
        s._collect()
        eerste = s._refit_job
        s._fit_key = None
        s._collect()  # taak loopt nog: geen tweede taak, wel een nieuwe opdracht
        assert s._refit_job is not eerste
        gezien = []

        async def executor(func, log, day, u):
            gezien.append(u)
            if len(gezien) == 1:
                s._refit_job = (log, day, u + 1.0)  # komt binnen tijdens het rekenen
            return func(log, day, u)

        s.hass.async_add_executor_job = executor
        asyncio.run(s._async_refit())
        assert gezien == [U, U + 1.0]
        s.async_write_ha_state.assert_called_once()

    def test_fout_laat_de_vorige_uitkomst_staan(self, monkeypatch):
        s = self._sensor(monkeypatch, _huis())
        s._collect()
        score = s._score
        s._fit_key = None
        s.hass.async_add_executor_job = AsyncMock(side_effect=ValueError("stuk"))
        s._collect()
        assert s._score is score and s._fit_key is None

    def test_kopie_staat_los_van_het_logboek(self):
        log = _huis()
        dag = next(iter(log.days))
        kopie = log.copy()
        log.days[dag].heat_w = -1.0
        assert kopie.days[dag].heat_w != -1.0
        assert kopie.to_dict() != log.to_dict()

    def test_vraag_met_wind(self, monkeypatch):
        s = self._sensor(monkeypatch, _huis_wind(41))
        s._collect()
        a = s.extra_state_attributes
        gem = a["wind_gemiddeld_ms"]
        assert a["extra_w_per_k_per_ms"] == C and a["reden_wind"] is None
        assert a["wind_verwacht_ms"] == 6.0 and a["wind_van_tevoren"] is False
        verwacht = U * (T0 - 5.0) - K * 1.0 + C * (6.0 - V) * 15.0
        assert a["vraag_met_zon_en_wind_w"] == pytest.approx(verwacht, abs=1)
        assert gem == pytest.approx(V, abs=0.5) and a["score_wind"]["dagen"] > 0
        # De stand zelf blijft de vraag met alleen zon.
        assert s.native_value == round(s._fit.demand(U, 5.0, 1.0))
        json_bytes(a)

    def test_zonder_wind_gaat_de_zon_door(self, monkeypatch):
        s = self._sensor(monkeypatch, _huis())
        s._mpc.wind_hours = lambda: []
        s._collect()
        a = s.extra_state_attributes
        assert s.native_value is not None and a["vraag_met_zon_en_wind_w"] is None
        assert f"0 van {MIN_LEARN_DAYS_WIND}" in a["reden_wind"]
        assert a["score_wind"]["dagen"] == 0
        json_bytes(a)

    def test_wind_hoort_bij_de_stempel_zelf(self, monkeypatch):
        monkeypatch.setattr(sensor_mod.dt_util, "get_default_time_zone", lambda: AMS)
        mpc = sensor_mod.QuattMpcSensor.__new__(sensor_mod.QuattMpcSensor)
        mpc._solar_times, mpc._solar_radiation = ["2026-12-12T00:00"], [0]
        mpc._wind_speed = [4.5]
        mpc._solar_fetched_at = sensor_mod.dt_util.utcnow()
        (uur, wind), = mpc.wind_hours()
        assert uur.isoformat()[:13] == "2026-12-12T00" and wind == 4.5
        mpc._solar_fetched_at -= timedelta(hours=9)
        assert mpc.wind_hours() == []

    def test_zonder_leerdagen_een_reden(self, monkeypatch):
        s = self._sensor(monkeypatch)
        s._collect()
        assert s.native_value is None
        assert "stookdagen" in s.extra_state_attributes["reden"]
        json_bytes(s.extra_state_attributes)

    def test_slapende_regelaar_bewaart_geen_nulpunt(self, monkeypatch):
        from custom_components.quatt_stooklijn.discovery import ROLE_PH_ZERO_POWER_TEMP

        s = self._sensor(monkeypatch, controller={ROLE_PH_ZERO_POWER_TEMP: "number.oq_t0"})
        s._collect()
        assert s._log.days[self.NU.date()].zero_point is None
        assert not s._seeded

    def test_verwachte_uren_zijn_het_begin_van_het_uur(self, monkeypatch):
        monkeypatch.setattr(sensor_mod.dt_util, "get_default_time_zone", lambda: AMS)
        mpc = sensor_mod.QuattMpcSensor.__new__(sensor_mod.QuattMpcSensor)
        mpc._solar_times, mpc._solar_radiation = ["2026-12-12T00:00", "2026-12-12T11:00"], [0, 80]
        mpc._solar_fetched_at = sensor_mod.dt_util.utcnow()
        uren = mpc.forecast_hours()
        assert [u[0].isoformat()[:13] for u in uren] == ["2026-12-11T23", "2026-12-12T10"]
        mpc._solar_fetched_at -= timedelta(hours=9)
        assert mpc.forecast_hours() == []
