"""Auto-detectie van Quatt-entiteiten via het entity-register.

De Quatt-integratie zet ``_attr_has_entity_name = True``, waardoor Home Assistant
entity-IDs opbouwt als ``sensor.<device>_<entity>``. Sinds de v2→v3 migratie van
die integratie is het ene generieke ``Heatpump``-device vervangen door losse
devices (``CIC``, ``Flowmeter``, ``Heatpump 1``, ``Boiler``, ``Thermostat``, …).

HA hernoemt bestaande entity-IDs nooit bij zo'n device-wijziging. Daardoor lopen
er twee naamgevingen naast elkaar in het veld:

    installatie vóór de migratie : sensor.heatpump_flowmeter_temperature
    installatie ná de migratie   : sensor.flowmeter_temperature

Hardcoded entity-IDs werken dus per definitie maar voor één van beide groepen.
De ``unique_id`` van de Quatt-integratie is wél stabiel:

    <hub_id>:<device_id>:<sensor_key>

bijvoorbeeld ``CIC-abc123:flowmeter:flowMeter.waterSupplyTemperature``. Die
sleutel verandert niet als het device hernoemd wordt, dus we zoeken daarop.
"""

from __future__ import annotations

import logging

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er

from .const import (
    CONF_FLOW_ENTITY,
    CONF_POWER_ENTITY,
    CONF_POWER_INPUT_ENTITY,
    CONF_RETURN_TEMP_ENTITY,
    CONF_SUPPLY_TEMP_ENTITY,
    CONF_TEMP_ENTITIES,
)
from .heat_demand import (
    PROXY_FALLBACK_ENTITY,
    PROXY_UNIQUE_ID,
    SOURCE_SELECTOR_ENTITY,
    HeatDemandLink,
    selector_entity,
)

_LOGGER = logging.getLogger(__name__)

# Platform (integratie-domein) van de officiële Quatt-integratie.
QUATT_PLATFORM = "quatt"

# OpenQuatt draait op ESPHome; er is geen eigen platform-naam om op te filteren.
OPENQUATT_PLATFORM = "esphome"

# Entity-naam die alleen op een OpenQuatt-node voorkomt. Hiermee wordt bepaald
# wélke ESPHome-node OpenQuatt is — zonder deze check zou een willekeurige
# andere node met een sensor "Total Heat Power" ook meegenomen worden.
OPENQUATT_SIGNATURE_NAME = "OpenQuatt Version"

# Logische rollen die deze integratie nodig heeft.
ROLE_SUPPLY_TEMP = "supply_temp"
ROLE_FLOW_RATE = "flow_rate"
ROLE_RETURN_TEMP = "return_temp"
ROLE_OUTDOOR_TEMP = "outdoor_temp"
ROLE_TOTAL_POWER = "total_power"
ROLE_POWER_INPUT = "power_input"
ROLE_BOILER_HEAT = "boiler_heat"
ROLE_INDOOR_TEMP = "indoor_temp"
ROLE_CH_MAX_WATER = "ch_max_water"
ROLE_CONTROL_SETPOINT = "control_setpoint"
ROLE_ROOM_SETPOINT = "room_setpoint"
ROLE_COP = "cop"
# Compressorfrequentie per warmtepomp. Hieruit worden de starts geteld: de
# overgang van stilstand naar draaien is één start.
#
# Bewust de frequentie en niet het thermisch vermogen. Tijdens een ontdooicyclus
# blijft de compressor draaien (omgekeerd), terwijl het thermisch vermogen naar
# nul of negatief zakt — op vermogen tellen levert dus valse starts op, precies
# bij de buitentemperaturen waar de vraag "pendelt hij?" het meest speelt.
#
# Twee rollen, en niet hp2 als terugval op hp1. Een duo wisselt de units slim om
# en om af, dus ze starten en stoppen onafhankelijk van elkaar. Wie alleen hp1
# volgt telt daardoor ruwweg de helft, en ziet een installatie die om beurten
# kortcyclet aan voor een rustig draaiende. Beide tellen mee, opgeteld.
#
# Op een solo blijft de tweede rol leeg. Daarom staat hij niet in MIRROR_SPECS:
# een ontbrekende spiegel zou op elke solo-installatie als gemiste bron in de
# Databronnen-kaart komen te staan.
ROLE_COMPRESSOR = "compressor"
ROLE_COMPRESSOR_2 = "compressor_2"
# Watertemperatuur aan de uitgang van elke unit. Alleen gelezen door de
# controle op de aanvoersensor (supply_check.py): bij een duo staan de units in
# serie (de Quatt-integratie rekent het totale ΔT zelf als hp2-uit − hp1-in), dus
# hp2-uit is het water dat de woning in gaat, gemeten met dezelfde soort sensor
# als de retour. Op een solo blijft de tweede rol leeg.
ROLE_HP1_WATER_OUT = "hp1_water_out"
ROLE_HP2_WATER_OUT = "hp2_water_out"
# Ontdooivlag per unit (binary_sensor). Alleen gelezen door de aanvoeradviezen,
# die tijdens een ontdooiing de retour van ervoor vasthouden (ReturnHold). Geen
# spiegel en geen bron in de registry: die rekenen met getallen. Alle kandidaten
# tellen, niet één winnaar: op het testhuis stond de Quatt-vlag een week lang
# uit terwijl OpenQuatt 128 ontdooiingen meldde.
ROLE_DEFROST = "defrost"
ROLE_DEFROST_2 = "defrost_2"
# De twee geluidsniveau-keuzeknoppen van de CiC.
#
# Deze stonden tot v0.10.1 als kale entity-ID in switch.py — en dan uitsluitend
# in de ná-migratie vorm. Precies de valkuil die bovenaan dit bestand beschreven
# staat: installaties van vóór de v2→v3 migratie heten
# ``select.heatpump_cic_day_max_sound_level`` en kregen dus een geluidsfunctie
# die stilzwijgend niets deed.
ROLE_SOUND_DAY = "sound_day"
ROLE_SOUND_NIGHT = "sound_night"
# Power House-modelparameters. Alleen OpenQuatt kent deze; de Quatt-integratie
# heeft geen equivalent, dus ze staan bewust niet in QUATT_KEYS of
# FALLBACK_ENTITIES. Ze zijn ook geen meting maar een instelknop — de spiegels
# in sources.py laten ze daarom links liggen.
ROLE_PH_ZERO_POWER_TEMP = "ph_zero_power_temp"
ROLE_PH_COLD_TEMP = "ph_cold_temp"
ROLE_PH_RATED_POWER = "ph_rated_power"
# De keuzeknop die bepaalt of Power House naar een externe warmtevraag luistert.
# Uitsluitend om te *lezen*: hij zegt of de gepubliceerde warmtevraag ergens
# aankomt. Bewust géén schrijfbestemming, en dus ook niet bekend bij
# ``async_resolve_setting_entity`` — deze integratie zet de regelaar niet zelf
# in een andere modus.
ROLE_EXT_HEAT_DEMAND_SOURCE = "ext_heat_demand_source"
# Wat Power House op dít moment als feedforward gebruikt: "external" of "model".
# Dit is de enige betrouwbare bevestiging dat een gepubliceerde vraag ook echt
# aankomt — ``Power House – P_house`` toont bewust altijd de gemodelleerde
# waarde, ook terwijl een externe vraag stuurt, en is dus géén indicator.
ROLE_PH_DEMAND_SOURCE = "ph_demand_source"

