"""Actielog, logboekregels en de diagnostics-export (Tweakers 30-11-2026).

Een gebruiker vroeg om (1) een export om te delen als er iets niet klopt en
(2) een logboek van wat de integratie naar de Quatt stuurt. Een dag later
liet een ander geval zien waarom: het plafond stond 's nachts vijf uur op
het eigen maximum (ketelhulp), en dat was van buitenaf niet te zien.
"""

from __future__ import annotations

import asyncio
from collections import deque
import sys
import time
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.quatt_stooklijn.actions import (
    ACTIONS_DATA,
    EVENT_ACTION,
    KIND_BOILER_ASSIST,
    KIND_MAX_WATER,
    KIND_SOUND,
    MAX_ACTIONS,
    log_action,
    recent_actions,
)
from custom_components.quatt_stooklijn.const import (
    CH_MAX_WATER_BOILER_ASSIST_AFTER_S,
    DOMAIN,
)
from tests.test_ch_max_water import CIC_NUMBER, FakeStore, _cic_op, _controller


def _hass():
    hass = MagicMock()
    hass.data = {}
    return hass


def _acties(hass, soort=None):
    return [a for a in recent_actions(hass, None) if soort is None or a["soort"] == soort]


class TestLogAction:
    def test_event_en_buffer(self):
        hass = _hass()
        log_action(hass, "e1", KIND_MAX_WATER, "plafond 36 → 48", entity_id="sensor.x",
                   knop=CIC_NUMBER, van=36.0, naar=48.0, leeg=None)
        (rec,) = recent_actions(hass, "e1")
        assert rec["bericht"] == "plafond 36 → 48"
        assert rec["knop"] == CIC_NUMBER and rec["van"] == 36.0
        assert "leeg" not in rec                     # None-velden weg
        event, data = hass.bus.async_fire.call_args[0]
        assert event == EVENT_ACTION
        assert data["entity_id"] == "sensor.x" and data["entry_id"] == "e1"

    def test_buffer_begrensd(self):
        hass = _hass()
        for i in range(MAX_ACTIONS + 5):
            log_action(hass, "e1", KIND_SOUND, f"actie {i}")
        acties = recent_actions(hass, "e1")
        assert len(acties) == MAX_ACTIONS
        assert acties[-1]["bericht"] == f"actie {MAX_ACTIONS + 4}"

    def test_niet_onder_domain(self):
        """Onder hass.data[DOMAIN] zou de unload de services nooit afmelden."""
        hass = _hass()
        log_action(hass, "e1", KIND_SOUND, "x")
        assert DOMAIN not in hass.data
        assert isinstance(hass.data[ACTIONS_DATA]["e1"], deque)

    def test_kapotte_bus_houdt_niets_tegen(self):
        hass = _hass()
        hass.bus.async_fire.side_effect = RuntimeError("weg")
        log_action(hass, "e1", KIND_SOUND, "x")
        assert len(recent_actions(hass, "e1")) == 1


class TestLogboek:
    def test_regel(self):
        from custom_components.quatt_stooklijn.logbook import (
            LOGBOOK_NAME,
            async_describe_events,
            describe_action,
        )

        event = SimpleNamespace(data={"bericht": "Ketelhulp aan", "entity_id": "sensor.x"})
        assert describe_action(event) == {
            "name": LOGBOOK_NAME, "message": "Ketelhulp aan", "entity_id": "sensor.x",
        }
        assert "entity_id" not in describe_action(SimpleNamespace(data={"bericht": "y"}))
        registered = []
        async_describe_events(None, lambda *a: registered.append(a))
        assert registered == [(DOMAIN, EVENT_ACTION, describe_action)]

    def test_sleutels_gelijk_aan_ha(self):
        """De sleutels staan als tekst in logbook.py; ze moeten die van HA zijn."""
        import re
        from pathlib import Path

        import custom_components.quatt_stooklijn.logbook as lb

        venv = Path(sys.prefix) / "lib"
        found = list(venv.glob("python*/site-packages/homeassistant/components/logbook/const.py"))
        if not found:
            pytest.skip("geen echte HA in de venv")
        text = found[0].read_text()
        for name, ours in (("NAME", lb._NAME), ("MESSAGE", lb._MESSAGE), ("ENTITY_ID", lb._ENTITY_ID)):
            m = re.search(rf'^LOGBOOK_ENTRY_{name} = "([^"]+)"', text, re.M)
            assert m and m.group(1) == ours


