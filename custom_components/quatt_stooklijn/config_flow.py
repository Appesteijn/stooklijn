"""Config flow for Quatt Stooklijn integration."""

from __future__ import annotations

from datetime import date
import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .const import (
    CONF_CH_MAX_WATER_LEGACY_ACK,
    CONF_BOILER_EFFICIENCY,
    CONF_BOILER_HEAT_ENTITY,
    CONF_CONTROL_SETPOINT_ENTITY,
    CONF_COMPRESSOR_2_ENTITY,
    CONF_COMPRESSOR_ENTITY,
    CONF_COP_ENTITY,
    CONF_ELECTRIC_ENERGY_ENTITY,
    CONF_FLOW_ENTITY,
    CONF_GAS_ENABLED,
    CONF_GAS_ENTITY,
    CONF_GAS_CALORIFIC_VALUE,
    CONF_GAS_END_DATE,
    CONF_GAS_START_DATE,
    CONF_HEAT_ENERGY_ENTITY,
    CONF_HOT_WATER_TEMP_THRESHOLD,
    CONF_INDOOR_TEMP_ENTITY,
    CONF_INDOOR_TEMP_REFERENCES,
    CONF_CH_MAX_WATER_ENABLED,
    CONF_CH_MAX_WATER_ENTITY,
    CONF_CH_MAX_WATER_SOURCE,
    CONF_CH_MAX_WATER_HYSTERESIS,
    CONF_CH_MAX_WATER_INTERVAL,
    CONF_CH_MAX_WATER_MARGIN,
    CONF_CH_MAX_WATER_BOILER_ASSIST_K,
    CONF_COMFORT_FLOOR_TEMP,
    CONF_PV_POWER_ENTITY,
    CONF_OUTDOOR_HUMIDITY_ENTITY,
    CONF_THROTTLE_ENTITY,
    CONF_PRICE_MODE,
    CONF_PRICE_NORMAL,
    CONF_PRICE_DAL,
    CONF_DAL_START_HOUR,
    CONF_DAL_END_HOUR,
    CONF_DAL_WEEKEND,
    CONF_PRICE_ENTITY,
    DEFAULT_PRICE_MODE,
    DEFAULT_PRICE_NORMAL,
    DEFAULT_PRICE_DAL,
    DEFAULT_DAL_START_HOUR,
    DEFAULT_DAL_END_HOUR,
    DEFAULT_DAL_WEEKEND,
    PRICE_MODE_DYNAMIC,
    PRICE_MODE_OFF,
    PRICE_MODES,
    CONF_PERFORMANCE_BASELINE_DATE,
    CONF_POWER_INPUT_ENTITY,
    CONF_SOUND_LEVEL_ENABLED,
    CONF_SOUND_LEVEL_MAX_DAY,
    CONF_SOUND_LEVEL_MAX_NIGHT,
    CONF_SOUND_LEVEL_SOURCE,
    CONF_SOUND_NIGHT_START_HOUR,
    CONF_SOUND_NIGHT_END_HOUR,
    CONF_POWER_ENTITY,
    CONF_MIN_MODULATION,
    CONF_QUATT_CLOUD_ENABLED,
    CONF_QUATT_START_DATE,
    CONF_RETURN_TEMP_ENTITY,
    CONF_ROOM_SETPOINT_ENTITY,
    CONF_ROOM_SETPOINT_FALLBACK,
    CONF_CIC_RATED_POWER,
    CONF_CIC_ZERO_POWER_TEMP,
    CIC_RATED_POWER_MAX,
    CIC_RATED_POWER_MIN,
    MIN_MODULATION_MAX,
    MIN_MODULATION_MIN,
    MIN_MODULATION_WATTS,
    CIC_ZERO_POWER_TEMP_MAX,
    CIC_ZERO_POWER_TEMP_MIN,
    CONF_SUPPLY_TEMP_ENTITY,
    CONF_TEMP_ENTITIES,
    CONF_WEATHER_ENTITY,
    DEFAULT_BOILER_EFFICIENCY,
    DEFAULT_CH_MAX_WATER_SOURCE,
    DEFAULT_CH_MAX_WATER_HYSTERESIS,
    DEFAULT_CH_MAX_WATER_INTERVAL,
    DEFAULT_CH_MAX_WATER_MARGIN,
    CH_MAX_WATER_MARGIN_MAX,
    CH_MAX_WATER_BOILER_ASSIST_MAX_K,
    DEFAULT_CH_MAX_WATER_BOILER_ASSIST_K,
    DEFAULT_COMFORT_FLOOR_TEMP,
    DEFAULT_THROTTLE_ENTITY,
    DEFAULT_GAS_CALORIFIC_VALUE,
    DEFAULT_QUATT_CLOUD_ENABLED,
    DEFAULT_ROOM_SETPOINT,
    DEFAULT_HOT_WATER_TEMP_THRESHOLD,
    DEFAULT_SOUND_LEVEL_MAX,
    DEFAULT_SOUND_LEVEL_SOURCE,
    DEFAULT_SOUND_NIGHT_START_HOUR,
    DEFAULT_SOUND_NIGHT_END_HOUR,
    DEFAULT_WEATHER_ENTITY,
    DOMAIN,
    ROOM_SETPOINT_MAX,
    ROOM_SETPOINT_MIN,
    SOUND_LEVEL_OPTIONS,
)
from .discovery import (
    ROLE_BOILER_HEAT,
    ROLE_CONTROL_SETPOINT,
    ROLE_COMPRESSOR,
    ROLE_COMPRESSOR_2,
    ROLE_COP,
    ROLE_FLOW_RATE,
    ROLE_INDOOR_TEMP,
    ROLE_OUTDOOR_TEMP,
    ROLE_POWER_INPUT,
    ROLE_RETURN_TEMP,
    ROLE_ROOM_SETPOINT,
    ROLE_SUPPLY_TEMP,
    ROLE_TOTAL_POWER,
    async_config_quatt_hubs,
    async_discover_quatt_entities,
    async_entity_exists,
)
from .helpers import is_energy_unit
from .advice_sources import ADVICE_SOURCE_OPTIONS
from .sources import async_source_entity


