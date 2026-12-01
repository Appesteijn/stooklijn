"""Ketel laten bijspringen bij een aanhoudend tekort (opt-in, Tweakers 29-11-2026).

Hybride: met het plafond op advies + marge blijft de aanvoer te dicht bij de
max. aanvoertemperatuur, en laat de CiC de ketel niet bijspringen. Wie dat wil,
stelt een drempel in. Bewust op gemeten kamer en setpoint, niet op de
geschatte capaciteit.
"""

from __future__ import annotations

import time

import pytest

from custom_components.quatt_stooklijn.analysis.steering_effect import (
    BOILER_ASSIST,
    KNOB_CODES,
    state_name,
)
from custom_components.quatt_stooklijn.const import (
    CH_MAX_WATER_BOILER_ASSIST_AFTER_S,
    CH_MAX_WATER_BOILER_ASSIST_LOCKOUT_S,
    CH_MAX_WATER_BOILER_ASSIST_MIN_S,
    CH_MAX_WATER_BOILER_ASSIST_PROGRESS_S,
    CONF_INDOOR_TEMP_ENTITY,
    CONF_ROOM_SETPOINT_ENTITY,
    DOMAIN,
)
from tests.test_ch_max_water import CIC_NUMBER, FakeStore, _cic_op, _controller, _State

H = 3600
ROOM = "sensor.test_kamer"
SETPOINT = "sensor.test_setpoint"


def _met_tekort(ctrl, tekort):
    """Laat het tekort vast op een waarde staan (None = onbekend)."""
    ctrl._deficit = lambda: tekort
    return ctrl


class TestBeslissing:
    def test_standaard_uit(self):
        ctrl = _met_tekort(_controller(_cic_op().hass), 2.0)
        assert ctrl.boiler_assist_k == 0
        assert not ctrl._boiler_assist(0)
        assert not ctrl._boiler_assist(10 * H)

    def test_pas_los_na_twee_uur_tekort(self):
        ctrl = _met_tekort(_controller(_cic_op().hass, boiler_assist_k=0.5), 0.8)
        assert not ctrl._boiler_assist(0)
        assert not ctrl._boiler_assist(CH_MAX_WATER_BOILER_ASSIST_AFTER_S - 1)
        assert ctrl._boiler_assist(CH_MAX_WATER_BOILER_ASSIST_AFTER_S)
        assert ctrl.boiler_assist_active

    def test_kort_tekort_telt_niet(self):
        """Een nachtverlaging die de pomp zelf inhaalt: de klok begint opnieuw."""
        ctrl = _controller(_cic_op().hass, boiler_assist_k=0.5)
        _met_tekort(ctrl, 0.8)
        ctrl._boiler_assist(0)
        _met_tekort(ctrl, 0.4)
        ctrl._boiler_assist(H)
        _met_tekort(ctrl, 0.8)
        assert not ctrl._boiler_assist(2 * H)
        assert not ctrl._boiler_assist(3 * H + 1)
        assert ctrl._boiler_assist(4 * H)

    def test_precies_op_de_drempel_niet(self):
        ctrl = _met_tekort(_controller(_cic_op().hass, boiler_assist_k=0.5), 0.5)
        ctrl._boiler_assist(0)
        assert not ctrl._boiler_assist(3 * H)

    def test_hysterese_en_minimale_duur(self):
        ctrl = _met_tekort(_controller(_cic_op().hass, boiler_assist_k=0.6), 1.0)
        ctrl._boiler_assist(0)
        t0 = CH_MAX_WATER_BOILER_ASSIST_AFTER_S
        assert ctrl._boiler_assist(t0)
        # Onder de drempel, maar nog boven de helft: eigen maximum blijft.
        _met_tekort(ctrl, 0.4)
        assert ctrl._boiler_assist(t0 + 2 * H)
        # Onder de helft, maar nog geen uur terug: eigen maximum blijft.
        ctrl._assist_since = t0 + 2 * H
        _met_tekort(ctrl, 0.2)
        assert ctrl._boiler_assist(t0 + 2 * H + CH_MAX_WATER_BOILER_ASSIST_MIN_S - 1)
        assert not ctrl._boiler_assist(t0 + 2 * H + CH_MAX_WATER_BOILER_ASSIST_MIN_S)
        assert not ctrl.boiler_assist_active

    def test_na_afloop_weer_twee_uur_wachten(self):
        ctrl = _met_tekort(_controller(_cic_op().hass, boiler_assist_k=0.5), 1.0)
        ctrl._boiler_assist(0)
        ctrl._boiler_assist(2 * H)
        _met_tekort(ctrl, 0.1)
        assert not ctrl._boiler_assist(4 * H)
        _met_tekort(ctrl, 1.0)
        assert not ctrl._boiler_assist(5 * H)
        assert ctrl._boiler_assist(7 * H)

    def test_onbekend_tekort_laat_niet_los(self):
        ctrl = _met_tekort(_controller(_cic_op().hass, boiler_assist_k=0.5), None)
        ctrl._boiler_assist(0)
        assert not ctrl._boiler_assist(5 * H)

    def test_drempel_begrensd(self):
        assert _controller(_cic_op().hass, boiler_assist_k=-1).boiler_assist_k == 0
        assert _controller(_cic_op().hass, boiler_assist_k=9).boiler_assist_k == 3.0