# Rol → Quatt sensor-keys, in volgorde van voorkeur. Deze keys komen uit
# sensor_descriptions_cic.py / sensor_descriptions_heat.py / number.py van de
# Quatt-integratie en zijn onafhankelijk van de device-naamgeving.
QUATT_KEYS: dict[str, tuple[str, ...]] = {
    ROLE_SUPPLY_TEMP: ("flowMeter.waterSupplyTemperature",),
    ROLE_FLOW_RATE: ("qc.flowRateFiltered",),
    ROLE_RETURN_TEMP: ("hp1.temperatureWaterIn", "hp2.temperatureWaterIn"),
    # Buitentemperatuur: de warmtepomp-sensor is nauwkeuriger dan de
    # thermostaat-waarde, dus hp1/hp2 gaan voor.
    ROLE_OUTDOOR_TEMP: (
        "hp1.temperatureOutside",
        "hp2.temperatureOutside",
        "temperatureOutside",
    ),
    ROLE_TOTAL_POWER: ("computedPower",),
    ROLE_POWER_INPUT: ("computedPowerInput",),
    ROLE_BOILER_HEAT: ("boiler.computedBoilerHeatPower",),
    ROLE_INDOOR_TEMP: ("thermostat.otFtRoomTemperature",),
    ROLE_CH_MAX_WATER: ("chMaxWaterTemperature",),
    ROLE_CONTROL_SETPOINT: ("thermostat.otFtControlSetpoint",),
    ROLE_ROOM_SETPOINT: ("thermostat.otFtRoomSetpoint",),
    ROLE_COP: ("computedQuattCop",),
    # Alleen de heatPumps.N-vorm is geverifieerd tegen een draaiende
    # Quatt-integratie; de hp1./hp2.-vorm hierboven komt uit oudere versies.
    ROLE_COMPRESSOR: ("heatPumps.0.compressorFrequency",),
    ROLE_COMPRESSOR_2: ("heatPumps.1.compressorFrequency",),
    ROLE_HP1_WATER_OUT: ("hp1.temperatureWaterOut",),
    ROLE_HP2_WATER_OUT: ("hp2.temperatureWaterOut",),
    ROLE_DEFROST: ("hp1.computedDefrost",),
    ROLE_DEFROST_2: ("hp2.computedDefrost",),
    ROLE_SOUND_DAY: ("dayMaxSoundLevel",),
    ROLE_SOUND_NIGHT: ("nightMaxSoundLevel",),
}

