"""Schakelaar om de bijsturing van de max. aanvoertemperatuur tijdelijk uit te
zetten (Tweakers 29-11-2026: hybride, zelf even 50 °C zodat de ketel mag
bijspringen)."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from homeassistant.helpers import entity_registry as er

from custom_components.quatt_stooklijn.ch_max_water import (
    SWITCH_UNIQUE_SUFFIX,
    max_water_active,
    max_water_paused,
)
from custom_components.quatt_stooklijn.const import DOMAIN
from tests.test_ch_max_water import (
    CIC_NUMBER,
    FakeStore,
    _cic_op,
    _controller,
    _registry_entries,
    _State,
)

ENTRY = "entry1"
SWITCH = "switch.quatt_warmteanalyse_max_aanvoertemperatuur_bijsturing"


def _met_schakelaar(stand):
    entries = [
        *_registry_entries(),
        er.RegistryEntry(entity_id=SWITCH, unique_id=f"{ENTRY}_{SWITCH_UNIQUE_SUFFIX}",
                         platform=DOMAIN),
    ]
    knop = _cic_op(55)
    knop.hass._test_entity_registry = er.FakeRegistry(entries)
    if stand is not None:
        knop.states_dict[SWITCH] = _State(stand)
    return knop


class TestPauze:
    @pytest.mark.asyncio
    async def test_aan_stuurt_bij(self):
        knop = _met_schakelaar("on")
        await _controller(knop.hass, entry_id=ENTRY)._async_tick(None)
        assert knop.waarde(CIC_NUMBER) == 40          # 38 + 2 marge

    @pytest.mark.asyncio
    async def test_uit_zet_terug_en_schrijft_niets(self):
        knop, store = _met_schakelaar("on"), FakeStore()
        ctrl = _controller(knop.hass, entry_id=ENTRY, store=store)
        await ctrl._async_tick(None)
        knop.states_dict[SWITCH] = _State("off")
        await ctrl.async_tick_now()
        assert knop.waarde(CIC_NUMBER) == 55          # eigen waarde terug
        assert store.data == {"entities": {}}
        knop.calls.clear()
        knop.states_dict["sensor.quatt_warmteanalyse_mpc_aanbevolen_aanvoertemperatuur"] = _State("30.0")
        await ctrl._async_tick(None)
        assert knop.calls == []

    @pytest.mark.asyncio
    async def test_zelf_ingesteld_blijft_staan(self):
        """Precies de vraag: zelf 50 zetten terwijl de sturing uit staat."""
        knop = _met_schakelaar("on")
        ctrl = _controller(knop.hass, entry_id=ENTRY)
        await ctrl._async_tick(None)
        knop.zet(CIC_NUMBER, 50)
        knop.states_dict[SWITCH] = _State("off")
        knop.calls.clear()
        await ctrl.async_tick_now()
        await ctrl._async_tick(None)
        assert knop.calls == []
        assert knop.waarde(CIC_NUMBER) == 50

    @pytest.mark.asyncio
    async def test_weer_aan_stuurt_weer_bij(self):
        knop = _met_schakelaar("off")
        ctrl = _controller(knop.hass, entry_id=ENTRY)
        await ctrl._async_tick(None)
        assert knop.calls == []
        knop.states_dict[SWITCH] = _State("on")
        await ctrl.async_tick_now()
        assert knop.waarde(CIC_NUMBER) == 40

    @pytest.mark.asyncio
    async def test_schakelaar_zonder_stand_telt_als_aan(self):
        """Bij het opstarten bestaat de state nog niet: dan geldt de optie."""
        knop = _met_schakelaar(None)
        await _controller(knop.hass, entry_id=ENTRY)._async_tick(None)
        assert knop.waarde(CIC_NUMBER) == 40


class TestHulpfuncties:
    def test_gepauzeerd_en_actief(self):
        knop = _met_schakelaar("off")
        knop.hass.data = {DOMAIN: {f"{ENTRY}_ch_max_water": object()}}
        assert max_water_paused(knop.hass, ENTRY)
        assert not max_water_active(knop.hass, ENTRY)
        knop.states_dict[SWITCH] = _State("on")
        assert not max_water_paused(knop.hass, ENTRY)
        assert max_water_active(knop.hass, ENTRY)

    def test_zonder_controller_niet_actief(self):
        knop = _met_schakelaar("on")
        knop.hass.data = {DOMAIN: {}}
        assert not max_water_active(knop.hass, ENTRY)

    def test_zonder_entry_niet_gepauzeerd(self):
        assert not max_water_paused(MagicMock(), None)


class TestSchakelaar:
    def _switch(self, hass_data):
        from custom_components.quatt_stooklijn.switch import QuattChMaxWaterSwitch

        hass = MagicMock()
        hass.data = hass_data
        entry = MagicMock()
        entry.entry_id = ENTRY
        sw = QuattChMaxWaterSwitch.__new__(QuattChMaxWaterSwitch)
        sw.hass = hass
        sw._entry = entry
        sw._is_on = True
        sw.async_write_ha_state = MagicMock()
        return sw, hass

    @pytest.mark.asyncio
    async def test_omzetten_vraagt_meteen_een_tik(self):
        ctrl = MagicMock()
        sw, hass = self._switch({DOMAIN: {f"{ENTRY}_ch_max_water": ctrl}})
        await sw.async_turn_off()
        assert sw.is_on is False
        sw.async_write_ha_state.assert_called_once()
        hass.async_create_task.assert_called_once()
        ctrl.async_tick_now.assert_called_once()

    @pytest.mark.asyncio
    async def test_zonder_controller_geen_fout(self):
        sw, hass = self._switch({DOMAIN: {}})
        await sw.async_turn_off()
        await sw.async_turn_on()
        assert sw.is_on is True
        hass.async_create_task.assert_not_called()

    def test_vaste_unique_id(self):
        assert SWITCH_UNIQUE_SUFFIX == "ch_max_water_control"
