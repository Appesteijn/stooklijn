"""Een thermostaat als climate-entiteit als bron voor kamer en setpoint.

Tweakers 09-12-2026: een Honeywell Lyric (via resideo_native) staat in HA
alleen als ``climate.*``. Die heeft geen losse sensoren: de state is de modus
("heat"), kamertemperatuur en setpoint staan in de attributen. Zonder deze
ondersteuning kon zo'n gebruiker niets kiezen, of las de integratie "heat" als
getal (dus niets).

Alleen lezen. Het setpoint hoort bij de thermostaat (CLAUDE.md).
"""

from unittest.mock import MagicMock, patch

from homeassistant.helpers import entity_registry as er

from custom_components.quatt_stooklijn.const import (
    CONF_INDOOR_TEMP_ENTITY,
    CONF_ROOM_SETPOINT_ENTITY,
    DOMAIN,
)
from custom_components.quatt_stooklijn.discovery import (
    ROLE_INDOOR_TEMP,
    ROLE_ROOM_SETPOINT,
)
from custom_components.quatt_stooklijn.helpers import (
    CLIMATE_SETPOINT,
    get_float_state,
    is_climate,
)
from custom_components.quatt_stooklijn.sources import (
    SourceRegistry,
    is_usable,
    role_float,
    statistics_entity,
)

LYRIC = "climate.woonkamer"


class _State:
    def __init__(self, state, attributes=None):
        self.state = state
        self.attributes = attributes or {}


def _hass(states: dict, entries=()):
    hass = MagicMock()
    hass._test_entity_registry = er.FakeRegistry(entries)
    hass.states.get = lambda entity_id: states.get(entity_id)
    return hass


def _lyric(mode="heat", **attrs):
    return _State(mode, {"current_temperature": 20.4, "temperature": 21.0, **attrs})


class TestLezen:
    def test_kamertemperatuur_uit_current_temperature(self):
        hass = _hass({LYRIC: _lyric()})
        assert get_float_state(hass, LYRIC) == 20.4

    def test_setpoint_uit_temperature(self):
        hass = _hass({LYRIC: _lyric()})
        assert get_float_state(hass, LYRIC, climate_attr=CLIMATE_SETPOINT) == 21.0

    def test_heat_cool_valt_terug_op_ondergrens(self):
        """In heat_cool is ``temperature`` leeg; de stookgrens is target_temp_low."""
        hass = _hass({LYRIC: _lyric(
            "heat_cool", temperature=None, target_temp_low=20.5, target_temp_high=24.0)})
        assert get_float_state(hass, LYRIC, climate_attr=CLIMATE_SETPOINT) == 20.5

    def test_thermostaat_uit_heeft_geen_setpoint(self):
        """Dan valt de aanroeper terug, zoals bij een sensor zonder waarde."""
        hass = _hass({LYRIC: _lyric("off", temperature=None)})
        assert get_float_state(hass, LYRIC, climate_attr=CLIMATE_SETPOINT) is None
        # De kamer meet gewoon door.
        assert get_float_state(hass, LYRIC) == 20.4

    def test_unavailable_levert_niets(self):
        hass = _hass({LYRIC: _lyric("unavailable")})
        assert get_float_state(hass, LYRIC) is None

    def test_onzin_en_nan_in_attributen(self):
        hass = _hass({LYRIC: _lyric(current_temperature="nan", temperature="abc")})
        assert get_float_state(hass, LYRIC) is None
        assert get_float_state(hass, LYRIC, climate_attr=CLIMATE_SETPOINT) is None

    def test_sensor_ongewijzigd(self):
        """Een gewone sensor negeert climate_attr."""
        hass = _hass({"sensor.kamer": _State("19.8")})
        assert get_float_state(hass, "sensor.kamer", climate_attr=CLIMATE_SETPOINT) == 19.8

    def test_is_climate(self):
        assert is_climate(LYRIC)
        assert not is_climate("sensor.climate_woonkamer")
        assert not is_climate(None)


