"""Uurdata uit de recorder voor elk uur dat de Quatt-cloud niet leverde.

De vriescurve en de terugval van de knikdetectie rekenden alleen met uren uit de
cloud (of haar cache). Met de cloud uit stonden ze stil, en bij een andere
warmtepomp dan een Quatt bleven ze leeg.
"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pandas as pd
import pytest

from custom_components.quatt_stooklijn.analysis import quatt as quatt_mod
from custom_components.quatt_stooklijn.analysis.quatt import fill_hourly, hourly_from_statistics
from custom_components.quatt_stooklijn.analysis.stooklijn import calculate_stooklijn
from custom_components.quatt_stooklijn.const import STATS_UNITS

START = pd.Timestamp("2026-01-05 00:00", tz="UTC")


def _rijen(waarden, start=START):
    return [
        {"start": (start + pd.Timedelta(hours=i)).timestamp(), "mean": w}
        for i, w in enumerate(waarden)
    ]


def _cloud(warmte, temp, start=START):
    idx = pd.date_range(start, periods=len(warmte), freq="h")
    return pd.DataFrame({"hpHeat": warmte, "temperatureOutside": temp}, index=idx)


class TestUurtabel:
    def test_kolommen_en_index_als_de_cloud(self):
        df = hourly_from_statistics(
            {"p": _rijen([3000.0, 3100.0]), "t": _rijen([-5.0, -6.0])}, ["p"], ["t"])
        assert list(df.columns) == ["hpHeat", "temperatureOutside"]
        assert list(df.index) == [START, START + pd.Timedelta(hours=1)]

    def test_volgende_kandidaat_vult_alleen_gaten(self):
        stats = {"p1": _rijen([3000.0, None, None]), "p2": _rijen([1.0, 3200.0, 3300.0]),
                 "t": _rijen([-5.0, -5.0, -5.0])}
        df = hourly_from_statistics(stats, ["p1", "p2"], ["t"])
        assert list(df["hpHeat"]) == [3000.0, 3200.0, 3300.0]

    def test_uur_zonder_temperatuur_telt_niet(self):
        df = hourly_from_statistics(
            {"p": _rijen([3000.0, 3100.0]), "t": _rijen([-5.0])}, ["p"], ["t"])
        assert len(df) == 1

    def test_zonder_warmte_leeg(self):
        assert hourly_from_statistics({"t": _rijen([-5.0])}, ["p"], ["t"]).empty


class TestAanvullen:
    def test_cloud_blijft_leidend(self):
        cloud = _cloud([4000.0, 4100.0], [-5.0, -6.0])
        rec = _cloud([1.0, 1.0, 4200.0], [9.0, 9.0, -7.0])
        df, erbij = fill_hourly(cloud, rec)
        assert erbij == 1
        assert list(df["hpHeat"]) == [4000.0, 4100.0, 4200.0]
        assert list(df["temperatureOutside"]) == [-5.0, -6.0, -7.0]

    def test_volledige_cloud_verandert_niet(self):
        cloud = _cloud([4000.0, 4100.0], [-5.0, -6.0])
        df, erbij = fill_hourly(cloud, _cloud([1.0, 1.0], [9.0, 9.0]))
        assert erbij == 0
        pd.testing.assert_frame_equal(df, cloud, check_freq=False)

    def test_ontbrekende_cloudtemperatuur_wordt_gevuld(self):
        df, _ = fill_hourly(_cloud([4000.0], [np.nan]), _cloud([1.0], [-5.0]))
        assert df.iloc[0].to_dict() == {"hpHeat": 4000.0, "temperatureOutside": -5.0}

    def test_een_van_beide_leeg(self):
        vol, leeg = _cloud([4000.0], [-5.0]), pd.DataFrame()
        df, erbij = fill_hourly(leeg, vol)
        assert df is vol and erbij == 1
        assert fill_hourly(vol, leeg)[0] is vol


def _ophalen(stats=None, fout=None):
    """De hele ophaalroutine zonder Quatt: geen cloud, geen cache."""
    cache = MagicMock()
    cache.get.return_value = None
    cache.get_stats.return_value = {"total_days": 0}
    cache.async_save = AsyncMock()
    hass = MagicMock()
    hass.config_entries.async_entries.return_value = []
    recorder = MagicMock()

    async def _job(func):
        return func()

    recorder.async_add_executor_job = _job
    vraag = MagicMock(return_value=stats, side_effect=fout)
    with (
        patch.object(quatt_mod, "_get_cache", AsyncMock(return_value=cache)),
        patch.object(quatt_mod, "_async_fetch_recorder_daily", AsyncMock(return_value=pd.DataFrame())),
        patch.object(quatt_mod, "_async_fetch_openquatt_daily", AsyncMock(return_value=pd.DataFrame())),
        patch.object(quatt_mod, "async_discover_quatt_entities", MagicMock(return_value={})),
        patch.object(quatt_mod, "async_resolve_entity", MagicMock(return_value="sensor.x")),
        patch.object(quatt_mod, "async_config_quatt_hubs", MagicMock(return_value=set())),
        patch.object(quatt_mod, "async_resolve_candidates",
                     lambda hass, conf, role, **kw: [conf] if isinstance(conf, str) else list(conf)),
        patch.object(quatt_mod, "get_instance", MagicMock(return_value=recorder)),
        patch.object(quatt_mod, "statistics_during_period", vraag),
    ):
        uren, _ = asyncio.run(quatt_mod.async_fetch_quatt_insights(
            hass, "2025-07-01", "2026-08-27", power_entity="p", temp_entity="t",
            temp_entities=["t", "t2"]))
    return uren, vraag


class TestAnderMerk:
    def test_uren_uit_de_recorder_zonder_cloud(self):
        uren, vraag = _ophalen(
            {"p": _rijen([3000.0, 3100.0]), "t": _rijen([-5.0]), "t2": _rijen([9.0, -6.0])})
        assert list(uren["temperatureOutside"]) == [-5.0, -6.0]
        assert uren.attrs["recorder_hours"] == 2
        kw = vraag.call_args.kwargs
        assert kw["period"] == "hour" and kw["units"] == STATS_UNITS
        # De hele ingestelde periode, ook bij een lege cache (die kort de
        # cloudperiode in tot 30 dagen).
        assert kw["start_time"].year == 2025

    def test_fout_in_de_recorder_breekt_de_analyse_niet(self):
        uren, _ = _ophalen(fout=RuntimeError("database dicht"))
        assert uren.empty
        assert uren.attrs["recorder_hours"] == 0

    def test_vriescurve_uit_alleen_recorderuren(self):
        """Capaciteit 6000 W bij 0 °C, 200 W minder per graad kouder."""
        temps = np.linspace(-12.0, -1.0, 200)
        stats = {"p": _rijen(list(6000.0 + 200.0 * temps)), "t": _rijen(list(temps)), }
        uren, _ = _ophalen(stats)
        r = calculate_stooklijn(None, uren, None)
        assert r.slope_local == pytest.approx(200.0, abs=15.0)
        assert r.intercept_local == pytest.approx(6000.0, abs=100.0)