# Terugvalnamen als auto-detectie niets vindt (Quatt-integratie afwezig, of een
# andere warmtepomp). Legacy-naam eerst — die hoort bij de oudste installaties,
# waar deze integratie vandaan komt. Alleen gebruikt als de entity bestaat.
FALLBACK_ENTITIES: dict[str, tuple[str, ...]] = {
    ROLE_SUPPLY_TEMP: (
        "sensor.heatpump_flowmeter_temperature",
        "sensor.flowmeter_temperature",
    ),
    ROLE_FLOW_RATE: (
        "sensor.heatpump_flowmeter_flowrate",
        "sensor.flowmeter_flowrate",
    ),
    ROLE_RETURN_TEMP: (
        "sensor.heatpump_hp1_temperature_water_in",
        "sensor.heatpump_1_temperature_water_in",
    ),
    ROLE_OUTDOOR_TEMP: (
        "sensor.heatpump_hp1_temperature_outside",
        "sensor.heatpump_1_temperature_outside",
        "sensor.thermostat_temperature_outside",
    ),
    ROLE_TOTAL_POWER: (
        "sensor.heatpump_total_power",
        "sensor.cic_total_power",
    ),
    ROLE_POWER_INPUT: (
        "sensor.heatpump_total_power_input",
        "sensor.cic_total_power_input",
    ),
    ROLE_BOILER_HEAT: (
        "sensor.heatpump_boiler_heat_power",
        "sensor.boiler_heat_power",
    ),
    ROLE_INDOOR_TEMP: (
        "sensor.heatpump_thermostat_room_temperature",
        "sensor.thermostat_room_temperature",
    ),
    ROLE_CH_MAX_WATER: (
        "number.heatpump_cic_max_water_temperature",
        "number.cic_max_water_temperature",
    ),
    ROLE_CONTROL_SETPOINT: (
        "sensor.heatpump_thermostat_control_setpoint",
        "sensor.thermostat_control_setpoint",
    ),
    ROLE_ROOM_SETPOINT: (
        "sensor.heatpump_thermostat_room_setpoint",
        "sensor.thermostat_room_setpoint",
    ),
    ROLE_COP: (
        "sensor.heatpump_total_quatt_cop",
        "sensor.cic_total_quatt_cop",
    ),
    ROLE_COMPRESSOR: (
        "sensor.heatpump_1_compressor_frequency",
        "sensor.openquatt_hp1_compressor_frequency",
    ),
    ROLE_COMPRESSOR_2: (
        "sensor.heatpump_2_compressor_frequency",
        "sensor.openquatt_hp2_compressor_frequency",
    ),
    ROLE_HP1_WATER_OUT: (
        "sensor.heatpump_hp1_temperature_water_out",
        "sensor.openquatt_hp1_water_out_temperature",
    ),
    ROLE_HP2_WATER_OUT: (
        "sensor.heatpump_hp2_temperature_water_out",
        "sensor.openquatt_hp2_water_out_temperature",
    ),
    ROLE_DEFROST: (
        "binary_sensor.heatpump_hp1_defrost",
        "binary_sensor.heatpump_1_defrost",
        "binary_sensor.openquatt_hp1_defrost",
    ),
    ROLE_DEFROST_2: (
        "binary_sensor.heatpump_hp2_defrost",
        "binary_sensor.heatpump_2_defrost",
        "binary_sensor.openquatt_hp2_defrost",
    ),
    ROLE_SOUND_DAY: (
        "select.heatpump_cic_day_max_sound_level",
        "select.cic_day_max_sound_level",
    ),
    ROLE_SOUND_NIGHT: (
        "select.heatpump_cic_night_max_sound_level",
        "select.cic_night_max_sound_level",
    ),
}

# Rol → OpenQuatt entity-namen, in volgorde van voorkeur.
#
# ESPHome bouwt zijn unique_id op als "<mac>/<n>/<domain>/<Naam>", waarbij de
# naam letterlijk uit de firmware-YAML komt. Die naam is dus de stabiele sleutel
# — de entity-ID juist niet. Dat is hier geen theoretisch punt: OpenQuatt heeft
# zowel een "Curve Tsupply @ -10°C" als een "Curve Tsupply @ 10°C", en HA heeft
# daar `number.openquatt_curve_tsupply_10degc` en `..._10degc_2` van gemaakt.
# Op entity-ID matchen verwisselt die twee stilletjes; op naam matchen niet.
OPENQUATT_NAMES: dict[str, tuple[str, ...]] = {
    ROLE_SUPPLY_TEMP: ("Water Supply Temp (Selected)",),
    ROLE_FLOW_RATE: ("Flow average (Selected)", "HP1 - Flow"),
    ROLE_RETURN_TEMP: ("HP1 - Water in temperature", "HP2 - Water in temperature"),
    ROLE_OUTDOOR_TEMP: (
        "Outside Temperature (Selected)",
        "HP1 - Outside temperature",
        "HP2 - Outside temperature",
    ),
    ROLE_TOTAL_POWER: ("Total Heat Power",),
    ROLE_POWER_INPUT: ("Total Power Input",),
    ROLE_BOILER_HEAT: ("Boiler Heat Power",),
    ROLE_INDOOR_TEMP: ("Room Temperature (Selected)",),
    ROLE_CH_MAX_WATER: ("Maximum water temperature",),
    ROLE_CONTROL_SETPOINT: ("OT - Control Setpoint",),
    ROLE_ROOM_SETPOINT: ("Room Setpoint (Selected)", "OT - Room Setpoint"),
    ROLE_COP: ("Total COP",),
    ROLE_COMPRESSOR: ("HP1 - Compressor frequency",),
    ROLE_COMPRESSOR_2: ("HP2 - Compressor frequency",),
    ROLE_HP1_WATER_OUT: ("HP1 - Water out temperature",),
    ROLE_HP2_WATER_OUT: ("HP2 - Water out temperature",),
    ROLE_DEFROST: ("HP1 - Defrost",),
    ROLE_DEFROST_2: ("HP2 - Defrost",),
    # "Maximum heating outdoor temperature" heet in de firmware nog
    # house_zero_power_temp_c; ESPHome bouwt de entity-ID uit de *naam*, dus dit
    # is de stabiele sleutel — niet de id en niet number.openquatt_house_zero_*.
    ROLE_PH_ZERO_POWER_TEMP: ("Maximum heating outdoor temperature",),
    ROLE_PH_COLD_TEMP: ("House cold temp",),
    ROLE_PH_RATED_POWER: ("Rated maximum house power",),
    ROLE_EXT_HEAT_DEMAND_SOURCE: ("External Heat Demand Source",),
    # Let op het en-streepje (–), niet een gewoon koppelteken: zo staat het in
    # de firmware-YAML, en de naam is hier de sleutel.
    ROLE_PH_DEMAND_SOURCE: ("Power House – demand source",),
}


