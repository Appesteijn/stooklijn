"""Stap 1 naar een generieke warmteanalyse: een andere warmtepomp dan een Quatt.

Wat hier bewaakt wordt:

- vermogen in kW of MW komt overal als W binnen (live, live-historie,
  recorderstatistiek). Tot nu toe las de integratie een kW-sensor als W, een
  factor 1000 te laag, zonder foutmelding;
- de laagste afgifte van de warmtepomp is instelbaar (2000 W was die van een
  Quatt) en werkt door in de dagregressie van de stooklijn;
- zonder Quatt-integratie wordt de Quatt-cloud niet gevraagd;
- zonder Quatt en zonder OpenQuatt geen Power House-kalibratie.
"""

from __future__ import annotations

import asyncio
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pandas as pd
import pytest
from homeassistant.helpers import entity_registry as er

from custom_components.quatt_stooklijn.analysis import quatt as quatt_mod
from custom_components.quatt_stooklijn.analysis.stooklijn import (
    calculate_stooklijn,
    states_to_minute_series,
)
from custom_components.quatt_stooklijn.const import (
    CONF_MIN_MODULATION,
    MIN_MODULATION_WATTS,
    STATS_UNITS,
)
from custom_components.quatt_stooklijn.discovery import (
    OPENQUATT_SIGNATURE_NAME,
    async_has_quatt,
)
from custom_components.quatt_stooklijn.helpers import get_float_state, power_unit_factor


def _state(value, unit=None):
    attrs = {"unit_of_measurement": unit} if unit is not None else {}
    return SimpleNamespace(state=str(value), attributes=attrs)


def _hass_with(state):
    hass = MagicMock()
    hass.states.get = lambda _eid: state
    return hass


class TestVermogenInWatt:
    @pytest.mark.parametrize(
        "value,unit,expected",
        [
            (2.5, "kW", 2500.0),
            (2500, "W", 2500.0),
            (0.003, "MW", 3000.0),
            (21.5, "°C", 21.5),   # geen vermogen: ongemoeid
            (850, "L/h", 850.0),
            (3.4, None, 3.4),     # geen eenheid (COP): ongemoeid
        ],
    )
    def test_live_lezer(self, value, unit, expected):
        assert get_float_state(_hass_with(_state(value, unit)), "sensor.x") == pytest.approx(expected)

    def test_live_lezer_zonder_attributen(self):
        """Testdubbels en oude states zonder attributes mogen niet breken."""
        hass = _hass_with(SimpleNamespace(state="1.5"))
        assert get_float_state(hass, "sensor.x") == 1.5

    def test_onbruikbaar_blijft_none(self):
        assert get_float_state(_hass_with(_state("unavailable", "kW")), "sensor.x") is None
        assert get_float_state(_hass_with(_state("nan", "kW")), "sensor.x") is None

    def test_energie_is_geen_vermogen(self):
        """kWh is een teller: niet omrekenen alsof het kW is."""
        assert power_unit_factor("kWh") == 1.0

    def test_live_historie_in_watt(self):
        """De knikdetectie rekent in W; een kW-sensor kwam binnen als ~4 W."""
        states = [
            SimpleNamespace(
                state=str(kw),
                attributes={"unit_of_measurement": "kW"},
                last_changed=datetime(2026, 1, 1, 0, i),
            )
            for i, kw in enumerate((4.2, 4.0, 3.8))
        ]
        series = states_to_minute_series(states, "power")
        assert list(series.values) == pytest.approx([4200.0, 4000.0, 3800.0])

    def test_statistiek_vraagt_watt(self):
        assert STATS_UNITS["power"] == "W"
        assert STATS_UNITS["temperature"] == "°C"


class TestMinimaleModulatie:
    def test_standaard_is_quatt(self):
        assert MIN_MODULATION_WATTS == 2000
        assert CONF_MIN_MODULATION == "min_modulation_w"

    def test_werkt_door_in_dagregressie(self, live_history_df):
        """Warme dagen waarop de pomp op zijn minimum pendelt, tellen niet mee.

        De dagen tussen 12 en 15 °C leveren 2000 W (het minimum van deze pomp)
        terwijl het huis minder vraagt. Met een minimum van 2000 W vallen ze
        buiten de regressie; met 500 W tellen ze mee en trekken de lijn vlak.
        """
        temps = np.linspace(-2, 15, 35)
        heat = np.maximum(-300.0 * (temps - 16.0), 2000.0)
        df_daily = pd.DataFrame(
            {"avg_temperatureOutside": temps, "totalHeatPerHour": heat},
            index=pd.date_range("2025-11-01", periods=len(temps), freq="D"),
        )
        quatt = calculate_stooklijn(live_history_df, None, df_daily.copy())
        laag = calculate_stooklijn(
            live_history_df, None, df_daily.copy(), min_modulation_w=500
        )
        assert quatt.slope_api_daily is not None and laag.slope_api_daily is not None
        # Meer platte dagen mee = vlakkere (minder negatieve) helling.
        assert laag.slope_api_daily > quatt.slope_api_daily


def _fetch_calls(hass, use_cloud=True):
    cache = MagicMock()
    cache.get_stats.return_value = {"total_days": 100}
    cache.async_save = AsyncMock()
    calls: list[bool] = []

    async def _fake_api_days(hass_, start, end, cache_, *, cache_only=False):
        calls.append(cache_only)
        return ([], [], 0, 0)

    with (
        patch.object(quatt_mod, "_get_cache", AsyncMock(return_value=cache)),
        patch.object(
            quatt_mod, "_async_fetch_recorder_daily",
            AsyncMock(return_value=pd.DataFrame()),
        ),
        patch.object(quatt_mod, "async_discover_quatt_entities", MagicMock(return_value={})),
        patch.object(quatt_mod, "async_resolve_entity", MagicMock(return_value="sensor.x")),
        patch.object(quatt_mod, "_async_fetch_api_days", _fake_api_days),
    ):
        asyncio.run(
            quatt_mod.async_fetch_quatt_insights(
                hass, "2025-07-01", "2026-08-27", use_cloud=use_cloud
            )
        )
    return calls


class TestCloudZonderQuatt:
    def test_geen_quatt_integratie_geen_api(self):
        hass = MagicMock()
        hass.config_entries.async_entries.return_value = []
        calls = _fetch_calls(hass)
        assert calls and all(c is True for c in calls)

    def test_met_quatt_integratie_wel_api(self):
        hass = MagicMock()
        hass.config_entries.async_entries.return_value = [MagicMock()]
        assert _fetch_calls(hass)[-1] is False


def _hass_registry(entries=(), quatt_entries=()):
    hass = MagicMock()
    hass._test_entity_registry = er.FakeRegistry(entries)
    hass.config_entries.async_entries = lambda domain: (
        list(quatt_entries) if domain == "quatt" else []
    )
    return hass


class TestHeeftQuatt:
    def test_quatt_integratie(self):
        assert async_has_quatt(_hass_registry(quatt_entries=[MagicMock()]))

    def test_openquatt(self):
        oq = er.RegistryEntry(
            entity_id="sensor.openquatt_version",
            unique_id=f"58:E6:C5:6E:9D:78/0/sensor/{OPENQUATT_SIGNATURE_NAME}",
            platform="esphome",
            disabled=False,
        )
        assert async_has_quatt(_hass_registry(entries=[oq]))

    def test_ander_merk(self):
        other = er.RegistryEntry(
            entity_id="sensor.daikin_heat_power",
            unique_id="daikin-1-heat",
            platform="daikin_onecta",
            disabled=False,
        )
        assert not async_has_quatt(_hass_registry(entries=[other]))