class TestMaxWaterLogt:
    @pytest.mark.asyncio
    async def test_schrijfactie(self):
        knop = _cic_op(55)
        knop.hass.data = {}
        await _controller(knop.hass)._async_tick(None)
        (rec,) = _acties(knop.hass, KIND_MAX_WATER)
        assert rec["knop"] == CIC_NUMBER and rec["van"] == 55.0 and rec["naar"] == 40
        assert rec["advies"] == 38.0
        assert "55.0 → 40.0 °C" in rec["bericht"] and "advies 38.0 + marge 2.0" in rec["bericht"]

    @pytest.mark.asyncio
    async def test_herstel(self):
        knop = _cic_op(55)
        knop.hass.data = {}
        ctrl = _controller(knop.hass)
        await ctrl._async_tick(None)
        await ctrl.async_shutdown("test")
        rec = _acties(knop.hass, KIND_MAX_WATER)[-1]
        assert rec["van"] == 40.0 and rec["naar"] == 55.0
        assert "Eigen waarde terug" in rec["bericht"] and "(test)" in rec["bericht"]

    @pytest.mark.asyncio
    async def test_zelf_verzet(self):
        knop = _cic_op(55)
        knop.hass.data = {}
        ctrl = _controller(knop.hass)
        await ctrl._async_tick(None)
        knop.zet(CIC_NUMBER, 60)
        await ctrl.async_shutdown("test")
        assert "zelf verzet" in _acties(knop.hass, KIND_MAX_WATER)[-1]["bericht"]

    @pytest.mark.asyncio
    async def test_ketelhulp_aan(self):
        knop = _cic_op(55)
        knop.hass.data = {}
        ctrl = _controller(knop.hass, boiler_assist_k=0.5)
        ctrl._deficit = lambda: 0.8
        ctrl._deficit_since = time.time() - CH_MAX_WATER_BOILER_ASSIST_AFTER_S
        await ctrl._async_tick(None)
        (rec,) = _acties(knop.hass, KIND_BOILER_ASSIST)
        assert rec["bericht"].startswith("Ketelhulp aan") and rec["tekort_k"] == 0.8

    def test_hangt_aan_de_eigen_sensor(self):
        from homeassistant.helpers import entity_registry as er

        from tests.test_ch_max_water import _registry_entries

        knop = _cic_op(55)
        knop.hass.data = {}
        own = er.RegistryEntry("sensor.quatt_warmteanalyse_max_aanvoer", "e1_ch_max_water_setting", DOMAIN)
        knop.hass._test_entity_registry = er.FakeRegistry([*_registry_entries(), own])
        ctrl = _controller(knop.hass, entry_id="e1")
        ctrl._log(KIND_MAX_WATER, "x", knop=CIC_NUMBER)
        data = knop.hass.bus.async_fire.call_args[0][1]
        assert data["entity_id"] == own.entity_id and data["knop"] == CIC_NUMBER


class TestSoundLogt:
    def _switch(self):
        from custom_components.quatt_stooklijn.switch import QuattSoundLevelSwitch

        entry = MagicMock(entry_id="e1", data={}, options={})
        hass = _hass()
        sw = QuattSoundLevelSwitch(hass, MagicMock(), entry)
        sw.hass = hass
        sw.hass.services.async_call = AsyncMock()
        sw.async_write_ha_state = MagicMock()
        sw._store = MagicMock(async_load=AsyncMock(return_value=None), async_save=AsyncMock())
        return sw

    def test_alleen_echte_schrijfactie(self):
        sw = self._switch()
        states = {"select.dag": SimpleNamespace(state="normal")}
        sw.hass.states.get = lambda e: states.get(e)
        asyncio.run(sw._async_set_select("select.dag", "normal", "niets te doen"))
        assert _acties(sw.hass) == []
        asyncio.run(sw._async_set_select("select.dag", "silent", "aanvoer te hoog"))
        (rec,) = recent_actions(sw.hass, "e1")
        assert rec["soort"] == KIND_SOUND
        assert rec["van"] == "normal" and rec["naar"] == "silent"
        assert rec["bericht"] == "Geluidsniveau select.dag: normal → silent (aanvoer te hoog)"
        assert rec["entity_id"] == sw.entity_id