#: Bronkeuzes waarbij OpenQuatt de kamer van buitenaf krijgt. Dan is
#: "(Selected)" geen thermostaat meer maar wat Home Assistant, de API of MQTT
#: erin zet — en dat kan de kamerspiegel van deze integratie zelf zijn.
OPENQUATT_EXTERNAL_INPUTS = frozenset({"HA input", "API input", "MQTT"})

#: Rol → (gekozen waarde, bronkeuze, ruwe waarden in volgorde van voorkeur).
#: Zie ``async_openquatt_feedback_substitutes``.
OPENQUATT_SELECTED_RAW: dict[str, tuple[str, str, tuple[str, ...]]] = {
    ROLE_INDOOR_TEMP: (
        "Room Temperature (Selected)", "Room Temperature Source",
        ("OT - Room Temperature", "CIC - Room temperature"),
    ),
    ROLE_ROOM_SETPOINT: (
        "Room Setpoint (Selected)", "Room Setpoint Source",
        ("OT - Room Setpoint", "CIC - Room setpoint"),
    ),
}


@callback
def async_openquatt_feedback_substitutes(
    hass: HomeAssistant, node: dict[str, str] | None = None
) -> dict[str, str | None]:
    """``(Selected)``-entity → wat er in plaats daarvan gelezen moet worden.

    Alleen voor rollen waarvan de bronkeuze in OpenQuatt nu op een externe
    ingang staat (``OPENQUATT_EXTERNAL_INPUTS``). Wie OpenQuatt op de
    begrensde kamertemperatuur laat regelen (KAMERSENSOREN_PLAN.md, stap 6),
    zet "Room Temperature Source" op "HA input" met de spiegel als bron. Las
    de integratie dan nog "(Selected)" als thermostaat, dan werd de spiegel
    ``min(zichzelf, referentie + 0,3)``: hij kan alleen nog dalen, OpenQuatt
    ziet een steeds koudere kamer en stookt door. Hetzelfde geldt straks voor
    het setpoint (MPC_ZON_PLAN.md, stap 5: T_plan via HA input).

    De vervanger is de eerste ruwe waarde van de node die een getal geeft
    (OT, dan CiC), anders de eerste die bestaat; None als er geen is. Een
    vervanger die niets levert valt in het register vanzelf af.
    """
    if node is None:
        node = _async_openquatt_node(hass)
    if not node:
        return {}
    out: dict[str, str | None] = {}
    for selected_name, select_name, raw_names in OPENQUATT_SELECTED_RAW.values():
        selected = node.get(selected_name)
        select = node.get(select_name)
        state = hass.states.get(select) if select else None
        if not selected or state is None or state.state not in OPENQUATT_EXTERNAL_INPUTS:
            continue
        raws = [node[n] for n in raw_names if n in node]
        live = [e for e in raws if _has_number(hass, e)]
        out[selected] = (live or raws or [None])[0]
    return out


def _has_number(hass: HomeAssistant, entity_id: str) -> bool:
    state = hass.states.get(entity_id)
    if state is None:
        return False
    try:
        float(state.state)
    except (TypeError, ValueError):
        return False
    return True


@callback
def async_quatt_hub(hass: HomeAssistant, entity_id: str | None) -> str | None:
    """Geef de CiC (hub) waar een Quatt-entity bij hoort, of None.

    De unique_id van een Quatt-entity begint met ``<hub_id>:``. Entiteiten van
    andere platforms (OpenQuatt, templates, …) horen bij geen enkele hub.
    """
    if not entity_id:
        return None
    reg_entry = er.async_get(hass).async_get(entity_id)
    if reg_entry is None or reg_entry.platform != QUATT_PLATFORM:
        return None
    hub, sep, _ = reg_entry.unique_id.partition(":")
    return hub if sep else None


