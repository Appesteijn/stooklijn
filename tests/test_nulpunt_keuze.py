"""Het nulpunt van de warmtevraag kiest zichzelf op de score.

Aanleiding (analyse 02-01-2027, testhuis): met het vaste nulpunt van de
regelaar (17,0 °C) lag de warmtevraag in december gemiddeld 709 W onder de
levering; de comfortterm van OpenQuatt vulde dat aan door de kamer op
setpoint − 0,15 K te laten hangen. De schaduwsensor "warmtevraag met zon" mat
over dezelfde dagen −310 W (zonder zon) en −80 W (met zon).
"""

from __future__ import annotations

from datetime import date, timedelta
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from custom_components.quatt_stooklijn.analysis.solar_demand import (
    CHOICE_MARGIN_W,
    MAX_ZERO_SHIFT_K,
    MIN_CHOICE_DAYS,
    RECENT_DAYS,
    ZERO_RAMP_K_PER_HOUR,
    Day,
    Fit,
    SolarDemandLog,
    choose_zero_point,
    ramp_zero_point,
)
import tests.test_heat_demand as hd
from tests.test_heat_demand import HLC, _patch_t0

U = 283.0
BASE = 17.0
FIT_SUN = Fit(zero_point=19.9, watt_per_kwh=867.5, max_sun=2.0, days=40)
FIT_NO_SUN = Fit(zero_point=18.4, watt_per_kwh=0.0, max_sun=2.0, days=40)


def _score(vast, zonder, met, dagen=RECENT_DAYS):
    def blok(fout):
        return {"dagen": dagen, "fout_w": fout, "afwijking_w": -fout}
    return {"recent": {
        "vast": blok(vast), "zonder_zon": blok(zonder),
        "met_zon": blok(met), "zon_achteraf": blok(met),
    }}


class TestKeuze:
    def test_te_weinig_dagen_houdt_het_vaste_nulpunt(self):
        keuze = choose_zero_point(
            BASE, _score(700, 300, 80, dagen=MIN_CHOICE_DAYS - 1),
            FIT_SUN, FIT_NO_SUN, 0.5, U)
        assert keuze.variant == "vast"
        assert keuze.zero_point == BASE
        assert "te weinig" in keuze.reason

    def test_zonder_score_of_u_het_vaste_nulpunt(self):
        assert choose_zero_point(BASE, None, FIT_SUN, FIT_NO_SUN, 0.5, U).variant == "vast"
        assert choose_zero_point(BASE, _score(700, 300, 80), FIT_SUN, FIT_NO_SUN, 0.5, None).variant == "vast"

    def test_december_van_het_testhuis_kiest_met_zon(self):
        """De cijfers van 02-01-2027: vast 739, zonder zon 396, met zon 229 W."""
        keuze = choose_zero_point(BASE, _score(739, 396, 229), FIT_SUN, FIT_NO_SUN, 0.84, U)
        assert keuze.variant == "met_zon"
        assert keuze.zero_point == pytest.approx(
            FIT_SUN.effective_zero_point(U, 0.84), abs=0.01)
        assert "229" in keuze.reason

    def test_zonder_zon_als_met_zon_niet_duidelijk_beter_is(self):
        keuze = choose_zero_point(BASE, _score(700, 300, 290), FIT_SUN, FIT_NO_SUN, 0.5, U)
        assert keuze.variant == "zonder_zon"
        assert keuze.zero_point == FIT_NO_SUN.zero_point

    def test_geen_wissel_op_ruis(self):
        """Minder dan de marge beter: het vaste nulpunt blijft."""
        keuze = choose_zero_point(
            BASE, _score(300, 300 - CHOICE_MARGIN_W + 1, 300 - CHOICE_MARGIN_W + 1),
            FIT_SUN, FIT_NO_SUN, 0.5, U)
        assert keuze.variant == "vast"

    def test_marge_groeit_mee_met_de_fout(self):
        """Bij 800 W is 10 % = 80 W nodig, niet alleen 50."""
        keuze = choose_zero_point(BASE, _score(800, 730, 730), FIT_SUN, FIT_NO_SUN, 0.5, U)
        assert keuze.variant == "vast"

    def test_zonder_zonverwachting_terug_naar_zonder_zon(self):
        keuze = choose_zero_point(BASE, _score(739, 396, 229), FIT_SUN, FIT_NO_SUN, None, U)
        assert keuze.variant == "zonder_zon"
        assert "geen zonverwachting" in keuze.reason

    def test_zonder_zonverwachting_en_zonder_zon_niet_beter(self):
        keuze = choose_zero_point(BASE, _score(400, 390, 100), FIT_SUN, FIT_NO_SUN, None, U)
        assert keuze.variant == "vast"

    def test_zonder_geleerd_model_geen_variant(self):
        keuze = choose_zero_point(BASE, _score(739, 396, 229), None, None, 0.5, U)
        assert keuze.variant == "vast"

    def test_begrensd_rond_het_vaste_nulpunt(self):
        ver = Fit(zero_point=BASE + 6.0, watt_per_kwh=0.0, max_sun=1.0, days=30)
        keuze = choose_zero_point(BASE, _score(700, 100, 900), None, ver, 0.5, U)
        assert keuze.variant == "zonder_zon"
        assert keuze.zero_point == BASE + MAX_ZERO_SHIFT_K
        assert keuze.clamped


