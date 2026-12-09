"""Net na een start is de retour nog water dat stilstond.

De adviezen rekenen met draaiende pomp ``retour + vraag / (1,16 · debiet)``.
Tweakers 06-12-2026 (Duo, radiatoren, thermostaat aan/uit): na 4,5 uur
stilstand startte de pomp om 23:36 met een retour van 17,7 °C. Het advies werd
22,6 °C, de max-water-bijsturing schreef 25, en de pomp stopte na één monster
weer. Vier keer in twee dagen landde een schrijfronde zo vlak na een start
(25–30 °C, tegen 34–38 de rondes ervoor en erna). Zie ``STARTUP_WARMUP_MIN``.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from custom_components.quatt_stooklijn.analysis.emitter import EmitterModel
from custom_components.quatt_stooklijn.analysis.thermal_model import supply_temp_for
from custom_components.quatt_stooklijn.const import STARTUP_WARMUP_MIN
from custom_components.quatt_stooklijn.helpers import FlowSmoother

from tests.test_room_setpoint import FLOW, INDOOR, OUTDOOR, RETURN, SETPOINT, _mpc_sensor, _sources

T0 = datetime(2026, 12, 5, 22, 0, tzinfo=timezone.utc)

# Het afgiftemodel uit de diagnostics van 06-12 (radiatoren, 581 uur).
BOUWMENEER = EmitterModel.from_dict({
    "k": 111.51, "n": 1.4, "debiet_lph": 800, "uren": 581,
    "fout_aanvoer_k": 1.16, "kamer_c": 19.64,
})


def _stop_dan_start(s: FlowSmoother, start: datetime) -> None:
    s.update(0.0, start - timedelta(minutes=5))
    s.update(801.0, start)


class TestStartHerkennen:

    def test_draaiend_na_herstart_telt_als_opstarten(self):
        """Tweakers 08-12-2026: HA herstartte terwijl de pomp aanging. Of hij
        net gestart is, is onbekend; dan het hoogste van retour en
        afgiftemodel, vanaf de eerste meting."""
        s = FlowSmoother()
        s.update(801.0, T0)
        assert s.warming_up(T0 + timedelta(minutes=30))
        s.update(801.0, T0 + timedelta(minutes=STARTUP_WARMUP_MIN))
        assert not s.warming_up(T0 + timedelta(minutes=STARTUP_WARMUP_MIN))

    def test_eerst_onbekend_dan_draaiend(self):
        """Een sensor die na de herstart eerst unavailable is: de eerste
        echte meting telt."""
        s = FlowSmoother()
        s.update(None, T0)
        s.update(801.0, T0 + timedelta(minutes=2))
        assert s.warming_up(T0 + timedelta(minutes=10))

    def test_herstart_met_stilstaande_pomp(self):
        """Stilstand bij de herstart: het venster begint pas bij de start."""
        s = FlowSmoother()
        s.update(0.0, T0)
        assert not s.warming_up(T0 + timedelta(minutes=1))
        _stop_dan_start(s, T0 + timedelta(hours=2))
        assert s.warming_up(T0 + timedelta(hours=2, minutes=10))

    def test_start_na_stilstand(self):
        s = FlowSmoother()
        _stop_dan_start(s, T0)
        assert s.warming_up(T0 + timedelta(minutes=15))

    def test_na_het_venster_weer_de_retour(self):
        s = FlowSmoother()
        _stop_dan_start(s, T0)
        s.update(801.0, T0 + timedelta(minutes=STARTUP_WARMUP_MIN))
        assert not s.warming_up(T0 + timedelta(minutes=STARTUP_WARMUP_MIN))

    def test_nieuwe_stilstand_nieuw_venster(self):
        """23:36 start, meteen weer uit, 00:06 opnieuw: het venster telt vanaf
        de tweede start."""
        s = FlowSmoother()
        _stop_dan_start(s, T0)
        s.update(0.0, T0 + timedelta(minutes=5))
        assert not s.warming_up(T0 + timedelta(minutes=6))
        tweede = T0 + timedelta(minutes=30)
        s.update(801.0, tweede)
        assert s.warming_up(tweede + timedelta(minutes=STARTUP_WARMUP_MIN - 1))

    def test_wegvallende_sensor_is_geen_stop(self):
        s = FlowSmoother()
        _stop_dan_start(s, T0)
        na = T0 + timedelta(minutes=STARTUP_WARMUP_MIN + 10)
        s.update(801.0, na)
        s.update(None, na + timedelta(minutes=1))
        s.update(801.0, na + timedelta(minutes=2))
        assert not s.warming_up(na + timedelta(minutes=3))


class TestAanvoerBijOpstarten:

    def test_koude_retour_telt_niet(self):
        """De start van 23:36: retour 17,7, vraag ~4,6 kW (verlies plus inhalen
        van 0,4 K). Uit de retour 22,6; uit het afgiftemodel ruim 30."""
        uit_retour = supply_temp_for(4600.0, 17.7, 801.0, 20.0, 55.0)
        met = supply_temp_for(4600.0, 17.7, 801.0, 20.0, 55.0,
                              emitter=BOUWMENEER, t_room=18.6, warmup=True)
        assert uit_retour == pytest.approx(22.6, abs=0.3)
        assert met > 30.0
        assert met == pytest.approx(BOUWMENEER.supply(4600.0, 18.6, 801.0), abs=0.1)

    def test_warme_retour_telt_meteen(self):
        """Nooit lager dan uit de retour: een retour die al hoger is dan het
        afgiftemodel zegt, telt mee."""
        uit_retour = supply_temp_for(3000.0, 40.0, 801.0, 20.0, 55.0)
        met = supply_temp_for(3000.0, 40.0, 801.0, 20.0, 55.0,
                              emitter=BOUWMENEER, t_room=19.0, warmup=True)
        assert met == uit_retour

    def test_zonder_opstarten_afgiftemodel_zoals_voorheen(self):
        """Stilstaande pomp (warmup False): het afgiftemodel alleen, ook als de
        retour hoger uitkomt."""
        met = supply_temp_for(3000.0, 40.0, 801.0, 20.0, 55.0,
                              emitter=BOUWMENEER, t_room=19.0)
        assert met == pytest.approx(BOUWMENEER.supply(3000.0, 19.0, 801.0), abs=0.1)


class TestMpcAdvies:
    """Het hele pad: debiet in de smoother, advies uit de MPC-sensor."""

    def _advies(self, smoother):
        states = {OUTDOOR: 6.3, RETURN: 17.7, FLOW: 801.0, INDOOR: 18.6, SETPOINT: 19.0}
        sensor = _mpc_sensor(**states)
        sensor.coordinator.flow_smoother = smoother
        sensor.emitter = BOUWMENEER
        with _sources():
            return sensor.native_value, sensor._emitter_args(801.0)

    def test_net_gestart(self):
        s = FlowSmoother()
        _stop_dan_start(s, datetime.now(timezone.utc) - timedelta(minutes=5))
        advies, args = self._advies(s)
        assert args.get("warmup") is True
        assert advies > 28.0

    def test_herstart_tijdens_start(self):
        """08-12-2026 21:39: eerste meting na de herstart draait al, retour
        koud. Tot beta.32 de retour: 29 °C geschreven bij ~33 nodig."""
        s = FlowSmoother()
        s.update(801.0, datetime.now(timezone.utc) - timedelta(minutes=5))
        advies, args = self._advies(s)
        assert args.get("warmup") is True
        assert advies > 28.0

    def test_draait_al_lang(self):
        """Zonder gemeten start: de retour, zoals altijd (CLAUDE.md, 0,09 K)."""
        s = FlowSmoother()
        s.update(801.0, datetime.now(timezone.utc) - timedelta(hours=3))
        advies, args = self._advies(s)
        assert args == {}
        assert advies < 25.0