class _Huis:
    """Kamer en setpoint die de test verzet; ``_deficit`` leest ze zoals echt."""

    def __init__(self, ctrl, kamer, setpoint=19.5):
        self.kamer, self.setpoint = kamer, setpoint

        def _deficit():
            ctrl._last_room = self.kamer
            return self.setpoint - self.kamer

        ctrl._deficit = _deficit


class TestGeenVoortgang:
    """Tweakers 01-12-2026: eigen maximum van 03:00 tot de herstart om 08:00.

    Komt de kamer met het eigen maximum niet bij, dan helpt de ketelhulp niet
    (de CiC laat de ketel niet bijspringen, of die kan het ook niet), en hoort
    het plafond weer bijgestuurd te worden.
    """

    def _aan(self, kamer=18.5, k=0.5):
        ctrl = _controller(_cic_op().hass, boiler_assist_k=k)
        huis = _Huis(ctrl, kamer)
        ctrl._boiler_assist(0)
        t0 = CH_MAX_WATER_BOILER_ASSIST_AFTER_S
        assert ctrl._boiler_assist(t0)
        return ctrl, huis, t0

    def test_kamer_stijgt_niet_dan_stopt_hij(self):
        ctrl, huis, t0 = self._aan()
        assert ctrl._boiler_assist(t0 + H)
        huis.kamer = 18.55
        assert not ctrl._boiler_assist(t0 + CH_MAX_WATER_BOILER_ASSIST_PROGRESS_S)
        assert not ctrl.boiler_assist_active
        assert ctrl._assist_blocked_until == (
            t0 + CH_MAX_WATER_BOILER_ASSIST_PROGRESS_S + CH_MAX_WATER_BOILER_ASSIST_LOCKOUT_S
        )

    def test_kamer_stijgt_dan_blijft_hij(self):
        ctrl, huis, t0 = self._aan()
        huis.kamer = 18.65
        assert ctrl._boiler_assist(t0 + CH_MAX_WATER_BOILER_ASSIST_PROGRESS_S)
        huis.kamer = 18.8
        assert ctrl._boiler_assist(t0 + CH_MAX_WATER_BOILER_ASSIST_PROGRESS_S + H)

    def test_venster_schuift_mee(self):
        """Eerst stijgen, daarna twee uur vlak: dan alsnog stoppen."""
        ctrl, huis, t0 = self._aan()
        huis.kamer = 18.7
        assert ctrl._boiler_assist(t0 + 2 * H)
        assert ctrl._boiler_assist(t0 + 3 * H)
        assert not ctrl._boiler_assist(t0 + 4 * H)

    def test_setpoint_omhoog_telt_niet_als_geen_voortgang(self):
        """Op de kamer, niet op het tekort: 's ochtends gaat het setpoint omhoog."""
        ctrl, huis, t0 = self._aan()
        huis.kamer, huis.setpoint = 18.7, 20.0
        assert ctrl._boiler_assist(t0 + CH_MAX_WATER_BOILER_ASSIST_PROGRESS_S)

    def test_herstel_gaat_voor(self):
        """Weer bij het setpoint: gewoon voorbij, geen blokkade."""
        ctrl, huis, t0 = self._aan()
        huis.kamer = 19.4
        assert not ctrl._boiler_assist(t0 + CH_MAX_WATER_BOILER_ASSIST_PROGRESS_S)
        assert ctrl._assist_blocked_until is None

    def test_geblokkeerd_dan_pas_na_afloop_weer_wachten(self):
        ctrl, huis, t0 = self._aan()
        t_stop = t0 + CH_MAX_WATER_BOILER_ASSIST_PROGRESS_S
        assert not ctrl._boiler_assist(t_stop)
        einde = t_stop + CH_MAX_WATER_BOILER_ASSIST_LOCKOUT_S
        assert not ctrl._boiler_assist(einde - 1)
        assert ctrl._deficit_since is None        # de klok liep niet tijdens de blokkade
        assert not ctrl._boiler_assist(einde)
        assert not ctrl._boiler_assist(einde + CH_MAX_WATER_BOILER_ASSIST_AFTER_S - 1)
        assert ctrl._boiler_assist(einde + CH_MAX_WATER_BOILER_ASSIST_AFTER_S)

    def test_zonder_kamer_geen_oordeel(self):
        """Een onbekende kamer is geen bewijs dat hij niet steeg."""
        ctrl, huis, t0 = self._aan()
        _met_tekort(ctrl, 0.8)
        ctrl._last_room = None
        assert ctrl._boiler_assist(t0 + 3 * H)

    def test_uitzetten_wist_de_blokkade(self):
        ctrl, huis, t0 = self._aan()
        ctrl._boiler_assist(t0 + CH_MAX_WATER_BOILER_ASSIST_PROGRESS_S)
        assert ctrl._assist_blocked_until is not None
        ctrl._assist_k = 0
        ctrl._boiler_assist(t0 + 3 * H)
        assert ctrl._assist_blocked_until is None

    @pytest.mark.asyncio
    async def test_tik_stuurt_het_plafond_weer_bij(self):
        knop = _cic_op(55)
        ctrl = _controller(knop.hass, boiler_assist_k=0.5)
        huis = _Huis(ctrl, 18.5)
        nu = time.time()
        ctrl._deficit_since = nu - CH_MAX_WATER_BOILER_ASSIST_AFTER_S
        await ctrl._async_tick(None)
        assert ctrl.boiler_assist_active and knop.waarde(CIC_NUMBER) == 55
        # Twee uur later, kamer gelijk: weer bijgestuurd op advies + marge.
        ctrl._assist_since -= CH_MAX_WATER_BOILER_ASSIST_PROGRESS_S
        ctrl._assist_rooms = [(t - CH_MAX_WATER_BOILER_ASSIST_PROGRESS_S, r) for t, r in ctrl._assist_rooms]
        await ctrl._async_tick(None)
        assert not ctrl.boiler_assist_active
        assert knop.waarde(CIC_NUMBER) == 40

    def test_status_toont_blokkade(self):
        from custom_components.quatt_stooklijn.sensor import QuattChMaxWaterSensor

        ctrl, huis, t0 = self._aan()
        ctrl._boiler_assist(t0 + CH_MAX_WATER_BOILER_ASSIST_PROGRESS_S)
        info = QuattChMaxWaterSensor._boiler_assist(ctrl)
        assert not info["actief"] and info["geblokkeerd_tot"].startswith("1970-01-01T")