# Instellingen die zeggen wélke installatie een entry analyseert, in volgorde
# van zeggingskracht. Bewust alleen metingen die de gebruiker zelf kiest: een
# instelknop als ``ch_max_water_entity`` of een rol als de compressor kan een
# voorgevuld voorstel van een andere CiC bevatten, en mag dan niet meetellen.
ANCHOR_CONF_KEYS: tuple[str, ...] = (
    CONF_POWER_ENTITY,
    CONF_FLOW_ENTITY,
    CONF_SUPPLY_TEMP_ENTITY,
    CONF_RETURN_TEMP_ENTITY,
    CONF_POWER_INPUT_ENTITY,
    CONF_TEMP_ENTITIES,
)


@callback
def async_config_quatt_hubs(hass: HomeAssistant, config: dict | None) -> set[str]:
    """Bij welke CiC hoort de installatie die deze config analyseert?

    Met twee Quatt-installaties in één HA — bijvoorbeeld die van jezelf en die
    van de buren, elk met een eigen entry van deze integratie — mag de detectie
    niet vrij kiezen. ``async_discover_quatt_entities`` pakt anders per sleutel
    de eerste hub die het register oplevert, en een analyse mengt stilletjes de
    metingen van twee huizen.

    De eerste instelling uit ``ANCHOR_CONF_KEYS`` die naar een Quatt-entity
    wijst, verankert de entry aan diens hub. Leeg = geen anker (geen Quatt-
    entity ingesteld, of alleen OpenQuatt), en dan verandert er niets.

    Alleen een hub die zelf rollen uit ``QUATT_KEYS`` levert telt als anker.
    De Quatt-integratie maakt ook aparte hubs voor de Home Battery (``BAT-…``)
    en Quatt Energy (``ENG-…``). Wie daar bijvoorbeeld het opgenomen vermogen
    van kiest, zou de entry anders aan een hub zonder CiC-metingen ankeren, en
    dan valt alle detectie van de eigen CiC weg.
    """
    entity_ids: list = []
    for key in ANCHOR_CONF_KEYS:
        value = (config or {}).get(key)
        entity_ids.extend(value if isinstance(value, (list, tuple)) else [value])
    return _async_anchor_hubs(hass, entity_ids)


@callback
def _async_anchor_hubs(hass: HomeAssistant, entity_ids) -> set[str]:
    """De hub van de eerste entity die een CiC als anker oplevert, of leeg."""
    role_hubs: set[str] | None = None
    for item in entity_ids:
        if not isinstance(item, str):
            continue
        hub = async_quatt_hub(hass, item.strip())
        if not hub:
            continue
        if role_hubs is None:
            role_hubs = _async_role_hubs(hass)
        if hub in role_hubs:
            return {hub}
    return set()


@callback
def _async_role_hubs(hass: HomeAssistant) -> set[str]:
    """Quatt-hubs met minstens één entity voor een rol uit ``QUATT_KEYS``."""
    keys = {key for role_keys in QUATT_KEYS.values() for key in role_keys}
    hubs: set[str] = set()
    for reg_entry in er.async_get(hass).entities.values():
        if reg_entry.platform != QUATT_PLATFORM:
            continue
        hub, sep, _ = reg_entry.unique_id.partition(":")
        if sep and reg_entry.unique_id.rpartition(":")[2] in keys:
            hubs.add(hub)
    return hubs


@callback
def _in_hubs(hass: HomeAssistant, entity_id: str, hubs: set[str]) -> bool:
    """Mag deze entity meedoen gegeven de ankers ``hubs``?

    Zonder ankers mag alles. Een entity die bij geen hub hoort (OpenQuatt,
    template) ook; alleen een Quatt-entity van een vreemde CiC valt af.
    """
    if not hubs:
        return True
    hub = async_quatt_hub(hass, entity_id)
    return hub is None or hub in hubs


@callback
def async_discover_quatt_entities(
    hass: HomeAssistant, hubs: set[str] | None = None
) -> dict[str, str]:
    """Zoek per rol de bijbehorende Quatt-entity op via het entity-register.

    Geeft een ``{rol: entity_id}``-mapping terug met alleen de rollen die
    daadwerkelijk gevonden zijn. Ontbreekt de Quatt-integratie, dan is het
    resultaat leeg — dat is geen fout. Met ``hubs`` tellen alleen entiteiten
    van die CiC's mee (zie ``async_config_quatt_hubs``).
    """
    registry = er.async_get(hass)

    # sensor_key → entity_id voor alles wat de Quatt-integratie heeft aangemaakt.
    by_key: dict[str, str] = {}
    for reg_entry in registry.entities.values():
        if reg_entry.platform != QUATT_PLATFORM or reg_entry.disabled:
            continue
        if hubs and reg_entry.unique_id.partition(":")[0] not in hubs:
            continue
        # unique_id = "<hub_id>:<device_id>:<sensor_key>"; de sensor-key bevat
        # zelf geen dubbele punt, dus de laatste ':' is de scheiding.
        _, sep, sensor_key = reg_entry.unique_id.rpartition(":")
        if sep and sensor_key:
            by_key.setdefault(sensor_key, reg_entry.entity_id)

    resolved: dict[str, str] = {}
    for role, keys in QUATT_KEYS.items():
        for key in keys:
            if key in by_key:
                resolved[role] = by_key[key]
                break

    if resolved:
        _LOGGER.debug("Quatt auto-detectie: %d van %d rollen gevonden — %s",
                      len(resolved), len(QUATT_KEYS), resolved)
    else:
        _LOGGER.debug(
            "Quatt auto-detectie: geen entiteiten van platform '%s' gevonden",
            QUATT_PLATFORM,
        )
    return resolved