class TestHelling:
    def test_zonder_vorige_waarde_meteen_het_doel(self):
        assert ramp_zero_point(None, 19.0, 0) == 19.0

    def test_hoogstens_een_graad_per_uur(self):
        assert ramp_zero_point(17.0, 19.0, 1800) == pytest.approx(17.0 + ZERO_RAMP_K_PER_HOUR / 2)

    def test_schiet_niet_door(self):
        assert ramp_zero_point(17.0, 17.2, 3600) == 17.2

    def test_omlaag_ook(self):
        assert ramp_zero_point(19.0, 17.0, 3600) == pytest.approx(19.0 - ZERO_RAMP_K_PER_HOUR)


class TestScoreRecent:
    """De score levert het recente venster waarop gekozen wordt."""

    def _huis(self, dagen=40):
        log = SolarDemandLog()
        start = date(2026, 11, 1)
        for i in range(dagen):
            zon = 0.2 + 0.8 * ((i * 7) % 10) / 10
            temp = 4.0 + (i % 5)
            # Een donker-decemberhuis: nulpunt 19,5 zonder zon, 600 W per kWh/m².
            log.days[start + timedelta(days=i)] = Day(
                sun_ahead=zon, sun_latest=zon, heat_w=U * (19.5 - temp) - 600 * zon,
                temp=temp, zero_point=BASE)
        return log

    def test_recent_telt_hoogstens_het_venster(self):
        score = self._huis().score(U)
        assert score["recent"]["vast"]["dagen"] == min(RECENT_DAYS, score["dagen"])

    def test_op_dit_huis_wint_met_zon(self):
        log = self._huis()
        score = log.score(U)
        laatste = max(log.days)
        keuze = choose_zero_point(
            BASE, score, log.fit_before(laatste + timedelta(days=1), U),
            log.fit_before(laatste + timedelta(days=1), U, "zonder_zon"), 0.5, U)
        assert keuze.variant == "met_zon"
        # Het huis zelf: 19,5 − 600 × 0,5 / 283 ≈ 18,44 °C
        assert keuze.zero_point == pytest.approx(19.5 - 600 * 0.5 / U, abs=0.05)


def _learner(score, fit_sun=FIT_SUN, fit_no_sun=FIT_NO_SUN, zon=0.5):
    log = SolarDemandLog()
    if zon is not None:
        from homeassistant.util import dt as dt_util
        log.days[dt_util.now().date()] = Day(sun_ahead=zon, sun_latest=zon)
    return SimpleNamespace(_score=score, _fit=fit_sun, _fit_no_sun=fit_no_sun, _log=log)