class TestRol:
    def test_rol_bepaalt_het_attribuut(self):
        hass = _hass({LYRIC: _lyric()})
        assert role_float(hass, LYRIC, ROLE_INDOOR_TEMP) == 20.4
        assert role_float(hass, LYRIC, ROLE_ROOM_SETPOINT) == 21.0
        assert role_float(hass, None, ROLE_INDOOR_TEMP) is None

    def test_bruikbaar_per_rol(self):
        """"heat" is geen getal, maar de thermostaat levert wel."""
        hass = _hass({LYRIC: _lyric("off", temperature=None)})
        assert is_usable(hass, LYRIC, ROLE_INDOOR_TEMP)
        assert not is_usable(hass, LYRIC, ROLE_ROOM_SETPOINT)

    def test_registry_kiest_de_thermostaat(self):
        """Ingesteld voor beide rollen; de bronlaag maakt er een actieve bron van."""
        hass = _hass({LYRIC: _lyric()}, entries=[
            er.RegistryEntry(entity_id=LYRIC, unique_id="lyric-1", platform="resideo_native"),
        ])
        config = {CONF_INDOOR_TEMP_ENTITY: LYRIC, CONF_ROOM_SETPOINT_ENTITY: LYRIC}
        registry = SourceRegistry(hass, config)
        registry.async_evaluate()
        assert registry.active_entity(ROLE_INDOOR_TEMP) == LYRIC
        assert registry.active_entity(ROLE_ROOM_SETPOINT) == LYRIC


class TestStatistiek:
    """Een climate-entiteit heeft geen uurstatistiek: dan een eigen sensor."""

    RAW = "sensor.quatt_warmteanalyse_kamertemperatuur_thermostaat_ruw"
    MIRROR = "sensor.quatt_warmteanalyse_kamer_setpoint"

    def _hass(self):
        return _hass({}, entries=[
            er.RegistryEntry(entity_id=self.RAW, unique_id="e1_thermostat_raw", platform=DOMAIN),
            er.RegistryEntry(entity_id=self.MIRROR,
                             unique_id=f"e1_source_{ROLE_ROOM_SETPOINT}", platform=DOMAIN),
            # De begrensde spiegel bestaat ook, maar mag voor de kamer niet winnen.
            er.RegistryEntry(entity_id="sensor.quatt_warmteanalyse_kamertemperatuur",
                             unique_id=f"e1_source_{ROLE_INDOOR_TEMP}", platform=DOMAIN),
        ])

    def test_kamer_wordt_de_ruwe_sensor_niet_de_spiegel(self):
        """De spiegel is al op de extra kamersensoren begrensd."""
        assert statistics_entity(self._hass(), "e1", LYRIC, ROLE_INDOOR_TEMP) == self.RAW

    def test_setpoint_wordt_de_spiegel(self):
        assert statistics_entity(self._hass(), "e1", LYRIC, ROLE_ROOM_SETPOINT) == self.MIRROR

    def test_sensor_blijft_zichzelf(self):
        assert statistics_entity(
            self._hass(), "e1", "sensor.kamer", ROLE_INDOOR_TEMP) == "sensor.kamer"

    def test_zonder_eigen_sensor_de_entity_zelf(self):
        """Dan levert de statistiek niets, en dat zegt de aanroeper zelf al."""
        assert statistics_entity(self._hass(), "e2", LYRIC, ROLE_INDOOR_TEMP) == LYRIC


class TestRuweThermostaatSensor:
    def _sensor(self, state):
        from custom_components.quatt_stooklijn.sensor import QuattRawThermostatSensor

        hass = _hass({LYRIC: state})
        entry = MagicMock(entry_id="e1", data={}, options={})
        with patch("custom_components.quatt_stooklijn.sensor.async_generate_entity_id",
                   side_effect=lambda fmt, oid, hass=None: fmt.format(oid)):
            sensor = QuattRawThermostatSensor(hass, entry, LYRIC)
        sensor.hass = hass
        return sensor

    def test_geeft_de_kamer_door_met_statistiek(self):
        from custom_components.quatt_stooklijn.sensor import SensorStateClass

        sensor = self._sensor(_lyric())
        assert sensor.native_value == 20.4
        assert sensor.available
        assert sensor._attr_state_class == SensorStateClass.MEASUREMENT
        assert sensor._attr_unique_id == "e1_thermostat_raw"
        assert sensor.entity_id == TestStatistiek.RAW
        assert sensor.extra_state_attributes == {"source_entity": LYRIC}

    def test_onbegrensd_ook_met_extra_kamersensoren(self):
        """Leest de climate zelf, nooit ``room_value``."""
        sensor = self._sensor(_lyric(current_temperature=22.7))
        with patch("custom_components.quatt_stooklijn.sensor.room_value",
                   return_value=20.0):
            assert sensor.native_value == 22.7

    def test_thermostaat_weg_dan_niet_beschikbaar(self):
        sensor = self._sensor(_lyric("unavailable"))
        assert sensor.native_value is None
        assert not sensor.available