# Kamertemperatuur en kamersetpoint mogen ook van een thermostaat komen die
# alleen als climate-entiteit in HA staat (Honeywell/Resideo, Tado, Nest, ...).
# Alleen lezen: het setpoint blijft van de thermostaat.
ROOM_SOURCE_DOMAINS = ["sensor", "climate"]


def _entity(
    domain: str | list[str], *, multiple: bool = False, device_class: str | None = None,
) -> EntitySelector:
    """Entity-kiezer in plaats van een vrij tekstveld.

    Entity-IDs verschillen per Quatt-installatie (zie discovery.py), dus laten
    typen leidt tot stille misconfiguratie: een niet-bestaande naam werd zonder
    foutmelding geaccepteerd. ``device_class`` beperkt de lijst; een eerder
    gekozen sensor van een andere klasse blijft geldig bij opslaan.
    """
    if device_class:
        return EntitySelector(EntitySelectorConfig(
            domain=domain, multiple=multiple, device_class=device_class))
    return EntitySelector(EntitySelectorConfig(domain=domain, multiple=multiple))


def _advice_source() -> SelectSelector:
    """Keuze welk model een knop aanstuurt, met leesbare labels.

    De waarden ("stooklijn", "mpc") blijven ongewijzigd zodat bestaande
    instellingen blijven werken; de labels komen uit de vertaling
    (selector.advice_source). Dezelfde lijst voor elke knop die de Quatt
    beïnvloedt — zie advice_sources.
    """
    return SelectSelector(
        SelectSelectorConfig(
            options=ADVICE_SOURCE_OPTIONS,
            translation_key="advice_source",
            mode=SelectSelectorMode.LIST,
        )
    )


# Indeling van het optieformulier: sectie → velden, in deze volgorde. Eén plek,
# zodat tonen (gegroepeerd) en opslaan (plat, zoals het altijd was) niet uit
# elkaar kunnen lopen. Een veld dat hier ontbreekt, valt in de laatste sectie;
# een test bewaakt dat elk veld er precies één keer in staat.
#
# De warmtevraag naar OpenQuatt Power House staat er bewust niet in: die stel
# je in OpenQuatt in (bronhelper), niet hier. De omschrijving van het formulier
# zegt dat.
OPTION_SECTIONS: dict[str, tuple[str, ...]] = {
    "huis": (
        CONF_ROOM_SETPOINT_FALLBACK,
        CONF_COMFORT_FLOOR_TEMP,
        CONF_CIC_ZERO_POWER_TEMP,
        CONF_CIC_RATED_POWER,
    ),
    "max_aanvoertemperatuur": (
        CONF_CH_MAX_WATER_ENABLED,
        CONF_CH_MAX_WATER_SOURCE,
        CONF_CH_MAX_WATER_MARGIN,
        CONF_CH_MAX_WATER_BOILER_ASSIST_K,
        CONF_CH_MAX_WATER_ENTITY,
        CONF_CH_MAX_WATER_HYSTERESIS,
        CONF_CH_MAX_WATER_INTERVAL,
    ),
    "soundslider": (
        CONF_SOUND_LEVEL_ENABLED,
        CONF_SOUND_LEVEL_SOURCE,
        CONF_SOUND_LEVEL_MAX_DAY,
        CONF_SOUND_LEVEL_MAX_NIGHT,
        CONF_SOUND_NIGHT_START_HOUR,
        CONF_SOUND_NIGHT_END_HOUR,
    ),
    "prijsverschuiving": (
        CONF_PRICE_MODE,
        CONF_PRICE_ENTITY,
        CONF_PRICE_NORMAL,
        CONF_PRICE_DAL,
        CONF_DAL_START_HOUR,
        CONF_DAL_END_HOUR,
        CONF_DAL_WEEKEND,
    ),
    # Tot v0.10.7-beta.16 alleen bij het toevoegen in te stellen; corrigeren
    # betekende de integratie opnieuw toevoegen (GitHub #3).
    "gas": (
        CONF_GAS_ENABLED,
        CONF_GAS_ENTITY,
        CONF_GAS_START_DATE,
        CONF_GAS_END_DATE,
        CONF_GAS_CALORIFIC_VALUE,
        CONF_BOILER_EFFICIENCY,
        CONF_HOT_WATER_TEMP_THRESHOLD,
    ),
    "analyse": (
        CONF_QUATT_START_DATE,
        CONF_PERFORMANCE_BASELINE_DATE,
        CONF_QUATT_CLOUD_ENABLED,
        CONF_MIN_MODULATION,
        CONF_THROTTLE_ENTITY,
    ),
    "metingen": (
        CONF_TEMP_ENTITIES,
        CONF_POWER_ENTITY,
        CONF_POWER_INPUT_ENTITY,
        CONF_HEAT_ENERGY_ENTITY,
        CONF_ELECTRIC_ENERGY_ENTITY,
        CONF_FLOW_ENTITY,
        CONF_SUPPLY_TEMP_ENTITY,
        CONF_RETURN_TEMP_ENTITY,
        CONF_BOILER_HEAT_ENTITY,
        CONF_INDOOR_TEMP_ENTITY,
        CONF_INDOOR_TEMP_REFERENCES,
        CONF_ROOM_SETPOINT_ENTITY,
        CONF_CONTROL_SETPOINT_ENTITY,
        CONF_COP_ENTITY,
        CONF_COMPRESSOR_ENTITY,
        CONF_COMPRESSOR_2_ENTITY,
        CONF_WEATHER_ENTITY,
        CONF_PV_POWER_ENTITY,
        CONF_OUTDOOR_HUMIDITY_ENTITY,
    ),
}