@callback
def _async_openquatt_node(hass: HomeAssistant) -> dict[str, str]:
    """Geef ``{entity-naam: entity_id}`` van de ESPHome-node die OpenQuatt draait.

    ESPHome-entiteiten van álle nodes delen hetzelfde platform, dus ze worden
    eerst op MAC-adres gegroepeerd; alleen de groep die
    ``OPENQUATT_SIGNATURE_NAME`` bevat telt mee. Leeg = geen OpenQuatt.
    """
    registry = er.async_get(hass)

    by_node: dict[str, dict[str, str]] = {}
    for reg_entry in registry.entities.values():
        if reg_entry.platform != OPENQUATT_PLATFORM or reg_entry.disabled:
            continue
        # unique_id = "<mac>/<index>/<domain>/<naam>". De naam mag zelf een '/'
        # bevatten, dus splitsen met maxsplit=3.
        parts = reg_entry.unique_id.split("/", 3)
        if len(parts) != 4:
            continue
        mac, _index, _domain, name = parts
        by_node.setdefault(mac, {}).setdefault(name, reg_entry.entity_id)

    return next(
        (names for names in by_node.values() if OPENQUATT_SIGNATURE_NAME in names),
        {},
    )


@callback
def async_openquatt_node_entities(hass: HomeAssistant) -> set[str]:
    """Álle entity-ID's die op de OpenQuatt-node zitten.

    Nodig om te bepalen of een willekeurige entity van OpenQuatt komt, ook als
    het niet degene is die voor een rol is gekozen.
    """
    return set(_async_openquatt_node(hass).values())


@callback
def async_discover_openquatt_entities(hass: HomeAssistant) -> dict[str, str]:
    """Zoek per rol de bijbehorende OpenQuatt-entity op via het entity-register.

    Werkt als ``async_discover_quatt_entities``, maar tegen de ESPHome-node die
    OpenQuatt draait. Geen OpenQuatt in huis, dan is het resultaat leeg — dat is
    geen fout.
    """
    node = _async_openquatt_node(hass)
    if not node:
        _LOGGER.debug(
            "OpenQuatt auto-detectie: geen ESPHome-node met '%s' gevonden",
            OPENQUATT_SIGNATURE_NAME,
        )
        return {}

    resolved: dict[str, str] = {}
    for role, names in OPENQUATT_NAMES.items():
        for name in names:
            if name in node:
                resolved[role] = node[name]
                break

    _LOGGER.debug(
        "OpenQuatt auto-detectie: %d van %d rollen gevonden — %s",
        len(resolved), len(OPENQUATT_NAMES), resolved,
    )
    return resolved


@callback
def async_entity_exists(hass: HomeAssistant, entity_id: str) -> bool:
    """Bestaat deze entity? Register én state machine, want beide kunnen leiden.

    Het register is bij het opstarten al gevuld terwijl de state machine dat nog
    niet hoeft te zijn (laadvolgorde van integraties). Andersom staan
    YAML-template-sensoren zonder ``unique_id`` juist niet in het register.
    """
    if not entity_id:
        return False
    if hass.states.get(entity_id) is not None:
        return True
    return er.async_get(hass).async_get(entity_id) is not None


@callback
def _first_configured(hass: HomeAssistant, configured) -> str:
    """Normaliseer een ingestelde waarde naar één entity-ID.

    De buitentemperatuur wordt als *lijst* van kandidaten ingesteld, de rest als
    losse string. ``async_resolve_entity`` kreeg daardoor soms een lijst binnen
    en liep stuk op ``.strip()``. Dat bleef lang onzichtbaar omdat de
    bronregistratie normaal al een waarde heeft en dit pad alleen wordt geraakt
    als terugval — precies tijdens een herstart of reload, wanneer de registratie
    nog leeg is en er dus het minst aan de hand mag zijn.

    Uit een lijst wint de eerste die bestaat; bestaat er geen, dan de eerste
    niet-lege, zodat de UI nog iets kan tonen.
    """
    if configured is None:
        return ""
    if isinstance(configured, str):
        return configured.strip()
    candidates = [str(c).strip() for c in configured if c and str(c).strip()]
    for candidate in candidates:
        if async_entity_exists(hass, candidate):
            return candidate
    return candidates[0] if candidates else ""


