"""Tests voor de controle op de aanvoertemperatuursensor.

Aanleiding (18-11-2026): de PT1000 van een niet-gekalibreerde OpenQuatt las
0,65–0,81 K boven de uitgang van HP2. Elk aanvoeradvies leek daardoor 0,77 K te
laag, en de foutsensoren toonden dat als modelfout.
"""

from __future__ import annotations

import sys
from types import ModuleType
from unittest.mock import MagicMock

import pytest

from custom_components.quatt_stooklijn import supply_check as sc
from custom_components.quatt_stooklijn.supply_check import (
    MIN_SAMPLES,
    SAMPLE_SPACING_S,
    STABLE_S,
    OffsetTracker,
    Reading,
    SupplySensorCheck,
)

MIN = 60


def _r(offset=0.66, heat=3000.0, boiler=0.0, flow=800.0, running=(True, False)):
    return Reading(
        supply=30.0 + offset, reference=30.0, flow=flow,
        heat_w=heat, boiler_w=boiler, running=running,
    )


def _feed(tracker, minutes, start=0, **kw):
    """Elke minuut een meting, zoals de echte tik."""
    added = 0
    for m in range(minutes):
        added += tracker.observe(start + m * MIN, _r(**kw))
    return added


class TestStabiliteit:

    def test_eerste_kwartier_telt_niet(self):
        t = OffsetTracker()
        assert _feed(t, STABLE_S // MIN) == 0

    def test_daarna_om_de_vijf_minuten(self):
        t = OffsetTracker()
        added = _feed(t, STABLE_S // MIN + 60)
        # minuut 15, 20, …, 70
        assert added == 12

    def test_ontdooien_zet_de_klok_terug(self):
        t = OffsetTracker()
        _feed(t, 30)
        n = len(t.samples)
        t.observe(30 * MIN, _r(heat=-500.0))   # ontdooicyclus
        assert _feed(t, 14, start=31 * MIN) == 0
        assert len(t.samples) == n

    def test_tweede_unit_erbij_zet_de_klok_terug(self):
        t = OffsetTracker()
        _feed(t, 30)
        assert _feed(t, 14, start=30 * MIN, running=(True, True)) == 0
        assert _feed(t, 5, start=45 * MIN, running=(True, True)) > 0

    def test_gasketel_stookt_mee(self):
        t = OffsetTracker()
        assert _feed(t, 120, boiler=4000.0) == 0

    def test_geen_debiet(self):
        t = OffsetTracker()
        assert _feed(t, 120, flow=100.0) == 0

    def test_compressoren_onbekend(self):
        t = OffsetTracker()
        assert _feed(t, 120, running=None) == 0

    def test_ontbrekende_referentie(self):
        t = OffsetTracker()
        _feed(t, 20)
        assert not t.observe(30 * MIN, Reading(31.0, None, 800.0, 3000.0, 0.0, (True,)))


class TestOordeel:

    def _vol(self, offset=0.66):
        t = OffsetTracker()
        _feed(t, STABLE_S // MIN + MIN_SAMPLES * SAMPLE_SPACING_S // MIN, offset=offset)
        return t

    def test_te_weinig_monsters_geen_oordeel(self):
        t = OffsetTracker()
        _feed(t, STABLE_S // MIN + 60)
        assert t.offset() is None

    def test_mediaan(self):
        assert self._vol(0.66).offset() == pytest.approx(0.66)

    def test_uitschieter_verandert_niets(self):
        t = self._vol(0.66)
        last = t.samples[-1][0]
        t.observe(last + SAMPLE_SPACING_S, _r(offset=5.0))
        assert t.offset() == pytest.approx(0.66)

    def test_kalibratie_wist_de_oude_monsters(self):
        """Na een sprong tellen alleen de nieuwe monsters, anders duurt het een dag."""
        t = OffsetTracker()
        minuten = STABLE_S // MIN + MIN_SAMPLES * SAMPLE_SPACING_S // MIN
        _feed(t, minuten, offset=0.66)
        # Doorlopend stoken, alleen de sensor verspringt.
        _feed(t, sc.STEP_RECENT * SAMPLE_SPACING_S // MIN, start=minuten * MIN, offset=0.02)
        assert len(t.samples) == sc.STEP_RECENT
        assert all(abs(v - 0.02) < 1e-9 for _, v in t.samples)
        assert t.offset() is None   # opnieuw verzamelen tot MIN_SAMPLES

    def test_oude_monsters_vervallen(self):
        t = self._vol(0.66)
        later = t.samples[-1][0] + sc.MAX_AGE_S + 3600
        _feed(t, STABLE_S // MIN + 1, start=later)
        assert len(t.samples) == 1

    def test_bewaren_en_terugladen(self):
        t = self._vol(0.66)
        terug = OffsetTracker(t.as_list())
        assert terug.offset() == pytest.approx(0.66, abs=0.001)


@pytest.fixture
def issues(monkeypatch):
    ir = ModuleType("homeassistant.helpers.issue_registry")
    ir.async_create_issue = MagicMock()
    ir.async_delete_issue = MagicMock()
    ir.IssueSeverity = MagicMock(WARNING="warning")
    monkeypatch.setitem(sys.modules, "homeassistant.helpers.issue_registry", ir)
    monkeypatch.setattr(sys.modules["homeassistant.helpers"], "issue_registry", ir, raising=False)
    return ir


def _check(offset):
    check = SupplySensorCheck.__new__(SupplySensorCheck)
    check._hass = MagicMock()
    check._entry_id = "e1"
    check._pair = ("sensor.aanvoer", "sensor.hp2_uit")
    check._reported = None
    check.tracker = MagicMock()
    check.tracker.offset.return_value = offset
    check.tracker.samples = [None] * MIN_SAMPLES
    return check


class TestMelding:

    def test_afwijking_geeft_melding(self, issues):
        check = _check(0.66)
        check._async_evaluate()
        issues.async_create_issue.assert_called_once()
        kw = issues.async_create_issue.call_args.kwargs
        assert kw["translation_key"] == "supply_sensor_offset"
        assert kw["translation_placeholders"]["offset"] == "+0.66"
        assert kw["translation_placeholders"]["supply_entity"] == "sensor.aanvoer"
        assert kw["is_fixable"] is False

    def test_leidingverlies_geen_melding(self, issues):
        # CiC Duo hybride 11-12-2026: flowmeter −0,30 K onder hp2-uit, door de
        # leiding van de buitenunit, niet door de sensor.
        _check(-0.30)._async_evaluate()
        _check(-0.7)._async_evaluate()
        issues.async_create_issue.assert_not_called()

    def test_ver_onder_de_uitgang_wel(self, issues):
        _check(-0.85)._async_evaluate()
        issues.async_create_issue.assert_called_once()
        kw = issues.async_create_issue.call_args.kwargs
        assert kw["translation_key"] == "supply_sensor_offset_low"
        assert kw["translation_placeholders"]["offset"] == "-0.85"
        assert kw["translation_placeholders"]["clear"] == "0.6"

    def test_boven_de_uitgang_streng(self, issues):
        _check(0.30)._async_evaluate()
        kw = issues.async_create_issue.call_args.kwargs
        assert kw["translation_key"] == "supply_sensor_offset"
        assert kw["translation_placeholders"]["clear"] == "0.2"

    def test_oude_melding_op_leidingverlies_verdwijnt(self, issues):
        # Gemeld door een versie die beide kanten op 0,3 toetste.
        check = _check(-0.30)
        check._reported = -0.30
        check._async_evaluate()
        issues.async_delete_issue.assert_called_once()
        assert check._reported is None

    def test_hysterese_onder(self, issues):
        check = _check(-0.9)
        check._async_evaluate()
        check.tracker.offset.return_value = -0.65
        check._async_evaluate()
        issues.async_delete_issue.assert_not_called()
        check.tracker.offset.return_value = -0.5
        check._async_evaluate()
        issues.async_delete_issue.assert_called_once()

    def test_niet_elke_minuut_opnieuw(self, issues):
        check = _check(0.66)
        check._async_evaluate()
        check.tracker.offset.return_value = 0.68
        check._async_evaluate()
        assert issues.async_create_issue.call_count == 1

    def test_klein_verschil_geen_melding(self, issues):
        _check(0.08)._async_evaluate()
        issues.async_create_issue.assert_not_called()

    def test_hysterese(self, issues):
        check = _check(0.66)
        check._async_evaluate()
        check.tracker.offset.return_value = 0.25    # tussen de grenzen: blijft staan
        check._async_evaluate()
        issues.async_delete_issue.assert_not_called()
        check.tracker.offset.return_value = 0.05    # na kalibratie
        check._async_evaluate()
        issues.async_delete_issue.assert_called_once()

    def test_zonder_oordeel_niets(self, issues):
        _check(None)._async_evaluate()
        issues.async_create_issue.assert_not_called()
        issues.async_delete_issue.assert_not_called()


class TestStilgevallenReferentie:
    """28-12-2026: OpenQuatt v0.68 stuurt de CiC geen data meer. De Quatt-
    entities bleven "beschikbaar" op hun laatste waarde (hp2-uit 27,0 °C) en de
    controle mat een dag later +4,5 K tegen dat bevroren getal."""

    def test_bevroren_referentie_geeft_geen_monsters(self):
        t = OffsetTracker()
        start = STABLE_S // MIN
        added = 0
        for m in range(start + 60):
            r = _r()
            r = Reading(**{**r.__dict__, "reference_age_s": sc.STALE_REFERENCE_S + m * MIN})
            added += t.observe(m * MIN, r)
        assert added == 0

    def test_monsters_sinds_het_bevriezen_gaan_eruit(self):
        t = TestOordeel()._vol(0.66)
        n = len(t.samples)
        last = t.samples[-1][0]
        # De referentie staat sinds 3 uur vóór het laatste monster stil.
        frozen_since = last - 3 * 3600
        ts = last + SAMPLE_SPACING_S
        r = Reading(**{**_r().__dict__, "reference_age_s": ts - frozen_since})
        assert not t.observe(ts, r)
        assert all(s[0] < frozen_since for s in t.samples)
        assert len(t.samples) == n - 3 * 3600 // SAMPLE_SPACING_S - 1
        assert t.offset() is None   # onder MIN_SAMPLES: geen oordeel

    def test_rustige_referentie_buiten_stoken_telt_niet_als_bevroren(self):
        """Zonder stoken mag de uitgang gerust uren stilstaan."""
        t = TestOordeel()._vol(0.66)
        n = len(t.samples)
        r = Reading(**{**_r(heat=0.0).__dict__, "reference_age_s": 10 * 3600})
        t.observe(t.samples[-1][0] + SAMPLE_SPACING_S, r)
        assert len(t.samples) == n

    def test_bewegende_referentie_telt_gewoon(self):
        t = OffsetTracker()
        added = 0
        for m in range(STABLE_S // MIN + 60):
            r = Reading(**{**_r().__dict__, "reference_age_s": 30.0})
            added += t.observe(m * MIN, r)
        assert added == 12


class TestMeldingIntrekken:

    def test_geen_oordeel_meer_trekt_melding_in(self, issues):
        check = _check(4.5)
        check._async_evaluate()
        check.tracker.offset.return_value = None
        check._async_evaluate()
        issues.async_delete_issue.assert_called_once()
        assert check._reported is None


class TestReferentieKeuze:

    def _check(self, monkeypatch, usable, openquatt):
        check = SupplySensorCheck.__new__(SupplySensorCheck)
        check._hass = MagicMock()
        monkeypatch.setattr(sc, "async_discover_openquatt_entities", lambda hass: openquatt)
        monkeypatch.setattr(
            sc, "async_resolve_candidates",
            lambda hass, configured, role, openquatt=None: {
                sc.ROLE_HP2_WATER_OUT: [
                    "sensor.heatpump_hp2_temperature_water_out",
                    "sensor.openquatt_hp2_water_out_temperature",
                ],
                sc.ROLE_HP1_WATER_OUT: [
                    "sensor.heatpump_hp1_temperature_water_out",
                    "sensor.openquatt_hp1_water_out_temperature",
                ],
            }[role],
        )
        monkeypatch.setattr(sc, "is_usable", lambda hass, e: e in usable)
        return check

    OQ = {
        sc.ROLE_SUPPLY_TEMP: "sensor.openquatt_water_supply_temp_selected",
        sc.ROLE_HP2_WATER_OUT: "sensor.openquatt_hp2_water_out_temperature",
        sc.ROLE_HP1_WATER_OUT: "sensor.openquatt_hp1_water_out_temperature",
    }
    ALLES = {
        "sensor.heatpump_hp2_temperature_water_out",
        "sensor.openquatt_hp2_water_out_temperature",
    }

    def test_openquatt_aanvoer_kiest_openquatt_uitgang(self, monkeypatch):
        check = self._check(monkeypatch, self.ALLES, self.OQ)
        assert (
            check._reference_entity("sensor.openquatt_water_supply_temp_selected")
            == "sensor.openquatt_hp2_water_out_temperature"
        )

    def test_quatt_aanvoer_houdt_quatt_uitgang(self, monkeypatch):
        check = self._check(monkeypatch, self.ALLES, self.OQ)
        assert (
            check._reference_entity("sensor.heatpump_flowmeter_temperature")
            == "sensor.heatpump_hp2_temperature_water_out"
        )

    def test_zonder_openquatt_ongewijzigd(self, monkeypatch):
        check = self._check(monkeypatch, self.ALLES, {})
        assert (
            check._reference_entity("sensor.heatpump_flowmeter_temperature")
            == "sensor.heatpump_hp2_temperature_water_out"
        )
