"""Het minimumvermogen wordt buiten de event loop geleerd, niet bij een state-write."""

from __future__ import annotations

import asyncio
import math
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from custom_components.quatt_stooklijn.analysis.min_power import (
    MinPowerCurve,
    learn_min_power,
)
from custom_components.quatt_stooklijn.highres_log import COLUMNS, HighResLog
from custom_components.quatt_stooklijn.sensor import QuattMpcSensor


def _log(n: int = 200) -> HighResLog:
    log = HighResLog()
    for i in range(n):
        # Af en toe een onbekende buitentemperatuur of warmte.
        t_out = math.nan if i % 37 == 0 else 5.0 + (i % 60) / 10
        q = math.nan if i % 41 == 0 else 2000.0 + i
        log._samples.append(
            [1_790_000_000 + 300 * i, 20.0, t_out, q] + [math.nan] * (len(COLUMNS) - 4)
        )
    return log


def _sensor(log: HighResLog, loaded: bool = True):
    sensor = QuattMpcSensor.__new__(QuattMpcSensor)
    sensor._highres_store = SimpleNamespace(log=log)
    sensor._highres_loaded = loaded
    sensor._min_power = MinPowerCurve()
    calls = []

    async def executor(func, *args):
        calls.append(func)
        return func(*args)

    sensor.hass = SimpleNamespace(async_add_executor_job=executor)
    return sensor, calls


def test_zelfde_uitkomst_als_het_hele_logboek():
    log = _log()
    curve = learn_min_power(log.leading_columns(4))
    assert curve.bins
    assert curve == learn_min_power(log.rows())


def test_leading_columns_is_een_kopie():
    log = _log(5)
    rows = log.leading_columns(4)
    rows[1][3] = -1.0
    assert all(len(r) == 4 for r in rows)
    assert log._samples[1][3] == 2001.0


def test_leren_loopt_via_de_executor():
    sensor, calls = _sensor(_log())
    asyncio.run(sensor._async_learn_min_power())
    assert calls == [learn_min_power]
    assert sensor.min_power_curve.bins


def test_lezen_leert_niet():
    sensor, _ = _sensor(_log())
    with patch(
        "custom_components.quatt_stooklijn.sensor.learn_min_power",
        side_effect=AssertionError("geleerd tijdens het lezen"),
    ):
        assert sensor.min_power_curve.bins == {}


def test_niet_geladen_logboek_leert_niet():
    sensor, calls = _sensor(_log(), loaded=False)
    asyncio.run(sensor._async_learn_min_power())
    assert calls == []


def test_fout_laat_de_vorige_curve_staan():
    sensor, _ = _sensor(_log())
    vorige = sensor._min_power = MinPowerCurve(bins={6.0: 1900.0}, samples=9)
    sensor.hass.async_add_executor_job = AsyncMock(side_effect=ValueError("stuk"))
    asyncio.run(sensor._async_learn_min_power())
    assert sensor.min_power_curve is vorige


def test_uurwerk_leert_opnieuw():
    sensor, _ = _sensor(_log())
    sensor._thermal_loaded = False
    sensor.async_learn_emitter = AsyncMock()
    sensor._async_learn_min_power = AsyncMock(side_effect=RuntimeError("bereikt"))
    try:
        asyncio.run(sensor._async_hourly_update())
    except RuntimeError as err:
        assert str(err) == "bereikt"
    sensor._async_learn_min_power.assert_awaited_once()