@callback
def async_resolve_entity(
    hass: HomeAssistant,
    config: dict,
    conf_key: str | None,
    role: str,
    *,
    discovered: dict[str, str] | None = None,
) -> str | None:
    """Bepaal welke entity-ID voor een rol gebruikt moet worden.

    Volgorde:
      1. Wat de gebruiker heeft ingesteld, mits die entity bestaat.
      2. Auto-detectie via het Quatt entity-register.
      3. Een bekende terugvalnaam die bestaat.
      4. De eerste terugvalnaam (zodat er iets te tonen valt in de UI).

    Stap 1 valt bewust door naar 2 als de ingestelde entity niet bestaat: dat
    repareert installaties die met verkeerde defaults zijn opgezet, zonder dat
    de gebruiker iets hoeft aan te passen.

    Staan er Quatt-entiteiten in ``config``, dan tellen voor stap 2 t/m 4
    alleen entiteiten van dezelfde CiC mee (zie ``async_config_quatt_hubs``).
    """
    hubs = async_config_quatt_hubs(hass, config)
    if hubs:
        # Een meegegeven ``discovered`` is niet op hub gefilterd.
        discovered = async_discover_quatt_entities(hass, hubs)
    elif discovered is None:
        discovered = async_discover_quatt_entities(hass)

    configured = _first_configured(hass, config.get(conf_key) if conf_key else None)
    if configured:
        if async_entity_exists(hass, configured):
            return configured
        detected = discovered.get(role)
        if detected:
            _LOGGER.warning(
                "Ingestelde entity '%s' (%s) bestaat niet; automatisch "
                "teruggevallen op '%s'. Pas de instelling aan om deze melding "
                "te laten verdwijnen.",
                configured,
                role,
                detected,
            )
            return detected

    if role in discovered:
        return discovered[role]

    fallbacks = FALLBACK_ENTITIES.get(role, ())
    for candidate in fallbacks:
        if async_entity_exists(hass, candidate) and _in_hubs(hass, candidate, hubs):
            return candidate

    return configured or next(
        (f for f in fallbacks if _in_hubs(hass, f, hubs)), None
    )


@callback
def async_entity_has_value(hass: HomeAssistant, entity_id: str) -> bool:
    """Geeft deze entity op dit moment een bruikbare waarde?

    Strenger dan ``async_entity_exists``: een entity die in het register staat
    maar ``unknown``/``unavailable`` teruggeeft telt hier niet mee. Nodig voor
    het schrijfpad, dat moet weten of de knop er ook echt is.
    """
    state = hass.states.get(entity_id)
    return state is not None and state.state not in ("unknown", "unavailable", "")


@callback
def async_resolve_setting_entity(
    hass: HomeAssistant,
    config: dict,
    conf_key: str | None,
    role: str,
    *,
    discovered: dict[str, str] | None = None,
    openquatt: dict[str, str] | None = None,
) -> str | None:
    """Bepaal naar wélke instelknop geschreven moet worden.

    De tegenhanger van ``async_resolve_entity``, en met een bewust omgekeerde
    voorkeur. Voor een *meting* gaat Quatt voor, zodat bestaande installaties
    hun vertrouwde bron houden (zie ``sources.async_resolve_candidates``). Voor
    een *instelknop* telt iets anders: wie gehoorzaamt de schrijfactie.

    In een Q-edition-opstelling regelt OpenQuatt de buitenunits en kijkt de CiC
    alleen mee via de compatibiliteitslaag. Die laag bevestigt CiC-schrijfacties
    wel, maar mapt ze nergens naartoe — ``oq_cic_compatibility.yaml``: "Known CiC
    writes are acknowledged but ignored". Naar de CiC schrijven is dan een stille
    no-op. OpenQuatt's eigen knop is het echte aangrijpingspunt: die begrenst de
    stooklijn, de OT-slave en de ketel-dispatch (``oq_thermal_limits.yaml``).

    Volgorde:
      1. Wat de gebruiker heeft ingesteld, mits die entity een waarde geeft.
      2. OpenQuatt, mits de node bereikbaar is en een waarde geeft.
      3. Auto-detectie via het Quatt entity-register.
      4. Een bekende terugvalnaam die bestaat.

    Staat OpenQuatt offline, dan valt stap 2 weg en wordt de CiC gewoon weer de
    bestemming — precies wat je wilt als de HCQ losgekoppeld is.
    """
    configured = (config.get(conf_key) or "").strip() if conf_key else ""
    if configured and async_entity_has_value(hass, configured):
        return configured

    if openquatt is None:
        openquatt = async_discover_openquatt_entities(hass)
    oq_entity = openquatt.get(role)
    if oq_entity and async_entity_has_value(hass, oq_entity):
        return oq_entity

    return async_resolve_entity(
        hass, config, conf_key, role, discovered=discovered
    )


@callback
def async_resolve_from_list(
    hass: HomeAssistant,
    candidates: list[str] | None,
    role: str,
    *,
    discovered: dict[str, str] | None = None,
) -> str | None:
    """Als ``async_resolve_entity``, maar voor een ingestelde lijst kandidaten.

    Gebruikt voor de buitentemperatuur, waar de gebruiker meerdere sensoren in
    voorkeursvolgorde opgeeft. De eerste die bestaat wint; bestaat er geen, dan
    valt het terug op auto-detectie.
    """
    for candidate in candidates or []:
        if candidate and async_entity_exists(hass, candidate):
            return candidate
    return async_resolve_entity(hass, {}, None, role, discovered=discovered)


