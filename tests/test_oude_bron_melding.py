"""Melding onder Reparaties voor max. aanvoertemperatuur op de oude standaard.

Analyse 08-12-2026, §2: ``_async_pin_ch_max_water_source`` zette installaties
van vóór beta.9 stil en voorgoed op *Buitentemperatuur*. Die missen de
kamerterm, de inhaalterm en BalanceBias. De melding vraagt het één keer.
"""

from __future__ import annotations

import asyncio
import sys
from types import ModuleType
from unittest.mock import MagicMock

import pytest

from custom_components.quatt_stooklijn import _async_check_legacy_source
from custom_components.quatt_stooklijn.const import (
    CONF_CH_MAX_WATER_LEGACY_ACK,
    ISSUE_CH_MAX_WATER_LEGACY,
)
from custom_components.quatt_stooklijn.repairs import (
    DashboardUpdateRepairFlow,
    LegacySourceRepairFlow,
    async_create_fix_flow,
)

ISSUE = f"{ISSUE_CH_MAX_WATER_LEGACY}_e1"


@pytest.fixture
def issues(monkeypatch):
    ir = ModuleType("homeassistant.helpers.issue_registry")
    ir.async_create_issue = MagicMock()
    ir.async_delete_issue = MagicMock()
    ir.IssueSeverity = MagicMock(WARNING="warning")
    monkeypatch.setitem(sys.modules, "homeassistant.helpers.issue_registry", ir)
    monkeypatch.setattr(sys.modules["homeassistant.helpers"], "issue_registry", ir, raising=False)
    return ir


def _entry(data=None, options=None):
    entry = MagicMock()
    entry.entry_id = "e1"
    entry.data = data or {}
    entry.options = options or {}
    return entry


class TestMelding:
    def test_oude_bron_geeft_melding(self, issues):
        _async_check_legacy_source(MagicMock(), _entry(options={
            "ch_max_water_enabled": True, "ch_max_water_source": "stooklijn"}))
        issues.async_create_issue.assert_called_once()
        args, kw = issues.async_create_issue.call_args
        assert args[2] == ISSUE and kw["is_fixable"] is True
        assert kw["translation_key"] == ISSUE_CH_MAX_WATER_LEGACY
        assert kw["data"] == {"entry_id": "e1"}

    @pytest.mark.parametrize("data,options", [
        ({}, {"ch_max_water_enabled": True, "ch_max_water_source": "mpc"}),
        ({}, {"ch_max_water_enabled": True}),                       # standaard = mpc
        ({}, {"ch_max_water_enabled": False, "ch_max_water_source": "stooklijn"}),
        ({}, {"ch_max_water_enabled": True, "ch_max_water_source": "stooklijn",
              CONF_CH_MAX_WATER_LEGACY_ACK: True}),
        ({"ch_max_water_enabled": True, "ch_max_water_source": "stooklijn"},
         {"ch_max_water_source": "1r1c"}),                          # opties gaan voor
    ])
    def test_anders_geen_melding_en_een_oude_weg(self, issues, data, options):
        _async_check_legacy_source(MagicMock(), _entry(data, options))
        issues.async_create_issue.assert_not_called()
        issues.async_delete_issue.assert_called_once()
        assert issues.async_delete_issue.call_args.args[2] == ISSUE


class TestKeuze:
    def _flow(self, options):
        entry = _entry(options=options)
        flow = LegacySourceRepairFlow("e1")
        flow.hass = MagicMock()
        flow.hass.config_entries.async_get_entry = lambda eid: entry if eid == "e1" else None
        return flow, entry

    def test_menu_met_twee_echte_keuzes(self):
        flow, _ = self._flow({})
        assert asyncio.run(flow.async_step_init())["menu_options"] == ["switch", "keep"]

    def test_overstappen_zet_de_standaard(self):
        flow, entry = self._flow({"ch_max_water_enabled": True, "ch_max_water_source": "stooklijn"})
        assert asyncio.run(flow.async_step_switch())["type"] == "create_entry"
        kw = flow.hass.config_entries.async_update_entry.call_args.kwargs
        assert kw["options"] == {"ch_max_water_enabled": True, "ch_max_water_source": "mpc"}

    def test_houden_bewaart_de_vlag_en_de_bron(self):
        flow, entry = self._flow({"ch_max_water_enabled": True, "ch_max_water_source": "stooklijn"})
        assert asyncio.run(flow.async_step_keep())["type"] == "create_entry"
        kw = flow.hass.config_entries.async_update_entry.call_args.kwargs
        assert kw["options"]["ch_max_water_source"] == "stooklijn"
        assert kw["options"][CONF_CH_MAX_WATER_LEGACY_ACK] is True

    def test_verdwenen_entry_geen_fout(self):
        flow = LegacySourceRepairFlow("weg")
        flow.hass = MagicMock()
        flow.hass.config_entries.async_get_entry = lambda eid: None
        assert asyncio.run(flow.async_step_switch())["type"] == "create_entry"
        flow.hass.config_entries.async_update_entry.assert_not_called()

    def test_juiste_flow_per_melding(self):
        flow = asyncio.run(async_create_fix_flow(MagicMock(), ISSUE, {"entry_id": "e1"}))
        assert isinstance(flow, LegacySourceRepairFlow) and flow._entry_id == "e1"
        assert isinstance(
            asyncio.run(async_create_fix_flow(MagicMock(), "dashboard_update_available", None)),
            DashboardUpdateRepairFlow)


def test_opties_opslaan_houdt_de_vlag():
    """De vlag staat niet in het formulier; zonder doorgeven kwam de melding
    na elke keer opslaan terug."""
    from tests.test_config_flow import _MODERN, _hass, _run
    from custom_components.quatt_stooklijn.config_flow import QuattStooklijnOptionsFlow

    entry = MagicMock()
    entry.data = {}
    entry.options = {CONF_CH_MAX_WATER_LEGACY_ACK: True}
    flow = QuattStooklijnOptionsFlow(entry)
    flow.hass = _hass(_MODERN)
    result = _run(flow.async_step_init({}))
    assert result["data"][CONF_CH_MAX_WATER_LEGACY_ACK] is True

    entry.options = {}
    result = _run(flow.async_step_init({}))
    assert CONF_CH_MAX_WATER_LEGACY_ACK not in result["data"]


def test_vertalingen_compleet():
    import json
    import pathlib

    root = pathlib.Path(__file__).parent.parent / "custom_components/quatt_stooklijn"
    for path in [root / "strings.json", *sorted((root / "translations").glob("*.json"))]:
        issue = json.loads(path.read_text(encoding="utf-8"))["issues"][ISSUE_CH_MAX_WATER_LEGACY]
        step = issue["fix_flow"]["step"]["init"]
        assert issue["title"] and step["description"], path.name
        assert set(step["menu_options"]) == {"switch", "keep"}, path.name