class TestSensor:
    """De warmtevraag-sensor zelf, met een nagemaakte schaduwsensor."""

    def _sensor(self, learner=None, **kw):
        sensor = hd.TestWarmtevraagSensor()._sensor(**kw)
        sensor._learner = learner
        sensor._zero_published = None
        sensor._zero_published_at = None
        sensor._zero_variant = None
        sensor._entry = SimpleNamespace(entry_id="e1")
        return sensor

    def test_zonder_schaduwsensor_het_oude_gedrag(self):
        sensor = self._sensor(t_outdoor=0.0, t0=16.0)
        with _patch_t0("number.oq_t0"):
            assert sensor.native_value == round(HLC * 16.0)
            attrs = sensor.extra_state_attributes
        assert attrs["nulpunt_keuze"] == "vast"
        assert attrs["nulpunt_bron"] == "regelaar"

    def test_met_zon_gekozen(self):
        learner = _learner(_score(739, 396, 229))
        sensor = self._sensor(learner, t_outdoor=0.0, t0=17.0)
        verwacht = FIT_SUN.effective_zero_point(HLC, 0.5)
        with _patch_t0("number.oq_t0"):
            assert sensor.native_value == round(HLC * round(verwacht, 2))
            attrs = sensor.extra_state_attributes
        assert attrs["nulpunt_keuze"] == "met_zon"
        assert attrs["nulpunt_basis"] == 17.0
        assert attrs["nulpunt_basis_bron"] == "regelaar"
        assert "zon" in attrs["nulpunt_bron"]

    def test_het_vaste_nulpunt_blijft_de_basis_voor_de_schaduwmeting(self):
        """``_demand`` (de "vast"-vraag van de schaduwsensor) verandert niet mee."""
        learner = _learner(_score(739, 396, 229))
        sensor = self._sensor(learner, t_outdoor=0.0, t0=17.0)
        with _patch_t0("number.oq_t0"):
            assert sensor._demand() == round(HLC * 17.0)

    def test_boven_de_stookgrens_geen_vraag(self):
        """Gekozen nulpunt 18,4, regelaar 17: bij 17,5 °C buiten toch 0 W."""
        learner = _learner(_score(700, 300, 290))
        for t in (17.0, 17.5, 18.0):
            sensor = self._sensor(learner, t_outdoor=t, t0=17.0)
            with _patch_t0("number.oq_t0"):
                assert sensor.native_value == 0, t

    def test_zonder_regelaar_geen_stookgrens(self):
        learner = _learner(_score(700, 300, 290))
        t = hd.BALANCE + 0.5
        sensor = self._sensor(learner, t_outdoor=t)
        assert sensor.native_value == round(HLC * (FIT_NO_SUN.zero_point - t))

    def test_helling_tussen_twee_writes(self):
        learner = _learner(_score(700, 300, 290))
        sensor = self._sensor(learner, t_outdoor=0.0, t0=17.0)
        sensor._zero_published = 17.0
        sensor._zero_published_at = 1000.0
        with _patch_t0("number.oq_t0"), patch(
            "custom_components.quatt_stooklijn.sensor.monotonic", return_value=1000.0 + 1800
        ):
            assert sensor.native_value == round(HLC * 17.5)

    def test_een_wissel_gaat_naar_het_actielog_de_eerste_keus_niet(self):
        learner = _learner(_score(700, 300, 290))
        sensor = self._sensor(learner, t_outdoor=0.0, t0=17.0)
        with _patch_t0("number.oq_t0"), patch(
            "custom_components.quatt_stooklijn.actions.log_action"
        ) as log:
            sensor.native_value
            assert not log.called
            learner._score = _score(739, 396, 229)
            sensor.native_value
            sensor.native_value
        assert log.call_count == 1
        bericht = log.call_args.args[3]
        assert "met de zon van vandaag" in bericht
        assert "was het geleerde nulpunt zonder zon" in bericht
        assert log.call_args.kwargs["entity_id"] == sensor.entity_id

    def test_na_een_herstart_geen_valse_wissel_en_geen_helling(self):
        """Score nog niet berekend: vast als wachtstand, daarna meteen het doel."""
        learner = _learner(None)
        sensor = self._sensor(learner, t_outdoor=0.0, t0=17.0)
        with _patch_t0("number.oq_t0"), patch(
            "custom_components.quatt_stooklijn.actions.log_action"
        ) as log:
            assert sensor.native_value == round(HLC * 17.0)
            assert sensor.extra_state_attributes["nulpunt_reden"] == "de score wordt nog berekend"
            learner._score = _score(739, 396, 229)
            verwacht = round(FIT_SUN.effective_zero_point(HLC, 0.5), 2)
            assert sensor.native_value == round(HLC * verwacht)
        assert not log.called