@callback
def async_resolve_candidates(
    hass: HomeAssistant,
    configured: str | list[str] | None,
    role: str,
    *,
    discovered: dict[str, str] | None = None,
    openquatt: dict[str, str] | None = None,
    hubs: set[str] | None = None,
) -> list[str]:
    """Geef álle bruikbare entity-IDs voor een rol, in volgorde van voorkeur.

    Waar ``async_resolve_entity`` één winnaar kiest, levert dit de hele reeks op:
    eerst wat de gebruiker heeft ingesteld, dan de Quatt-detectie, dan de
    OpenQuatt-detectie, dan bekende terugvalnamen. Alleen entiteiten die
    daadwerkelijk bestaan komen erin, zonder dubbelen.

    Bedoeld voor de historische analyse, die een bronwissel midden in het
    venster moet kunnen overbruggen: de eerste bron blijft leidend, de volgende
    vullen alleen de gaten die de eerste laat vallen. Voor live sensoren blijft
    ``async_resolve_entity`` de juiste keuze — die hoort één bron te volgen.

    De Quatt-detectie staat bewust vóór OpenQuatt: bestaande installaties
    houden zo exact dezelfde primaire bron als voorheen.

    ``hubs`` — doorgaans ``async_config_quatt_hubs`` van de entry — houdt de
    gatenvullers bij de CiC van die entry. Zonder dat vulde de analyse van het
    ene huis haar gaten met metingen van het andere zodra een CiC even wegviel.
    Zonder ``hubs`` verankert de eerste ingestelde Quatt-entity. Wat expliciet
    is ingesteld telt altijd mee, ook van een andere CiC. Geef een
    ``discovered`` mee die met dezelfde ``hubs`` is opgehaald: een Quatt-entity
    van een andere CiC valt hier af, en wordt niet vervangen.
    """
    if openquatt is None:
        openquatt = async_discover_openquatt_entities(hass)

    if configured is None:
        configured_list: list[str] = []
    elif isinstance(configured, str):
        configured_list = [configured]
    else:
        configured_list = list(configured)

    if hubs is None:
        hubs = _async_anchor_hubs(hass, configured_list)
    if discovered is None:
        discovered = async_discover_quatt_entities(hass, hubs)
    explicit = {(e or "").strip() for e in configured_list}

    ordered = [
        *configured_list,
        discovered.get(role),
        openquatt.get(role),
        *FALLBACK_ENTITIES.get(role, ()),
    ]

    # Nooit de eigen uitgang terug inlezen: "(Selected)" met een externe
    # bronkeuze wordt de ruwe waarde, ook als de gebruiker "(Selected)" zelf
    # heeft ingesteld (zie ``async_openquatt_feedback_substitutes``).
    substitutes = async_openquatt_feedback_substitutes(hass)
    if substitutes:
        swapped = []
        for entity_id in ordered:
            key = (entity_id or "").strip()
            if key in substitutes:
                if substitutes[key]:
                    explicit.discard(key)
                    explicit.add(substitutes[key])
                swapped.append(substitutes[key])
            else:
                swapped.append(entity_id)
        ordered = swapped

    candidates: list[str] = []
    for entity_id in ordered:
        entity_id = (entity_id or "").strip()
        if not entity_id or entity_id in candidates:
            continue
        if not async_entity_exists(hass, entity_id):
            continue
        if entity_id in explicit or _in_hubs(hass, entity_id, hubs):
            candidates.append(entity_id)
    return candidates


@callback
def async_heat_demand_link(
    hass: HomeAssistant,
    demand_entity: str,
    *,
    openquatt: dict[str, str] | None = None,
) -> HeatDemandLink:
    """Stel vast of ``demand_entity`` nu de feedforward van Power House voedt.

    Drie schakels, elk op hun eigen manier op te zoeken:

    * de keuzeknop in de firmware — een ESPHome-entity, dus via de node op
      *naam* en niet op entity-ID (zie ``_async_openquatt_node``);
    * de proxy uit het HA-package — een template-sensor met een vaste
      unique-ID, die geen device en dus geen gebiedsprefix heeft;
    * de bronhelper, waarvan de entity-ID uit de YAML-sleutel volgt.

    Ontbreekt er een, dan is dat geen fout: de firmware valt stil en correct
    terug op haar eigen huismodel. Precies daarom is deze status het melden
    waard — een niet-aangekomen koppeling ziet er verder uit als een werkende.
    """
    registry = er.async_get(hass)

    proxy = registry.async_get_entity_id("sensor", "template", PROXY_UNIQUE_ID)
    if proxy is None and async_entity_exists(hass, PROXY_FALLBACK_ENTITY):
        proxy = PROXY_FALLBACK_ENTITY

    # ``openquatt`` mag worden meegegeven door een aanroeper die de detectie
    # toch al deed: die scant het hele entity-register, en deze status wordt
    # bij elke buitentemperatuur-update opnieuw opgebouwd.
    if openquatt is None:
        openquatt = async_discover_openquatt_entities(hass)
    select_entity = openquatt.get(ROLE_EXT_HEAT_DEMAND_SOURCE)

    def _state_of(entity_id: str | None) -> str | None:
        if not entity_id:
            return None
        state = hass.states.get(entity_id)
        if state is None or state.state in ("unknown", "unavailable", ""):
            return None
        return state.state

    firmware_source = _state_of(select_entity)
    firmware_feedforward = _state_of(openquatt.get(ROLE_PH_DEMAND_SOURCE))

    selector_state = hass.states.get(SOURCE_SELECTOR_ENTITY)

    return HeatDemandLink(
        demand_entity=demand_entity,
        select_entity=select_entity,
        firmware_source=firmware_source,
        firmware_feedforward=firmware_feedforward,
        proxy_entity=proxy,
        selector=selector_entity(selector_state.state if selector_state else None),
    )