class TestDiagnostics:
    @pytest.fixture
    def ha_modules(self):
        """De drie HA-modules die de export gebruikt, minimaal nagebootst."""
        diag = ModuleType("homeassistant.components.diagnostics")

        def _redact(data, keys):
            if isinstance(data, dict):
                return {k: ("**REDACTED**" if k in keys else _redact(v, keys)) for k, v in data.items()}
            if isinstance(data, list):
                return [_redact(v, keys) for v in data]
            return data

        diag.async_redact_data = _redact
        loader = ModuleType("homeassistant.loader")
        loader.async_get_integration = AsyncMock(return_value=SimpleNamespace(version="0.10.7-test"))
        with patch.dict(sys.modules, {
            "homeassistant.components.diagnostics": diag,
            "homeassistant.loader": loader,
        }), patch.object(sys.modules["homeassistant.const"], "__version__", "2026.11.0", create=True):
            yield

    def _hass_met(self, ctrl=None, mpc=None):
        from homeassistant.helpers import entity_registry as er

        hass = ctrl._hass if ctrl is not None else _hass()
        hass.data = {DOMAIN: {}}
        if ctrl is not None:
            hass.data[DOMAIN]["e1_ch_max_water"] = ctrl
        if mpc is not None:
            hass.data[DOMAIN]["e1_mpc_sensor"] = mpc
        er.async_entries_for_config_entry = lambda registry, entry_id: []
        return hass

    def _export(self, hass, options=None):
        from custom_components.quatt_stooklijn.diagnostics import (
            async_get_config_entry_diagnostics,
        )

        entry = MagicMock(entry_id="e1", data={"latitude": 52.1}, options=options or {})
        return asyncio.run(async_get_config_entry_diagnostics(hass, entry))

    def test_basis(self, ha_modules):
        hass = self._hass_met()
        log_action(hass, "e1", KIND_SOUND, "x")
        out = self._export(hass, {"ch_max_water_margin": 2.0})
        assert out["integratie"] == {"versie": "0.10.7-test", "home_assistant": "2026.11.0"}
        assert out["config"]["options"] == {"ch_max_water_margin": 2.0}
        assert out["config"]["data"]["latitude"] == "**REDACTED**"
        assert [a["bericht"] for a in out["acties"]] == ["x"]
        assert out["knoppen"]["max_aanvoertemperatuur"] is None
        assert out["meetlogboek"] is None

    def test_max_water_en_ketelhulp(self, ha_modules):
        knop = _cic_op(55)
        ctrl = _controller(knop.hass, store=FakeStore(), boiler_assist_k=0.5)
        hass = self._hass_met(ctrl)
        asyncio.run(ctrl._async_tick(None))
        mw = self._export(hass)["knoppen"]["max_aanvoertemperatuur"]
        assert mw["knop"]["entity_id"] == CIC_NUMBER
        assert mw["knop"]["min"] == 40 and mw["knop"]["max"] == 70
        assert mw["laatst_geschreven"] == 40
        assert mw["eigen_waarden"] == {CIC_NUMBER: {"original": 55.0, "written": 40}}
        assert mw["ketelhulp"]["drempel_k"] == 0.5 and mw["ketelhulp"]["actief"] is False

    def test_meetlogboek_alleen_recent(self, ha_modules):
        from custom_components.quatt_stooklijn.diagnostics import LOG_HOURS
        from custom_components.quatt_stooklijn.highres_log import COLUMNS

        seen = {}

        def _rows(since=None):
            seen["since"] = since
            return [[since + 1.0] + [None] * (len(COLUMNS) - 1)]

        mpc = SimpleNamespace(highres_rows=_rows, thermal_params={"converged": False}, balance_bias=None)
        out = self._export(self._hass_met(mpc=mpc))
        assert out["meetlogboek"]["kolommen"] == list(COLUMNS)
        assert len(out["meetlogboek"]["rijen"]) == 1
        assert abs(seen["since"] - (time.time() - LOG_HOURS * 3600)) < 60
        assert out["modellen"] == {"1r1c": {"converged": False}, "balance_bias": None}

    def test_balance_bias_als_waarden(self, ha_modules):
        """``BalanceBias.state`` is een methode (sensor.py geeft hem aan
        async_delay_save); de export moet de waarden geven, niet de methode."""
        from custom_components.quatt_stooklijn.analysis.thermal_model import BalanceBias

        bias = BalanceBias(48, 3, 3, 1, 3600, 10, bias_k=0.42, setpoint=20.0, setpoint_since=1.0)
        mpc = SimpleNamespace(highres_rows=lambda since=None: [], thermal_params={},
                              balance_bias=bias)
        out = self._export(self._hass_met(mpc=mpc))
        assert out["modellen"]["balance_bias"] == bias.state()
        assert isinstance(out["modellen"]["balance_bias"], dict)

    def test_fout_in_een_onderdeel_kost_de_rest_niet(self, ha_modules):
        mpc = SimpleNamespace(highres_rows=MagicMock(side_effect=RuntimeError("kapot")),
                              thermal_params={}, balance_bias=None)
        out = self._export(self._hass_met(mpc=mpc))
        assert out["meetlogboek"] == {"fout": "RuntimeError: kapot"}
        assert out["modellen"] == {"1r1c": {}, "balance_bias": None}
