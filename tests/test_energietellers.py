"""Energietellers (kWh) als invoer voor een warmtepomp zonder vermogenssensor.

Grenzen nagerekend op het testhuis, waar OpenQuatt zowel vermogen als tellers
heeft; zie analysis/energy_counter.py.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from custom_components.quatt_stooklijn import config_flow
from custom_components.quatt_stooklijn.analysis import energy_counter as ec
from custom_components.quatt_stooklijn.analysis import quatt as quatt_mod
from custom_components.quatt_stooklijn.const import (
    CONF_BOILER_HEAT_ENTITY,
    CONF_POWER_ENTITY,
    CONF_POWER_INPUT_ENTITY,
)

AMS = ZoneInfo("Europe/Amsterdam")
START = pd.Timestamp("2026-01-05", tz=AMS)
DAGEN = 12


@pytest.fixture(autouse=True)
def amsterdam(monkeypatch):
    for mod in (ec, quatt_mod):
        monkeypatch.setattr(mod.dt_util, "as_local", lambda d: d.astimezone(AMS))
        monkeypatch.setattr(mod.dt_util, "get_default_time_zone", lambda: AMS)


def _vermogen(dagen=DAGEN):
    """W per uur: elke dag anders, met een dagritme, nooit een rond getal."""
    u = np.arange(dagen * 24)
    return 3000.0 + 137.3 * (u // 24) + 411.7 * np.sin(u / 24 * 2 * np.pi)


def _rijen(change, start=START):
    return [
        {"start": (start + pd.Timedelta(hours=i)).timestamp(), "change": float(c)}
        for i, c in enumerate(change)
    ]


def _stap(wh, stap):
    stand = np.floor(np.cumsum(wh) / stap) * stap
    return np.diff(stand, prepend=0.0)


def _ververst(wh, uren):
    stand = pd.Series(np.cumsum(wh))
    stand[(np.arange(len(wh)) % uren) != uren - 1] = np.nan
    return stand.ffill().fillna(0).diff().fillna(0).to_numpy()


class TestBeoordeling:
    def test_fijne_teller_is_het_vermogen(self):
        w = _vermogen()
        t = ec.read_counter(_rijen(w))
        assert t.status == ec.FINE
        assert t.hourly.to_numpy() == pytest.approx(w)
        assert t.daily["2026-01-05"] == pytest.approx(w[:24].sum())
        assert len(t.daily) == DAGEN

    @pytest.mark.parametrize("stap", [1000, 500, 250])
    def test_grove_stappen_alleen_per_dag(self, stap):
        w = _vermogen()
        t = ec.read_counter(_rijen(_stap(w, stap)))
        assert t.status == ec.COARSE
        assert t.hourly is None
        assert t.daily["2026-01-10"] == pytest.approx(w[120:144].sum(), abs=stap)

    def test_stappen_van_100_wh_mogen_per_uur(self):
        assert ec.read_counter(_rijen(_stap(_vermogen(), 100))).status == ec.FINE

    def test_ververst_elke_drie_uur_alleen_per_dag(self):
        t = ec.read_counter(_rijen(_ververst(_vermogen(), 3)))
        assert t.status == ec.SPARSE
        assert t.hourly is None and len(t.daily) == DAGEN

    def test_ververst_eens_per_dag_telt_niet(self):
        t = ec.read_counter(_rijen(_ververst(_vermogen(), 24)))
        assert t.status == ec.TOO_SPARSE
        assert not t.daily and t.hourly is None

    def test_te_kort_om_te_beoordelen(self):
        t = ec.read_counter(_rijen(_vermogen(2)))
        assert t.status == ec.TOO_SHORT and t.hourly is None and len(t.daily) == 2

    @pytest.mark.parametrize("fout", [-52_000.0, 9_000_000.0])
    def test_sprong_van_de_teller_kost_die_dag(self, fout):
        w = _vermogen()
        w[30] = fout
        t = ec.read_counter(_rijen(w))
        assert "2026-01-06" not in t.daily and len(t.daily) == DAGEN - 1
        assert t.hourly.min() > 0

    def test_halve_eerste_dag_telt_niet_per_dag(self):
        t = ec.read_counter(_rijen(_vermogen()[10:], START + pd.Timedelta(hours=10)))
        assert "2026-01-05" not in t.daily

    def test_geen_statistiek(self):
        assert ec.read_counter(None).status == ec.NO_DATA


def _ophalen(warmte_change, vermogen=None):
    """De hele ophaalroutine voor een ander merk: tellers en buitentemperatuur."""
    u = np.arange(DAGEN * 24)
    temp = 8.0 - (u // 24)
    dag = lambda x: [  # noqa: E731
        {"start": (START + pd.Timedelta(days=d)).timestamp(), "mean": float(x[d * 24:(d + 1) * 24].mean())}
        for d in range(DAGEN)]
    uur = lambda x: [{"start": r["start"], "mean": r["change"]} for r in _rijen(x)]  # noqa: E731

    def _stats(hass, *, period, types, statistic_ids, **kw):
        if types == {"change"}:
            assert kw["units"] == {"energy": "Wh"}
            return {"warmte": _rijen(warmte_change), "stroom": _rijen(_vermogen() / 4)}
        f = dag if period == "day" else uur
        bron = {"t": f(temp)}
        if vermogen is not None:
            bron["p"] = f(vermogen)
        return {k: v for k, v in bron.items() if k in statistic_ids}

    async def _job(func):
        return func()

    cache = MagicMock()
    cache.get.return_value = None
    cache.get_stats.return_value = {"total_days": 0}
    hass = MagicMock()
    hass.config_entries.async_entries.return_value = []
    with (
        patch.object(quatt_mod, "_get_cache", AsyncMock(return_value=cache)),
        patch.object(quatt_mod, "_async_fetch_openquatt_daily", AsyncMock(return_value=pd.DataFrame())),
        patch.object(quatt_mod, "async_discover_quatt_entities", MagicMock(return_value={})),
        patch.object(quatt_mod, "async_resolve_entity", MagicMock(return_value=None)),
        patch.object(quatt_mod, "async_config_quatt_hubs", MagicMock(return_value=set())),
        patch.object(quatt_mod, "async_resolve_candidates",
                     lambda hass, conf, role, **kw: [conf] if isinstance(conf, str) else list(conf or [])),
        patch.object(quatt_mod, "get_instance",
                     MagicMock(return_value=SimpleNamespace(async_add_executor_job=_job))),
        patch.object(quatt_mod, "statistics_during_period", _stats),
    ):
        return asyncio.run(quatt_mod.async_fetch_quatt_insights(
            hass, "2026-01-05", "2026-01-16", power_entity="p" if vermogen is not None else None,
            temp_entity="t", heat_energy_entity="warmte", electric_energy_entity="stroom"))


class TestDoorDeAnalyse:
    def test_dagtabel_uurtabel_en_cop_zonder_vermogenssensor(self):
        w = _vermogen()
        uren, dagen = _ophalen(w)
        assert dagen.loc["2026-01-08", "totalHeatPerHour"] == pytest.approx(w[72:96].mean())
        assert dagen["averageCOP"].to_numpy() == pytest.approx(4.0)
        assert len(uren) == DAGEN * 24
        assert uren["hpHeat"].iloc[5] == pytest.approx(w[5])
        assert uren.attrs["energy_counters"]["warmte"] == {"status": ec.FINE, "dagen": DAGEN}

    def test_grove_teller_geen_uren_wel_dagen(self):
        uren, dagen = _ophalen(_stap(_vermogen(), 1000))
        assert uren.empty and len(dagen) == DAGEN
        assert (dagen["totalHeatPerHour"] > 2500).all()
        assert uren.attrs["energy_counters"]["warmte"]["status"] == ec.COARSE

    def test_vermogenssensor_gaat_voor(self):
        uren, dagen = _ophalen(_vermogen(), vermogen=np.full(DAGEN * 24, 5000.0))
        assert (uren["hpHeat"] == 5000.0).all()
        assert dagen["totalHeatPerHour"].to_numpy() == pytest.approx(5000.0)


class TestVermogensveld:
    @pytest.mark.parametrize("veld", [CONF_POWER_ENTITY, CONF_POWER_INPUT_ENTITY, CONF_BOILER_HEAT_ENTITY])
    @pytest.mark.parametrize("eenheid,fout", [("kWh", "energy_in_power_field"), ("Wh", "energy_in_power_field"),
                                              ("W", None), ("kW", None), (None, None)])
    def test_teller_in_vermogensveld(self, veld, eenheid, fout):
        hass = MagicMock()
        hass.states.get.return_value = SimpleNamespace(state="1", attributes={"unit_of_measurement": eenheid})
        assert config_flow._power_errors(hass, {veld: "sensor.x"}) == fout

    def test_leeg_of_onbekend(self):
        hass = MagicMock()
        hass.states.get.return_value = None
        assert config_flow._power_errors(hass, {}) is None
        assert config_flow._power_errors(hass, {CONF_POWER_ENTITY: "sensor.weg"}) is None