class TestKamersensorenLerenTegenDeRuweSensor:
    """Met een climate-thermostaat leren de extra kamersensoren hun verschil
    uit de uurstatistiek van de ruwe thermostaatsensor."""

    def test_verschil_geleerd(self, monkeypatch):
        import asyncio
        import sys
        from types import ModuleType

        ir = ModuleType("homeassistant.helpers.issue_registry")
        ir.async_create_issue = MagicMock()
        ir.async_delete_issue = MagicMock()
        ir.IssueSeverity = MagicMock(WARNING="warning")
        monkeypatch.setitem(sys.modules, "homeassistant.helpers.issue_registry", ir)
        monkeypatch.setattr(sys.modules["homeassistant.helpers"], "issue_registry", ir,
                            raising=False)
        from datetime import datetime
        from unittest.mock import AsyncMock
        from zoneinfo import ZoneInfo

        import pytest

        from custom_components.quatt_stooklijn import room_temperature as rt
        from custom_components.quatt_stooklijn.const import CONF_INDOOR_TEMP_REFERENCES

        ams = ZoneInfo("Europe/Amsterdam")
        mid = "sensor.midden"
        hass = _hass({LYRIC: _lyric(), mid: _State("21.45")}, entries=[
            er.RegistryEntry(entity_id=TestStatistiek.RAW,
                             unique_id="e1_thermostat_raw", platform=DOMAIN),
        ])
        hass.data = {DOMAIN: {}}
        with patch.object(rt, "Store", MagicMock()):
            room = rt.RoomTemperature(hass, "e1", {CONF_INDOOR_TEMP_REFERENCES: [mid]})
        room._store = MagicMock(async_save=AsyncMock(), async_load=AsyncMock(return_value=None))

        start = datetime(2026, 11, 13, 0, 0, tzinfo=ams).timestamp()
        hours = [start + k * 3600 for k in range(14 * 24)]
        raw = {t: 20.0 for t in hours}
        ref = {t: 21.45 for t in hours}
        means = AsyncMock(return_value={TestStatistiek.RAW: raw, mid: ref})
        with patch.object(rt, "async_source_entity", return_value=LYRIC), \
             patch("custom_components.quatt_stooklijn.sensor.async_hourly_means", means), \
             patch.object(rt.time, "time", return_value=start + 14 * 86400), \
             patch.object(rt.dt_util, "get_default_time_zone", return_value=ams):
            asyncio.run(room.async_refresh())

        assert means.call_args.args[1] == [TestStatistiek.RAW, mid]
        assert room.offsets == {mid: pytest.approx(-1.45)}
        # Geleerd voor de thermostaat zelf, dus live telt de begrenzing.
        assert room._learned_for == LYRIC


class TestKiezer:
    def test_kamer_en_setpoint_accepteren_climate(self):
        from custom_components.quatt_stooklijn import config_flow

        assert config_flow.ROOM_SOURCE_DOMAINS == ["sensor", "climate"]
        selector = config_flow._entity(config_flow.ROOM_SOURCE_DOMAINS)
        assert selector["config"]["domain"] == ["sensor", "climate"]


class TestAdviesLeestHetSetpoint:
    """Het advies rekent op ``temperature``, niet op de kamer of op "heat"."""

    def _sensor(self, state):
        from tests.test_room_setpoint import _mpc_sensor

        sensor = _mpc_sensor()
        sensor.hass = _hass({LYRIC: state})
        return sensor

    def _sources(self):
        return patch(
            "custom_components.quatt_stooklijn.sensor.async_source_entity",
            side_effect=lambda hass, entry_id, role, **kw: LYRIC,
        )

    def test_setpoint_van_de_thermostaat(self):
        sensor = self._sensor(_lyric())
        with self._sources():
            assert sensor._resolve_room_setpoint() == (21.0, "thermostaat")

    def test_thermostaat_uit_geeft_de_terugval(self):
        sensor = self._sensor(_lyric("off", temperature=None))
        with self._sources():
            assert sensor._resolve_room_setpoint()[1] == "terugval"