class TestTekort:
    def _ctrl(self, kamer, setpoint):
        knop = _cic_op()
        knop.hass.data = {DOMAIN: {}}
        if kamer is not None:
            knop.states_dict[ROOM] = _State(str(kamer))
        if setpoint is not None:
            knop.states_dict[SETPOINT] = _State(str(setpoint))
        return _controller(
            knop.hass, entry_id="e1", boiler_assist_k=0.5,
            anchor_config={CONF_INDOOR_TEMP_ENTITY: ROOM, CONF_ROOM_SETPOINT_ENTITY: SETPOINT},
        )

    def test_setpoint_min_kamer(self):
        assert self._ctrl(18.7, 19.5)._deficit() == pytest.approx(0.8)

    def test_zonder_setpoint_geen_tekort(self):
        """Geen terugval op een aangenomen setpoint: daar brandt geen gas op."""
        assert self._ctrl(18.7, None)._deficit() is None

    def test_onzinnig_setpoint_genegeerd(self):
        assert self._ctrl(18.7, 3.0)._deficit() is None

    def test_zonder_kamer_geen_tekort(self):
        assert self._ctrl(None, 19.5)._deficit() is None


class TestTik:
    @pytest.mark.asyncio
    async def test_los_zet_eigen_waarde_terug(self):
        knop, store = _cic_op(55), FakeStore()
        ctrl = _met_tekort(_controller(knop.hass, store=store, boiler_assist_k=0.5), 0.8)
        await ctrl._async_tick(None)
        assert knop.waarde(CIC_NUMBER) == 40          # eerst gewoon bijgestuurd
        ctrl._deficit_since = time.time() - CH_MAX_WATER_BOILER_ASSIST_AFTER_S
        await ctrl._async_tick(None)
        assert ctrl.boiler_assist_active
        assert knop.waarde(CIC_NUMBER) == 55          # eigen waarde terug
        assert store.data == {"entities": {}}
        knop.calls.clear()
        await ctrl._async_tick(None)
        assert knop.calls == []                       # eigen maximum = niets schrijven

    @pytest.mark.asyncio
    async def test_na_afloop_weer_bijgestuurd(self):
        knop = _cic_op(55)
        ctrl = _met_tekort(_controller(knop.hass, boiler_assist_k=0.5), 0.8)
        ctrl._deficit_since = time.time() - CH_MAX_WATER_BOILER_ASSIST_AFTER_S
        await ctrl._async_tick(None)
        assert knop.waarde(CIC_NUMBER) == 55
        ctrl._assist_since = time.time() - CH_MAX_WATER_BOILER_ASSIST_MIN_S
        _met_tekort(ctrl, 0.1)
        await ctrl._async_tick(None)
        assert not ctrl.boiler_assist_active
        assert knop.waarde(CIC_NUMBER) == 40

    @pytest.mark.asyncio
    async def test_zelf_verzet_blijft_staan(self):
        knop = _cic_op(55)
        ctrl = _met_tekort(_controller(knop.hass, boiler_assist_k=0.5), 0.8)
        await ctrl._async_tick(None)
        knop.zet(CIC_NUMBER, 60)
        ctrl._deficit_since = time.time() - CH_MAX_WATER_BOILER_ASSIST_AFTER_S
        await ctrl._async_tick(None)
        assert knop.waarde(CIC_NUMBER) == 60