def _gas_errors(values: dict) -> str | None:
    """Foutsleutel voor de gasvelden, of None. Zelfde regels bij toevoegen en in de opties."""
    if not values.get(CONF_GAS_ENABLED):
        return None
    if not values.get(CONF_GAS_ENTITY):
        return "gas_entity_required"
    try:
        start = date.fromisoformat(str(values.get(CONF_GAS_START_DATE) or "").strip())
        end = date.fromisoformat(str(values.get(CONF_GAS_END_DATE) or "").strip())
    except ValueError:
        return "invalid_date_format"
    if start >= end:
        return "invalid_date_range"
    return None


def _power_errors(hass, values: dict) -> str | None:
    """Een kWh-teller in een vermogensveld werd stil als W gelezen."""
    for key in (CONF_POWER_ENTITY, CONF_POWER_INPUT_ENTITY, CONF_BOILER_HEAT_ENTITY):
        state = hass.states.get(values[key]) if values.get(key) else None
        attrs = getattr(state, "attributes", None) or {}
        if is_energy_unit(str(attrs.get("unit_of_measurement") or "")):
            return "energy_in_power_field"
    return None


def _field_name(marker) -> str:
    """De sleutel achter een vol.Optional/vol.Required (of al een string)."""
    return getattr(marker, "schema", marker)


def _sectioned(fields: dict, collapsed: dict[str, bool]) -> dict:
    """Zet een plat veldenschema om in secties volgens ``OPTION_SECTIONS``."""
    by_name = {_field_name(m): (m, v) for m, v in fields.items()}
    placed: set[str] = set()
    out: dict = {}
    names = list(OPTION_SECTIONS)
    for name in names:
        keys = list(OPTION_SECTIONS[name])
        if name == names[-1]:
            # Vangnet: een nieuw veld dat niemand indeelde, valt hier en niet weg.
            keys += [k for k in by_name if k not in placed and k not in keys]
        inner = {by_name[k][0]: by_name[k][1] for k in keys if k in by_name}
        placed.update(keys)
        out[vol.Required(name)] = section(
            vol.Schema(inner), {"collapsed": collapsed.get(name, False)}
        )
    return out


def _flatten_sections(user_input: dict | None) -> dict:
    """Invoer van het formulier terug naar de platte vorm waarin hij bewaard wordt.

    Platte sleutels gaan ongewijzigd mee, zodat ook een aanroep zonder secties
    (tests, oude clients) werkt.
    """
    flat: dict = {}
    for key, value in (user_input or {}).items():
        if key in OPTION_SECTIONS and isinstance(value, dict):
            flat.update(value)
        else:
            flat[key] = value
    return flat


def _prefill(key: str, value):
    """Optioneel veld met een voorgestelde waarde (leeg blijven mag).

    Wordt het veld leeggelaten, dan bepaalt de auto-detectie tijdens runtime de
    entity — dat is robuuster dan een default vastleggen die later kan wijzigen.
    """
    if value in (None, "", []):
        return vol.Optional(key)
    return vol.Optional(key, description={"suggested_value": value})


class QuattStooklijnConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Quatt Stooklijn."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._data: dict = {}

    async def async_step_user(self, user_input=None):
        """Step 1: Quatt heat pump configuration."""
        errors = {}

        if user_input is not None:
            # Validate dates
            try:
                date.fromisoformat(user_input[CONF_QUATT_START_DATE])
            except ValueError:
                errors["base"] = "invalid_date_format"
            power_error = _power_errors(self.hass, user_input)
            if power_error:
                errors["base"] = power_error

            if not errors:
                temp_entities = user_input.get(CONF_TEMP_ENTITIES) or []
                if isinstance(temp_entities, str):
                    # Terugvalpad voor YAML-import: komma-gescheiden string.
                    temp_entities = [e.strip() for e in temp_entities.split(",") if e.strip()]
                self._data = {
                    CONF_QUATT_START_DATE: user_input[CONF_QUATT_START_DATE],
                    CONF_TEMP_ENTITIES: temp_entities,
                    CONF_POWER_ENTITY: user_input.get(CONF_POWER_ENTITY, ""),
                    CONF_HEAT_ENERGY_ENTITY: user_input.get(CONF_HEAT_ENERGY_ENTITY, ""),
                    CONF_ELECTRIC_ENERGY_ENTITY: user_input.get(
                        CONF_ELECTRIC_ENERGY_ENTITY, ""
                    ),
                }
                return await self.async_step_gas()

        detected = async_discover_quatt_entities(self.hass)
        outdoor = detected.get(ROLE_OUTDOOR_TEMP)

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_QUATT_START_DATE): str,
                    _prefill(CONF_TEMP_ENTITIES, [outdoor] if outdoor else []): _entity(
                        "sensor", multiple=True
                    ),
                    _prefill(CONF_POWER_ENTITY, detected.get(ROLE_TOTAL_POWER)): _entity(
                        "sensor"
                    ),
                    # Alleen voor een warmtepomp zonder vermogenssensor.
                    vol.Optional(CONF_HEAT_ENERGY_ENTITY): _entity(
                        "sensor", device_class="energy"
                    ),
                    vol.Optional(CONF_ELECTRIC_ENERGY_ENTITY): _entity(
                        "sensor", device_class="energy"
                    ),
                }
            ),
            errors=errors,
        )

    async def async_step_gas(self, user_input=None):
        """Step 2: Gas analysis configuration (optional)."""
        errors = {}

        if user_input is not None:
            gas_enabled = user_input.get(CONF_GAS_ENABLED, False)
            self._data[CONF_GAS_ENABLED] = gas_enabled

            if gas_enabled:
                gas_entity = user_input.get(CONF_GAS_ENTITY, "")
                gas_start = str(user_input.get(CONF_GAS_START_DATE, "")).strip()
                gas_end = str(user_input.get(CONF_GAS_END_DATE, "")).strip()
                error = _gas_errors(user_input)
                if error:
                    errors["base"] = error

                if not errors:
                    self._data[CONF_GAS_ENTITY] = gas_entity
                    self._data[CONF_GAS_START_DATE] = gas_start
                    self._data[CONF_GAS_END_DATE] = gas_end
                    self._data[CONF_GAS_CALORIFIC_VALUE] = user_input.get(
                        CONF_GAS_CALORIFIC_VALUE, DEFAULT_GAS_CALORIFIC_VALUE
                    )
                    self._data[CONF_BOILER_EFFICIENCY] = user_input.get(
                        CONF_BOILER_EFFICIENCY, DEFAULT_BOILER_EFFICIENCY
                    )
                    self._data[CONF_HOT_WATER_TEMP_THRESHOLD] = user_input.get(
                        CONF_HOT_WATER_TEMP_THRESHOLD,
                        DEFAULT_HOT_WATER_TEMP_THRESHOLD,
                    )
                    return await self.async_step_options()
            else:
                return await self.async_step_options()

        return self.async_show_form(
            step_id="gas",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_GAS_ENABLED, default=False): bool,
                    vol.Optional(CONF_GAS_ENTITY): _entity("sensor"),
                    vol.Optional(CONF_GAS_START_DATE): str,
                    vol.Optional(CONF_GAS_END_DATE): str,
                    vol.Optional(
                        CONF_GAS_CALORIFIC_VALUE,
                        default=DEFAULT_GAS_CALORIFIC_VALUE,
                    ): vol.Coerce(float),
                    vol.Optional(
                        CONF_BOILER_EFFICIENCY,
                        default=DEFAULT_BOILER_EFFICIENCY,
                    ): vol.Coerce(float),
                    vol.Optional(
                        CONF_HOT_WATER_TEMP_THRESHOLD,
                        default=DEFAULT_HOT_WATER_TEMP_THRESHOLD,
                    ): vol.Coerce(float),
                }
            ),
            errors=errors,
        )

    async def async_step_options(self, user_input=None):
        """Step 3: Optional settings for stooklijn comparison."""
        if user_input is not None:
            # Alles overnemen wat in deze stap is ingevuld. Eerder werden alleen
            # de geluidsinstellingen bewaard en verdwenen de entity-velden.
            self._data.update(user_input)
            self._data.setdefault(CONF_SOUND_LEVEL_ENABLED, False)
            self._data.setdefault(CONF_SOUND_LEVEL_SOURCE, DEFAULT_SOUND_LEVEL_SOURCE)
            self._data.setdefault(CONF_SOUND_LEVEL_MAX_DAY, DEFAULT_SOUND_LEVEL_MAX)
            self._data.setdefault(CONF_SOUND_LEVEL_MAX_NIGHT, DEFAULT_SOUND_LEVEL_MAX)
            self._data.setdefault(
                CONF_SOUND_NIGHT_START_HOUR, DEFAULT_SOUND_NIGHT_START_HOUR
            )
            self._data.setdefault(
                CONF_SOUND_NIGHT_END_HOUR, DEFAULT_SOUND_NIGHT_END_HOUR
            )

            return self.async_create_entry(
                title="Quatt Warmteanalyse",
                data=self._data,
            )

        return self.async_show_form(
            step_id="options",
            # De metingen uit de eerste stap verankeren de entry al aan haar
            # CiC; zonder dat stelt de detectie hier sensoren van een andere
            # installatie voor.
            data_schema=self._options_schema(
                async_discover_quatt_entities(
                    self.hass, async_config_quatt_hubs(self.hass, self._data)
                )
            ),
        )

    @staticmethod
    def _options_schema(detected: dict[str, str]):
        """Return schema for options step, voorgevuld met auto-detectie."""
        return vol.Schema(
            {
                _prefill(CONF_FLOW_ENTITY, detected.get(ROLE_FLOW_RATE)): _entity("sensor"),
                _prefill(CONF_RETURN_TEMP_ENTITY, detected.get(ROLE_RETURN_TEMP)): _entity(
                    "sensor"
                ),
                # Aanvoertemperatuur: vergelijkingsbasis voor het stooklijn- en
                # MPC-advies. Stond eerder hardcoded en was dus onbereikbaar voor
                # installaties met een andere Quatt-naamgeving.
                _prefill(CONF_SUPPLY_TEMP_ENTITY, detected.get(ROLE_SUPPLY_TEMP)): _entity(
                    "sensor"
                ),
                # --- MPC / zonnewinst ---
                # Weersverwachting-entiteit voor het MPC forecast-venster.
                # Standaard weather.home (Open-Meteo via HA weather integratie).
                _prefill(CONF_WEATHER_ENTITY, DEFAULT_WEATHER_ENTITY): _entity("weather"),
                # Kamertemperatuur voor RC-model kalibratie (solar gain learning).
                # Gebruik bij voorkeur een sensor dicht bij een groot zuidraam:
                # die reageert het snelst op zon en geeft het scherpste leersignaal.
                # Elke kamerthermometer werkt; hoe dichter bij de zon, hoe beter.
                # Ook een thermostaat als climate-entiteit (Honeywell, Tado, ...):
                # dan telt het attribuut current_temperature.
                _prefill(CONF_INDOOR_TEMP_ENTITY, detected.get(ROLE_INDOOR_TEMP)): _entity(
                    ROOM_SOURCE_DOMAINS
                ),
                # --- Geluidsniveau compensatie ---
                # Schakel in om de warmtepomp actief bij te sturen via
                # select.cic_day_max_sound_level en select.cic_night_max_sound_level.
                vol.Optional(
                    CONF_SOUND_LEVEL_ENABLED,
                    default=False,
                ): bool,
                # Welk advies de compensatie volgt (advice_sources).
                vol.Optional(
                    CONF_SOUND_LEVEL_SOURCE,
                    default=DEFAULT_SOUND_LEVEL_SOURCE,
                ): _advice_source(),
                # Maximaal geluidsniveau dat de compensatie mag instellen.
                # Voorkomt dat de HP te hard gaat draaien (bijv. 's nachts).
                vol.Optional(
                    CONF_SOUND_LEVEL_MAX_DAY,
                    default=DEFAULT_SOUND_LEVEL_MAX,
                ): vol.In(SOUND_LEVEL_OPTIONS),
                vol.Optional(
                    CONF_SOUND_LEVEL_MAX_NIGHT,
                    default=DEFAULT_SOUND_LEVEL_MAX,
                ): vol.In(SOUND_LEVEL_OPTIONS),
                # Nachtvenster — HA-lokale tijd (CET/CEST), onafhankelijk van Quatt-sensoren.
                # Vul het uur in waarop de nacht begint resp. eindigt (0–23).
                vol.Optional(
                    CONF_SOUND_NIGHT_START_HOUR,
                    default=DEFAULT_SOUND_NIGHT_START_HOUR,
                ): vol.All(vol.Coerce(int), vol.Range(min=0, max=23)),
                vol.Optional(
                    CONF_SOUND_NIGHT_END_HOUR,
                    default=DEFAULT_SOUND_NIGHT_END_HOUR,
                ): vol.All(vol.Coerce(int), vol.Range(min=0, max=23)),
            }
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        """Get the options flow."""
        return QuattStooklijnOptionsFlow(config_entry)


class QuattStooklijnOptionsFlow(config_entries.OptionsFlow):
    """Handle options flow for reconfiguration."""

    def __init__(self, config_entry) -> None:
        """Initialize options flow."""
        self._config_entry = config_entry

    async def async_step_init(self, user_input=None):
        """Manage the options."""
        errors: dict[str, str] = {}
        if user_input is not None:
            result = _flatten_sections(user_input)
            # Een onleesbare wijzigingsdatum zou de norm-bevriezing stilzwijgend
            # uitzetten en het rendementsgetal onverklaarbaar laten verspringen.
            # Hier melden is de enige plek waar dat nog opvalt.
            baseline = str(result.get(CONF_PERFORMANCE_BASELINE_DATE) or "").strip()
            if baseline:
                try:
                    date.fromisoformat(baseline)
                except ValueError:
                    # "base": een fout op een veld binnen een sectie wordt niet
                    # overal bij dat veld getoond; bovenaan het formulier wel.
                    errors["base"] = "invalid_date_format"
            # Dynamisch zonder prijssensor zou een sensor opleveren die nooit
            # iets meet, zonder dat ergens te zien is waarom.
            if result.get(CONF_PRICE_MODE) == PRICE_MODE_DYNAMIC and not result.get(
                CONF_PRICE_ENTITY
            ):
                errors["base"] = "price_entity_required"
            gas_error = _gas_errors(result)
            if gas_error:
                errors["base"] = gas_error
            power_error = _power_errors(self.hass, result)
            if power_error:
                errors["base"] = power_error
            if not errors:
                # Leeg expliciet bewaren: wat bij het toevoegen is gekozen staat
                # in entry.data en kwam anders na het wissen gewoon terug.
                for key in (CONF_HEAT_ENERGY_ENTITY, CONF_ELECTRIC_ENERGY_ENTITY):
                    result[key] = result.get(key) or ""
                result[CONF_PERFORMANCE_BASELINE_DATE] = baseline
                # Staat niet in het formulier: zonder dit kwam de melding over
                # de oude bron na elke keer opslaan terug (repairs).
                if self._config_entry.options.get(CONF_CH_MAX_WATER_LEGACY_ACK):
                    result[CONF_CH_MAX_WATER_LEGACY_ACK] = True
                for key in (CONF_GAS_START_DATE, CONF_GAS_END_DATE):
                    if key in result:
                        result[key] = str(result[key] or "").strip()
                return self.async_create_entry(title="", data=result)

        # Bij een fout het formulier terugtonen zoals de gebruiker het invulde,
        # niet zoals het opgeslagen staat — anders is elke andere wijziging weg.
        data = {**self._config_entry.data, **self._config_entry.options}
        if user_input is not None:
            data = {**data, **_flatten_sections(user_input)}
        # Auto-detectie levert de voorgestelde waarde als er nog niets is
        # ingesteld — of als de ingestelde entity niet (meer) bestaat. Alleen
        # van de CiC waar deze entry al naar wijst: met twee installaties in
        # één HA stelt het formulier anders sensoren van het andere huis voor.
        detected = async_discover_quatt_entities(
            self.hass, async_config_quatt_hubs(self.hass, data)
        )

        def _existing(value):
            """Alleen entiteiten die bestaan, anders niets.

            De resolver geeft als laatste redmiddel een terugvalnaam terug, ook
            als die niet bestaat (stap 4 in ``async_resolve_entity``). In het
            formulier werd dat een "onbekende entiteit", en wie opsloeg legde die
            dode naam vast. Een leeg veld zegt eerlijk dat er niets gevonden is.
            """
            if isinstance(value, list):
                kept = [v for v in value if async_entity_exists(self.hass, v)]
                return kept or None
            return value if value and async_entity_exists(self.hass, value) else None

        def _current(key: str, role: str | None = None, fallback=None):
            # Een ingestelde entity die niet (meer) bestaat valt door naar de
            # detectie, net als in de resolver zelf.
            value = _existing(data.get(key))
            if value:
                return value
            # Wat er nú levert gaat voor op wat de Quatt-detectie zou kiezen.
            # Staat een Quatt-sensor op 'unknown', dan is de bronregistratie al
            # doorgeschoven naar OpenQuatt; dán is díe entity het eerlijke
            # voorstel. Zonder deze stap stelt het formulier een dode sensor
            # voor en lijkt het alsof die in gebruik is.
            if role:
                active = _existing(async_source_entity(
                    self.hass, self._config_entry.entry_id, role
                ))
                if active:
                    return active
            if role and role in detected:
                return detected[role]
            return fallback

        fields = {
                    vol.Required(
                        CONF_QUATT_START_DATE,
                        default=data.get(CONF_QUATT_START_DATE, ""),
                    ): str,
                    _prefill(
                        CONF_TEMP_ENTITIES,
                        data.get(CONF_TEMP_ENTITIES)
                        or ([detected[ROLE_OUTDOOR_TEMP]] if ROLE_OUTDOOR_TEMP in detected else []),
                    ): _entity("sensor", multiple=True),
                    _prefill(
                        CONF_POWER_ENTITY, _current(CONF_POWER_ENTITY, ROLE_TOTAL_POWER)
                    ): _entity("sensor"),
                    _prefill(
                        CONF_FLOW_ENTITY, _current(CONF_FLOW_ENTITY, ROLE_FLOW_RATE)
                    ): _entity("sensor"),
                    _prefill(
                        CONF_RETURN_TEMP_ENTITY,
                        _current(CONF_RETURN_TEMP_ENTITY, ROLE_RETURN_TEMP),
                    ): _entity("sensor"),
                    _prefill(
                        CONF_SUPPLY_TEMP_ENTITY,
                        _current(CONF_SUPPLY_TEMP_ENTITY, ROLE_SUPPLY_TEMP),
                    ): _entity("sensor"),
                    # Bronnen voor de recorder-statistieken (COP, gasketel-aandeel).
                    _prefill(
                        CONF_POWER_INPUT_ENTITY,
                        _current(CONF_POWER_INPUT_ENTITY, ROLE_POWER_INPUT),
                    ): _entity("sensor"),
                    _prefill(
                        CONF_HEAT_ENERGY_ENTITY,
                        _existing(data.get(CONF_HEAT_ENERGY_ENTITY)),
                    ): _entity("sensor", device_class="energy"),
                    _prefill(
                        CONF_ELECTRIC_ENERGY_ENTITY,
                        _existing(data.get(CONF_ELECTRIC_ENERGY_ENTITY)),
                    ): _entity("sensor", device_class="energy"),
                    _prefill(
                        CONF_BOILER_HEAT_ENTITY,
                        _current(CONF_BOILER_HEAT_ENTITY, ROLE_BOILER_HEAT),
                    ): _entity("sensor"),
                    _prefill(
                        CONF_WEATHER_ENTITY,
                        _current(CONF_WEATHER_ENTITY, fallback=_existing(DEFAULT_WEATHER_ENTITY)),
                    ): _entity("weather"),
                    _prefill(
                        CONF_INDOOR_TEMP_ENTITY,
                        _current(CONF_INDOOR_TEMP_ENTITY, ROLE_INDOOR_TEMP),
                    ): _entity(ROOM_SOURCE_DOMAINS),
                    # Extra kamersensoren: begrenzen de thermostaat naar beneden
                    # als de zon erop valt (KAMERSENSOREN_PLAN.md). Leeg = uit.
                    _prefill(
                        CONF_INDOOR_TEMP_REFERENCES,
                        _existing(data.get(CONF_INDOOR_TEMP_REFERENCES)),
                    ): _entity("sensor", multiple=True, device_class="temperature"),
                    # De resterende gespiegelde metingen. Ze zijn zelden nodig
                    # — auto-detectie vindt ze — maar zonder keuze kan de vaste
                    # volgorde (Quatt vóór OpenQuatt) niet overruled worden.
                    _prefill(
                        CONF_CONTROL_SETPOINT_ENTITY,
                        _current(CONF_CONTROL_SETPOINT_ENTITY, ROLE_CONTROL_SETPOINT),
                    ): _entity("sensor"),
                    _prefill(
                        CONF_ROOM_SETPOINT_ENTITY,
                        _current(CONF_ROOM_SETPOINT_ENTITY, ROLE_ROOM_SETPOINT),
                    ): _entity(ROOM_SOURCE_DOMAINS),
                    # Waar het MPC-advies naartoe rekent als de thermostaat geen
                    # setpoint levert — geen OpenTherm-koppeling, of de bron staat
                    # even op unavailable. Levert hij er wél een, dan doet dit veld
                    # niets: de thermostaat wint altijd.
                    vol.Optional(
                        CONF_ROOM_SETPOINT_FALLBACK,
                        default=data.get(
                            CONF_ROOM_SETPOINT_FALLBACK, DEFAULT_ROOM_SETPOINT
                        ),
                    ): vol.All(
                        vol.Coerce(float),
                        vol.Range(min=ROOM_SETPOINT_MIN, max=ROOM_SETPOINT_MAX),
                    ),
                    # Wat de installateur in de CiC zette. Niet uit te lezen,
                    # dus alleen in te vullen; leeg = onbekend en dan toont het
                    # advies alleen de aanbevolen waarde. Geen default: een
                    # verzonnen "huidige" waarde is precies wat v0.10.4 eruit haalde.
                    _prefill(
                        CONF_CIC_ZERO_POWER_TEMP, data.get(CONF_CIC_ZERO_POWER_TEMP)
                    ): vol.All(
                        vol.Coerce(float),
                        vol.Range(
                            min=CIC_ZERO_POWER_TEMP_MIN, max=CIC_ZERO_POWER_TEMP_MAX
                        ),
                    ),
                    _prefill(
                        CONF_CIC_RATED_POWER, data.get(CONF_CIC_RATED_POWER)
                    ): vol.All(
                        vol.Coerce(int),
                        vol.Range(min=CIC_RATED_POWER_MIN, max=CIC_RATED_POWER_MAX),
                    ),
                    _prefill(
                        CONF_COP_ENTITY, _current(CONF_COP_ENTITY, ROLE_COP)
                    ): _entity("sensor"),
                    # Compressorfrequentie: hieruit worden de starts geteld.
                    # Twee velden, want een duo verdeelt het werk over beide units
                    # en die starten onafhankelijk — zie ROLE_COMPRESSOR. Op een solo
                    # blijft het tweede veld leeg.
                    _prefill(
                        CONF_COMPRESSOR_ENTITY,
                        _current(CONF_COMPRESSOR_ENTITY, ROLE_COMPRESSOR),
                    ): _entity("sensor"),
                    _prefill(
                        CONF_COMPRESSOR_2_ENTITY,
                        _current(CONF_COMPRESSOR_2_ENTITY, ROLE_COMPRESSOR_2),
                    ): _entity("sensor"),
                    # Gasvergelijking: de periode vóór de warmtepomp.
                    vol.Optional(
                        CONF_GAS_ENABLED, default=data.get(CONF_GAS_ENABLED, False)
                    ): bool,
                    _prefill(
                        CONF_GAS_ENTITY, _existing(data.get(CONF_GAS_ENTITY))
                    ): _entity("sensor"),
                    vol.Optional(
                        CONF_GAS_START_DATE, default=data.get(CONF_GAS_START_DATE) or ""
                    ): str,
                    vol.Optional(
                        CONF_GAS_END_DATE, default=data.get(CONF_GAS_END_DATE) or ""
                    ): str,
                    vol.Optional(
                        CONF_GAS_CALORIFIC_VALUE,
                        default=data.get(CONF_GAS_CALORIFIC_VALUE, DEFAULT_GAS_CALORIFIC_VALUE),
                    ): vol.Coerce(float),
                    vol.Optional(
                        CONF_BOILER_EFFICIENCY,
                        default=data.get(CONF_BOILER_EFFICIENCY, DEFAULT_BOILER_EFFICIENCY),
                    ): vol.Coerce(float),
                    vol.Optional(
                        CONF_HOT_WATER_TEMP_THRESHOLD,
                        default=data.get(
                            CONF_HOT_WATER_TEMP_THRESHOLD, DEFAULT_HOT_WATER_TEMP_THRESHOLD
                        ),
                    ): vol.Coerce(float),
                    # Uit = draaien op recorder + eigen stores. De opgebouwde
                    # insights-cache blijft meedoen, hij groeit alleen niet meer.
                    # De datum waarop je iets aan de regeling veranderde.
                    # De rendementsmaat bevriest zijn norm dan op alles ervóór
                    # en toetst alle dagen erna daaraan. Leeg = de grens schuift
                    # mee met de laatste 30 stookdagen.
                    vol.Optional(
                        CONF_PERFORMANCE_BASELINE_DATE,
                        default=data.get(CONF_PERFORMANCE_BASELINE_DATE, ""),
                    ): str,
                    vol.Optional(
                        CONF_QUATT_CLOUD_ENABLED,
                        default=data.get(
                            CONF_QUATT_CLOUD_ENABLED, DEFAULT_QUATT_CLOUD_ENABLED
                        ),
                    ): bool,
                    # Laagste warmteafgifte van de warmtepomp. Een Quatt doet
                    # 2000 W; een ander merk kan lager of hoger moduleren.
                    vol.Optional(
                        CONF_MIN_MODULATION,
                        default=data.get(CONF_MIN_MODULATION, MIN_MODULATION_WATTS),
                    ): vol.All(
                        vol.Coerce(int),
                        vol.Range(min=MIN_MODULATION_MIN, max=MIN_MODULATION_MAX),
                    ),
                    vol.Optional(
                        CONF_SOUND_LEVEL_ENABLED,
                        default=data.get(CONF_SOUND_LEVEL_ENABLED, False),
                    ): bool,
                    vol.Optional(
                        CONF_SOUND_LEVEL_SOURCE,
                        default=data.get(CONF_SOUND_LEVEL_SOURCE, DEFAULT_SOUND_LEVEL_SOURCE),
                    ): _advice_source(),
                    vol.Optional(
                        CONF_SOUND_LEVEL_MAX_DAY,
                        default=data.get(CONF_SOUND_LEVEL_MAX_DAY, DEFAULT_SOUND_LEVEL_MAX),
                    ): vol.In(SOUND_LEVEL_OPTIONS),
                    vol.Optional(
                        CONF_SOUND_LEVEL_MAX_NIGHT,
                        default=data.get(CONF_SOUND_LEVEL_MAX_NIGHT, DEFAULT_SOUND_LEVEL_MAX),
                    ): vol.In(SOUND_LEVEL_OPTIONS),
                    vol.Optional(
                        CONF_SOUND_NIGHT_START_HOUR,
                        default=data.get(CONF_SOUND_NIGHT_START_HOUR, DEFAULT_SOUND_NIGHT_START_HOUR),
                    ): vol.All(vol.Coerce(int), vol.Range(min=0, max=23)),
                    vol.Optional(
                        CONF_SOUND_NIGHT_END_HOUR,
                        default=data.get(CONF_SOUND_NIGHT_END_HOUR, DEFAULT_SOUND_NIGHT_END_HOUR),
                    ): vol.All(vol.Coerce(int), vol.Range(min=0, max=23)),
                    # chMaxWaterTemperatuur bijsturing
                    vol.Optional(
                        CONF_CH_MAX_WATER_ENABLED,
                        default=data.get(CONF_CH_MAX_WATER_ENABLED, False),
                    ): bool,
                    # Alleen wat expliciet is ingesteld. Een voorstel uit de
                    # detectie is hier de CiC-knop (meetvolgorde: Quatt vóór
                    # OpenQuatt), en wie opslaat pint die vast. Met OpenQuatt
                    # erbij is schrijven naar de CiC een stille no-op (zie
                    # async_resolve_setting_entity). Leeg = de controller kiest
                    # elke tik zelf, met OpenQuatt voorop.
                    _prefill(
                        CONF_CH_MAX_WATER_ENTITY,
                        _existing(data.get(CONF_CH_MAX_WATER_ENTITY)),
                    ): _entity("number"),
                    vol.Optional(
                        CONF_CH_MAX_WATER_SOURCE,
                        default=data.get(CONF_CH_MAX_WATER_SOURCE, DEFAULT_CH_MAX_WATER_SOURCE),
                    ): _advice_source(),
                    # Graden bovenop het advies. Het advies is wat het huis
                    # nodig heeft; een plafond precies daarop knijpt de
                    # regelaar, die al vóór het plafond terugmoduleert.
                    vol.Optional(
                        CONF_CH_MAX_WATER_MARGIN,
                        default=data.get(CONF_CH_MAX_WATER_MARGIN, DEFAULT_CH_MAX_WATER_MARGIN),
                    ): vol.All(vol.Coerce(float), vol.Range(min=0.0, max=CH_MAX_WATER_MARGIN_MAX)),
                    # Hybride: eigen maximum terug bij een aanhoudend tekort, zodat
                    # de CiC de ketel laat bijspringen. 0 = uit (standaard):
                    # sneller warm tegen gas is een keuze van de gebruiker.
                    vol.Optional(
                        CONF_CH_MAX_WATER_BOILER_ASSIST_K,
                        default=data.get(
                            CONF_CH_MAX_WATER_BOILER_ASSIST_K, DEFAULT_CH_MAX_WATER_BOILER_ASSIST_K
                        ),
                    ): vol.All(vol.Coerce(float), vol.Range(min=0.0, max=CH_MAX_WATER_BOILER_ASSIST_MAX_K)),
                    vol.Optional(
                        CONF_CH_MAX_WATER_HYSTERESIS,
                        default=data.get(CONF_CH_MAX_WATER_HYSTERESIS, DEFAULT_CH_MAX_WATER_HYSTERESIS),
                    ): vol.All(vol.Coerce(float), vol.Range(min=0.5, max=5.0)),
                    vol.Optional(
                        CONF_CH_MAX_WATER_INTERVAL,
                        default=data.get(CONF_CH_MAX_WATER_INTERVAL, DEFAULT_CH_MAX_WATER_INTERVAL),
                    ): vol.All(vol.Coerce(int), vol.Range(min=5, max=120)),
                    # --- Brug naar externe sturing ---
                    # Comfort-vloer: laagste acceptabele binnentemperatuur. De
                    # coast-time sensor berekent hoe lang het huis met WP uit kan
                    # uitlopen op zijn thermische massa vóór deze grens (incl. zon).
                    vol.Optional(
                        CONF_COMFORT_FLOOR_TEMP,
                        default=data.get(CONF_COMFORT_FLOOR_TEMP, DEFAULT_COMFORT_FLOOR_TEMP),
                    ): vol.All(vol.Coerce(float), vol.Range(min=10.0, max=22.0)),
                    # Een PV-installatie meet de zon lokaal (zonuren per
                    # kamersensor, toets van de zonverwachting); zonder blijft
                    # alles op Open-Meteo. De richting van de panelen wordt geleerd.
                    _prefill(
                        CONF_PV_POWER_ENTITY, _existing(data.get(CONF_PV_POWER_ENTITY))
                    # Alleen vermogen: een energiesensor (kWh) werd als W gelezen
                    # (Tweakers 22-11-2026). Wordt toch een energiesensor
                    # ingesteld, dan negeert de integratie hem (_is_energy_unit).
                    ): _entity("sensor", device_class="power"),
                    # Luchtvochtigheid buiten, voor de ontdooiteller. Leeg = het
                    # attribuut humidity van de weer-entity.
                    _prefill(
                        CONF_OUTDOOR_HUMIDITY_ENTITY,
                        _existing(data.get(CONF_OUTDOOR_HUMIDITY_ENTITY)),
                    ): _entity("sensor", device_class="humidity"),
                    # Optioneel: entity die aangeeft dat een externe regelaar de
                    # WP knijpt (cap < 20) — tariefsturing, dynamisch contract, eigen
                    # script. Die periodes worden uitgesloten van de COP- en
                    # warmteverlies-analyse. Leeg = uit (geen filtering).
                    _prefill(
                        CONF_THROTTLE_ENTITY,
                        data.get(CONF_THROTTLE_ENTITY, DEFAULT_THROTTLE_ENTITY),
                    ): _entity(["sensor", "input_number", "number"]),
                    # --- Prijsverschuiving (schaduwmeting, stuurt niets) ---
                    # Wat had het opgeleverd om de warmtevraag naar goedkope
                    # uren te schuiven? Uit = geen sensor.
                    vol.Optional(
                        CONF_PRICE_MODE,
                        default=data.get(CONF_PRICE_MODE, DEFAULT_PRICE_MODE),
                    ): vol.In(PRICE_MODES),
                    vol.Optional(
                        CONF_PRICE_NORMAL,
                        default=data.get(CONF_PRICE_NORMAL, DEFAULT_PRICE_NORMAL),
                    ): vol.All(vol.Coerce(float), vol.Range(min=0.0, max=2.0)),
                    vol.Optional(
                        CONF_PRICE_DAL,
                        default=data.get(CONF_PRICE_DAL, DEFAULT_PRICE_DAL),
                    ): vol.All(vol.Coerce(float), vol.Range(min=0.0, max=2.0)),
                    vol.Optional(
                        CONF_DAL_START_HOUR,
                        default=data.get(CONF_DAL_START_HOUR, DEFAULT_DAL_START_HOUR),
                    ): vol.All(vol.Coerce(int), vol.Range(min=0, max=23)),
                    vol.Optional(
                        CONF_DAL_END_HOUR,
                        default=data.get(CONF_DAL_END_HOUR, DEFAULT_DAL_END_HOUR),
                    ): vol.All(vol.Coerce(int), vol.Range(min=0, max=23)),
                    vol.Optional(
                        CONF_DAL_WEEKEND,
                        default=data.get(CONF_DAL_WEEKEND, DEFAULT_DAL_WEEKEND),
                    ): bool,
                    _prefill(
                        CONF_PRICE_ENTITY, data.get(CONF_PRICE_ENTITY, "")
                    ): _entity("sensor"),
        }
        # Een knop die uit staat klapt in; aan staat hij open. Metingen en
        # analyse zijn zelden nodig: de auto-detectie vindt de metingen.
        collapsed = {
            "huis": False,
            "max_aanvoertemperatuur": not data.get(CONF_CH_MAX_WATER_ENABLED, False),
            "soundslider": not data.get(CONF_SOUND_LEVEL_ENABLED, False),
            "prijsverschuiving": data.get(CONF_PRICE_MODE, DEFAULT_PRICE_MODE) == PRICE_MODE_OFF,
            "gas": not data.get(CONF_GAS_ENABLED, False),
            "analyse": True,
            "metingen": True,
        }
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(_sectioned(fields, collapsed)),
            errors=errors,
        )
