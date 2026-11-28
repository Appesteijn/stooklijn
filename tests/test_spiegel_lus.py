"""Nooit de eigen kamerspiegel terug inlezen (KAMERSENSOREN_PLAN.md, stap 6).

Wie OpenQuatt laat regelen op de begrensde kamertemperatuur, zet "Room
Temperature Source" op "HA input" met de spiegel van deze integratie als bron.
"Room Temperature (Selected)" ís dan de spiegel. Las de integratie die nog als
thermostaat, dan werd de spiegel min(zichzelf, referentie + 0,3): hij kan alleen
dalen, en OpenQuatt stookt door op een kamer die steeds kouder lijkt.
"""

from __future__ import annotations

import pytest

from custom_components.quatt_stooklijn.discovery import (
    OPENQUATT_EXTERNAL_INPUTS,
    ROLE_INDOOR_TEMP,
    ROLE_ROOM_SETPOINT,
    async_openquatt_feedback_substitutes,
    async_resolve_candidates,
)
from tests.test_discovery import _hass, _oq

SELECTED = "sensor.openquatt_room_temperature_selected"
OT_ROOM = "sensor.openquatt_ot_room_temperature"
CIC_ROOM = "sensor.openquatt_cic_room_temperature"
SP_SELECTED = "sensor.openquatt_room_setpoint_selected"
OT_SP = "sensor.openquatt_ot_room_setpoint"
SRC = "select.openquatt_room_temperature_source"
SP_SRC = "select.openquatt_room_setpoint_source"

NODE = [
    _oq("sensor.openquatt_version", "OpenQuatt Version"),
    _oq("sensor.openquatt_total_heat_power", "Total Heat Power"),
    _oq(SELECTED, "Room Temperature (Selected)"),
    _oq(OT_ROOM, "OT - Room Temperature"),
    _oq(CIC_ROOM, "CIC - Room temperature"),
    _oq(SRC, "Room Temperature Source", domain="select"),
    _oq(SP_SELECTED, "Room Setpoint (Selected)"),
    _oq(OT_SP, "OT - Room Setpoint"),
    _oq(SP_SRC, "Room Setpoint Source", domain="select"),
]


def _states(source="OT thermostat", sp_source="OT thermostat", ot="19.7", cic="unknown"):
    return {SRC: source, SP_SRC: sp_source, SELECTED: "19.7", OT_ROOM: ot,
            CIC_ROOM: cic, SP_SELECTED: "20.0", OT_SP: "20.0"}


class TestVervangers:
    def test_eigen_bron_niets_vervangen(self):
        for bron in ("OT thermostat", "CIC"):
            assert async_openquatt_feedback_substitutes(_hass(NODE, _states(bron, bron))) == {}

    @pytest.mark.parametrize("bron", sorted(OPENQUATT_EXTERNAL_INPUTS))
    def test_externe_bron_wordt_de_ruwe_ot(self, bron):
        sub = async_openquatt_feedback_substitutes(_hass(NODE, _states(bron)))
        assert sub == {SELECTED: OT_ROOM}

    def test_ot_zonder_waarde_dan_cic(self):
        sub = async_openquatt_feedback_substitutes(
            _hass(NODE, _states("HA input", ot="unavailable", cic="19.5")))
        assert sub == {SELECTED: CIC_ROOM}

    def test_setpoint_apart(self):
        """Het setpoint via HA input (T_plan uit de zonplanner) raakt de kamer niet."""
        sub = async_openquatt_feedback_substitutes(
            _hass(NODE, _states("OT thermostat", "HA input")))
        assert sub == {SP_SELECTED: OT_SP}

    def test_zonder_openquatt_leeg(self):
        assert async_openquatt_feedback_substitutes(_hass([], {})) == {}


class TestKandidaten:
    def test_ingesteld_selected_wordt_vervangen(self):
        """Het testhuis had "(Selected)" zelf in de opties staan."""
        hass = _hass(NODE, _states("HA input"))
        cands = async_resolve_candidates(hass, SELECTED, ROLE_INDOOR_TEMP)
        assert SELECTED not in cands
        assert cands[0] == OT_ROOM

    def test_ontdekt_selected_wordt_vervangen(self):
        hass = _hass(NODE, _states("HA input"))
        cands = async_resolve_candidates(hass, None, ROLE_INDOOR_TEMP)
        assert SELECTED not in cands and OT_ROOM in cands

    def test_ot_thermostat_ongewijzigd(self):
        hass = _hass(NODE, _states("OT thermostat"))
        assert async_resolve_candidates(hass, SELECTED, ROLE_INDOOR_TEMP)[0] == SELECTED

    def test_setpoint_rol(self):
        hass = _hass(NODE, _states("OT thermostat", "HA input"))
        cands = async_resolve_candidates(hass, None, ROLE_ROOM_SETPOINT)
        assert SP_SELECTED not in cands and cands[0] == OT_SP


class TestSpiegelZonderLus:
    def test_spiegel_volgt_de_thermostaat_omhoog(self):
        """Nagebootst: met "(Selected)" als thermostaat en de spiegel als bron
        zakt de spiegel en komt hij nooit meer terug; met de ruwe OT volgt hij."""
        ref = [20.0, 19.5, 20.0, 20.5, 20.0]
        thermostaat = [20.2, 19.9, 20.3, 20.6, 20.2]

        def spiegel(t, r):
            return min(t, r + 0.3)

        lus, uit = 20.2, []
        for r in ref:
            lus = spiegel(lus, r)          # (Selected) = spiegel van de vorige stap
            uit.append(lus)
        assert uit[-1] == pytest.approx(19.8)      # na één dip blijft hij laag
        goed = [spiegel(t, r) for t, r in zip(thermostaat, ref)]
        assert goed[-1] == pytest.approx(20.2)