class TestSturingseffect:
    def test_eigen_stand(self):
        assert KNOB_CODES[BOILER_ASSIST] == 6
        assert state_name(BOILER_ASSIST) == "eigen maximum, ketel mag bijspringen"

    def test_balance_bias_leert_niet(self):
        """BalanceBias leert alleen als de stand "mpc" is."""
        from custom_components.quatt_stooklijn.sensor import QuattMpcSensor

        sensor = QuattMpcSensor.__new__(QuattMpcSensor)

        class _S:
            last_knob_states = (BOILER_ASSIST, "uit", False)

        sensor.steering = _S()
        assert not sensor._steers_max_water()
        _S.last_knob_states = ("mpc", "uit", False)
        assert sensor._steers_max_water()


class TestStatus:
    def test_attribuut(self):
        from custom_components.quatt_stooklijn.sensor import QuattChMaxWaterSensor

        ctrl = _met_tekort(_controller(_cic_op().hass, boiler_assist_k=0.5), 0.8)
        assert QuattChMaxWaterSensor._boiler_assist(_controller(_cic_op().hass)) is None
        ctrl._boiler_assist(0)
        assert QuattChMaxWaterSensor._boiler_assist(ctrl) == {
            "drempel_k": 0.5, "actief": False, "sinds": None, "tekort_k": 0.8,
            "geblokkeerd_tot": None,
        }
        ctrl._boiler_assist(CH_MAX_WATER_BOILER_ASSIST_AFTER_S)
        info = QuattChMaxWaterSensor._boiler_assist(ctrl)
        assert info["actief"] and info["sinds"].startswith("1970-01-01T02:00")


class TestStandInHetSturingseffect:
    def _sensor(self, ctrl):
        from unittest.mock import MagicMock

        from custom_components.quatt_stooklijn.steering_effect import (
            QuattSteeringEffectSensor,
        )

        sensor = QuattSteeringEffectSensor.__new__(QuattSteeringEffectSensor)
        sensor.hass = ctrl._hass
        sensor.hass.data = {DOMAIN: {"e1_ch_max_water": ctrl}}
        sensor._entry = MagicMock(entry_id="e1")
        return sensor

    def test_los_is_eigen_stand_met_gemeten_plafond(self, monkeypatch):
        from custom_components.quatt_stooklijn import steering_effect as se

        monkeypatch.setattr(se, "max_water_paused", lambda hass, entry_id: False)
        ctrl = _met_tekort(_controller(_cic_op(55).hass, boiler_assist_k=0.5), 0.8)
        ctrl._target_entity = CIC_NUMBER
        sensor = self._sensor(ctrl)
        cfg = {"ch_max_water_enabled": True}
        ctrl._boiler_assist(0)
        assert sensor._ceiling_state(cfg, False)[0] == "mpc"
        ctrl._boiler_assist(CH_MAX_WATER_BOILER_ASSIST_AFTER_S)
        assert sensor._ceiling_state(cfg, False) == (BOILER_ASSIST, 55.0)
