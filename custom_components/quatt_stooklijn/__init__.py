"""Quatt Stooklijn integration for Home Assistant."""

from __future__ import annotations

import logging

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.helpers.event import async_track_time_change

from .ch_max_water import ChMaxWaterController
from .supply_check import SupplySensorCheck
from .room_temperature import RoomTemperature, room_key
from .dashboard import DashboardManager
from .sources import ENTITY_PREFIX, MIRROR_SPECS, OVERVIEW_SLUG, SourceRegistry
from .const import (
    ANALYSIS_DAILY_HOUR,
    ANALYSIS_DAILY_MINUTE,
    CH_MAX_WATER_RESTORE_INTERVAL,
    CONF_CH_MAX_WATER_ENABLED,
    CONF_CH_MAX_WATER_LEGACY_ACK,
    ISSUE_CH_MAX_WATER_LEGACY,
    CONF_CH_MAX_WATER_ENTITY,
    CONF_CH_MAX_WATER_SOURCE,
    CONF_CH_MAX_WATER_HYSTERESIS,
    CONF_CH_MAX_WATER_INTERVAL,
    CONF_CH_MAX_WATER_MARGIN,
    CONF_CH_MAX_WATER_BOILER_ASSIST_K,
    CONF_SOUND_LEVEL_ENABLED,
    DEFAULT_CH_MAX_WATER_SOURCE,
    LEGACY_CH_MAX_WATER_SOURCE,
    DEFAULT_CH_MAX_WATER_HYSTERESIS,
    DEFAULT_CH_MAX_WATER_INTERVAL,
    DEFAULT_CH_MAX_WATER_MARGIN,
    DEFAULT_CH_MAX_WATER_BOILER_ASSIST_K,
    DOMAIN,
    SERVICE_CLEAR_DATA,
    SERVICE_RUN_ANALYSIS,
    SERVICE_UPDATE_DASHBOARD,
)
from .coordinator import (
    QuattStooklijnCoordinator,
    QuattStooklijnData,
)

_LOGGER = logging.getLogger(__name__)


@callback
def _async_pin_ch_max_water_source(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Houd een draaiende max. aanvoertemperatuur op de bron waarop hij stuurde.

    Sinds v0.10.7-beta.9 is de standaardbron "Buitentemperatuur + kamer"
    (``mpc``), was "Buitentemperatuur" (``stooklijn``). Een installatie die de
    knop aan heeft zonder opgeslagen bron, zou anders na de update stil op een
    andere bron gaan sturen. Vóór de update-listener aanroepen: zo volgt er
    geen herlaad.
    """
    merged = {**entry.data, **entry.options}
    if not merged.get(CONF_CH_MAX_WATER_ENABLED, False):
        return
    if CONF_CH_MAX_WATER_SOURCE in entry.data or CONF_CH_MAX_WATER_SOURCE in entry.options:
        return
    hass.config_entries.async_update_entry(
        entry,
        options={**entry.options, CONF_CH_MAX_WATER_SOURCE: LEGACY_CH_MAX_WATER_SOURCE},
    )
    _LOGGER.info(
        "Max. aanvoertemperatuur: bron vastgezet op '%s' (de standaard is veranderd)",
        LEGACY_CH_MAX_WATER_SOURCE,
    )


@callback
def _async_check_legacy_source(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Meld het als max. aanvoertemperatuur nog op *Buitentemperatuur* stuurt.

    Dat is de oude standaard, waar ``_async_pin_ch_max_water_source`` een
    installatie van vóór beta.9 stil op vastzette. Of de gebruiker hem bewust
    koos is niet meer te zien; de melding vraagt het één keer (``repairs``).
    Weg zodra de bron anders is, de knop uit staat, of "houden" gekozen is.
    """
    from homeassistant.helpers import issue_registry as ir

    merged = {**entry.data, **entry.options}
    issue_id = f"{ISSUE_CH_MAX_WATER_LEGACY}_{entry.entry_id}"
    if (
        merged.get(CONF_CH_MAX_WATER_ENABLED, False)
        and merged.get(CONF_CH_MAX_WATER_SOURCE, DEFAULT_CH_MAX_WATER_SOURCE)
        == LEGACY_CH_MAX_WATER_SOURCE
        and not merged.get(CONF_CH_MAX_WATER_LEGACY_ACK, False)
    ):
        ir.async_create_issue(
            hass,
            DOMAIN,
            issue_id,
            is_fixable=True,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_CH_MAX_WATER_LEGACY,
            data={"entry_id": entry.entry_id},
        )
    else:
        ir.async_delete_issue(hass, DOMAIN, issue_id)


async def _async_migrate_entity_ids(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Hernoem quatt_stooklijn_* entiteiten naar quatt_warmteanalyse_* (eenmalige migratie)."""
    from homeassistant.helpers import entity_registry as er

    registry = er.async_get(hass)
    entities = er.async_entries_for_config_entry(registry, entry.entry_id)

    migrated = 0
    for entity_entry in entities:
        old_id = entity_entry.entity_id
        if "quatt_stooklijn_" not in old_id:
            continue
        new_id = old_id.replace("quatt_stooklijn_", "quatt_warmteanalyse_")
        if registry.async_get(new_id) is not None:
            continue  # Nieuwe naam al in gebruik, sla over
        registry.async_update_entity(old_id, new_entity_id=new_id)
        migrated += 1
        _LOGGER.info("Entiteit gemigreerd: %s → %s", old_id, new_id)

    if migrated:
        _LOGGER.info("%d entiteit(en) hernoemd naar quatt_warmteanalyse_*", migrated)


async def _async_migrate_source_entity_ids(
    hass: HomeAssistant, entry: ConfigEntry
) -> None:
    """Herstel spiegel-entity-ID's die met een area-prefix zijn aangemaakt.

    In v0.8.8 kregen de spiegelsensoren hun entity-id van Home Assistant, en die
    bouwt hem op uit de area van het device. Bij een device in een area levert
    dat ``sensor.bijkeuken_quatt_warmteanalyse_aanvoertemperatuur`` op, terwijl
    het dashboard de schone id verwacht. Vanaf v0.8.9 wordt de id vastgepind;
    entiteiten die al met de prefix bestaan worden hier eenmalig hernoemd.

    Matcht op unique_id, niet op naam — dat is de enige stabiele sleutel.
    """
    from homeassistant.helpers import entity_registry as er

    registry = er.async_get(hass)

    wanted = {
        f"{entry.entry_id}_source_{spec.role}": f"sensor.{ENTITY_PREFIX}_{spec.slug}"
        for spec in MIRROR_SPECS
    }
    wanted[f"{entry.entry_id}_source_overview"] = (
        f"sensor.{ENTITY_PREFIX}_{OVERVIEW_SLUG}"
    )

    migrated = 0
    for reg_entry in er.async_entries_for_config_entry(registry, entry.entry_id):
        target = wanted.get(reg_entry.unique_id)
        if target is None or reg_entry.entity_id == target:
            continue
        if registry.async_get(target) is not None:
            _LOGGER.warning(
                "Kan %s niet hernoemen naar %s: die id is al in gebruik",
                reg_entry.entity_id, target,
            )
            continue
        registry.async_update_entity(reg_entry.entity_id, new_entity_id=target)
        migrated += 1
        _LOGGER.info("Bronsensor hernoemd: %s → %s", reg_entry.entity_id, target)

    if migrated:
        _LOGGER.info("%d bronsensor(en) teruggezet op hun vaste entity-id", migrated)


async def _async_setup_dashboard(hass: HomeAssistant) -> None:
    """Maak het meegeleverde dashboard aan, of werk het bij als dat veilig kan.

    De afweging zit in ``dashboard.py``; hier alleen de aanroep.
    """
    await DashboardManager(hass).async_setup()


# Unique-ID suffixen van entiteiten die alleen bestaan als sound_level_enabled=True.
#
# _gas_boiler_active staat hier bewust NIET meer bij: die binary_sensor wordt
# sinds v0.8.14 altijd aangemaakt. Stond hij er nog wel bij, dan verwijderde
# deze opruiming hem meteen na het laden van de platforms weer uit het
# register — stilletjes, want dat logt op INFO.
_SOUND_LEVEL_ENTITY_SUFFIXES = (
    "_sound_level_compensation",  # switch
    "_sound_level_sensor",        # sensor
)


async def _async_cleanup_sound_level_entities(
    hass: HomeAssistant, entry: ConfigEntry
) -> None:
    """Verwijder soundslider-entities uit de registry als de feature is uitgeschakeld."""
    from homeassistant.helpers import entity_registry as er

    registry = er.async_get(hass)
    entities = er.async_entries_for_config_entry(registry, entry.entry_id)

    for entity_entry in entities:
        uid = entity_entry.unique_id or ""
        if any(uid.endswith(suffix) for suffix in _SOUND_LEVEL_ENTITY_SUFFIXES):
            registry.async_remove(entity_entry.entity_id)
            _LOGGER.info(
                "Soundslider-entity verwijderd: %s", entity_entry.entity_id
            )

# Unique-ID suffixen van entiteiten die niet meer bestaan. Zonder opruiming
# blijven ze als 'restored / niet beschikbaar' in het register staan en in elke
# entiteitenkiezer opduiken.
#
# _heat_demand_shifted verdween met de herverdelingskaart: die sensor stond bij
# γ = 0 — de standaard, en de enige stand waarin hij ooit gedraaid heeft —
# byte-voor-byte gelijk aan `warmtevraag`, en er was niets aan gekoppeld dat het
# verschil kon gebruiken. De rekenmodule blijft staan voor als de herverdeling
# ooit écht gaat aansturen; zie analysis/demand_shift.py.
_VERWIJDERDE_ENTITY_SUFFIXES = (
    "_heat_demand_shifted",  # sensor, tot v0.9.13
)


async def _async_cleanup_removed_entities(
    hass: HomeAssistant, entry: ConfigEntry
) -> None:
    """Haal entiteiten die de integratie niet meer aanmaakt uit het register."""
    from homeassistant.helpers import entity_registry as er

    registry = er.async_get(hass)
    entities = er.async_entries_for_config_entry(registry, entry.entry_id)

    for entity_entry in entities:
        uid = entity_entry.unique_id or ""
        if any(uid.endswith(suffix) for suffix in _VERWIJDERDE_ENTITY_SUFFIXES):
            registry.async_remove(entity_entry.entity_id)
            _LOGGER.info(
                "Vervallen entity verwijderd: %s", entity_entry.entity_id
            )


PLATFORMS = ["binary_sensor", "sensor", "switch", "text"]


async def _async_update_options(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload integration when options change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Quatt Stooklijn from a config entry."""
    hass.data.setdefault(DOMAIN, {})

    _async_pin_ch_max_water_source(hass, entry)
    _async_check_legacy_source(hass, entry)
    merged_config = {**entry.data, **entry.options}
    coordinator = QuattStooklijnCoordinator(hass, merged_config)
    hass.data[DOMAIN][entry.entry_id] = coordinator

    # Bronregistratie moet klaarstaan vóór de platforms laden: de
    # spiegelsensoren halen hem daar op tijdens hun setup.
    source_registry = SourceRegistry(hass, merged_config)
    hass.data[DOMAIN][f"{entry.entry_id}_sources"] = source_registry
    entry.async_on_unload(source_registry.async_setup())

    # De kamertemperatuur op één plek: de thermostaat, begrensd op eventuele
    # extra kamersensoren (KAMERSENSOREN_PLAN.md). Na de bronregistratie, die
    # hij gebruikt om de thermostaat te vinden; vóór de platforms, die hem lezen.
    room = RoomTemperature(hass, entry.entry_id, merged_config)
    await room.async_load()
    hass.data[DOMAIN][room_key(entry.entry_id)] = room
    entry.async_on_unload(room.async_setup())

    # Altijd aan: meldt via Repairs een aanvoersensor die structureel naast de
    # wateruitgang van de warmtepomp ligt (zie supply_check.py).
    supply_check = SupplySensorCheck(hass, entry.entry_id, merged_config)
    await supply_check.async_load()
    hass.data[DOMAIN][f"{entry.entry_id}_supply_check"] = supply_check
    entry.async_on_unload(supply_check.async_setup())

    # Moet vóór het laden van de platforms: staat er nog een spiegelsensor met
    # een area-prefix in het register, dan pakt HA díé entity-id op basis van de
    # unique_id en negeert de vastgepinde id in de entiteit zelf.
    await _async_migrate_source_entity_ids(hass, entry)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    # Update coordinator config when user changes options
    entry.async_on_unload(entry.add_update_listener(_async_update_options))

    await _async_migrate_entity_ids(hass, entry)

    # Ruim soundslider-entities op als de feature is uitgeschakeld.
    if not merged_config.get(CONF_SOUND_LEVEL_ENABLED, False):
        await _async_cleanup_sound_level_entities(hass, entry)

    await _async_cleanup_removed_entities(hass, entry)

    await _async_setup_dashboard(hass)

    # Auto-run analysis on startup so dashboards are populated immediately
    async def _async_startup_analysis(_event=None) -> None:
        """Run analysis automatically after HA startup."""
        _LOGGER.info("Running automatic startup analysis")
        coordinator.data.analysis_status = "running"
        coordinator.async_set_updated_data(coordinator.data)
        try:
            await coordinator.async_refresh()
        except Exception:
            coordinator.data.analysis_status = "error"
            coordinator.async_set_updated_data(coordinator.data)
            _LOGGER.exception("Startup analysis failed")

    # Schedule after HA is fully started to avoid blocking boot
    from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
    if hass.is_running:
        # HA already running (e.g. integration reload), run immediately
        entry.async_create_background_task(
            hass, _async_startup_analysis(), "quatt_stooklijn_startup_analysis"
        )
    else:
        # HA still starting, wait for full startup
        _startup_fired = False

        async def _async_startup_analysis_once(_event=None) -> None:
            nonlocal _startup_fired
            _startup_fired = True
            await _async_startup_analysis(_event)

        cancel = hass.bus.async_listen_once(
            EVENT_HOMEASSISTANT_STARTED, _async_startup_analysis_once
        )

        def _cancel_if_pending() -> None:
            # Alleen annuleren als het event nog niet afgevuurd is.
            # Als het event al afgevuurd is, heeft async_listen_once de
            # listener al verwijderd — cancel() aanroepen zou dan een
            # ValueError + log-melding in HA's core triggeren.
            if not _startup_fired:
                cancel()

        entry.async_on_unload(_cancel_if_pending)

    # Elke ochtend opnieuw, zodat de capaciteitsgrens en de ankers de uren
    # van de afgelopen nacht meenemen (zie ANALYSIS_DAILY_HOUR).
    entry.async_on_unload(
        async_track_time_change(
            hass,
            coordinator.async_scheduled_refresh,
            hour=ANALYSIS_DAILY_HOUR,
            minute=ANALYSIS_DAILY_MINUTE,
            second=0,
        )
    )

    # chMaxWaterTemperatuur bijsturing (opt-in)
    if merged_config.get(CONF_CH_MAX_WATER_ENABLED, False):
        controller = ChMaxWaterController(
            hass=hass,
            # Bewust de ruwe instelling doorgeven, niet een hier al opgeloste
            # entity: de controller resolvet elke tick opnieuw, zodat de
            # schrijfactie meeverhuist als de regelaar wisselt. Leeg laten mag —
            # dan detecteert hij zelf (zie discovery.async_resolve_setting_entity).
            number_entity=merged_config.get(CONF_CH_MAX_WATER_ENTITY, ""),
            source=merged_config.get(CONF_CH_MAX_WATER_SOURCE, DEFAULT_CH_MAX_WATER_SOURCE),
            entry_id=entry.entry_id,
            hysteresis=merged_config.get(CONF_CH_MAX_WATER_HYSTERESIS, DEFAULT_CH_MAX_WATER_HYSTERESIS),
            interval_minutes=merged_config.get(CONF_CH_MAX_WATER_INTERVAL, DEFAULT_CH_MAX_WATER_INTERVAL),
            margin=merged_config.get(CONF_CH_MAX_WATER_MARGIN, DEFAULT_CH_MAX_WATER_MARGIN),
            anchor_config=merged_config,
            boiler_assist_k=merged_config.get(
                CONF_CH_MAX_WATER_BOILER_ASSIST_K, DEFAULT_CH_MAX_WATER_BOILER_ASSIST_K
            ),
        )
        hass.data[DOMAIN][f"{entry.entry_id}_ch_max_water"] = controller
        entry.async_on_unload(controller.async_setup())
    else:
        # Bijsturing uit: alleen een openstaand herstel afmaken (een knop die
        # bij het uitschakelen onbereikbaar was). Bewust níét in hass.data:
        # daar betekent de sleutel "wordt automatisch bijgestuurd".
        restorer = ChMaxWaterController(
            hass=hass,
            number_entity="",
            source=DEFAULT_CH_MAX_WATER_SOURCE,
            entry_id=entry.entry_id,
            hysteresis=DEFAULT_CH_MAX_WATER_HYSTERESIS,
            interval_minutes=CH_MAX_WATER_RESTORE_INTERVAL,
            restore_only=True,
        )
        entry.async_on_unload(restorer.async_setup())

    # Register service (once for the domain)
    if not hass.services.has_service(DOMAIN, SERVICE_RUN_ANALYSIS):

        async def handle_run_analysis(call: ServiceCall) -> None:
            """Handle the run_analysis service call."""
            # Run analysis for all configured entries
            for coord in hass.data[DOMAIN].values():
                if isinstance(coord, QuattStooklijnCoordinator):
                    _LOGGER.info("Triggering Quatt Stooklijn analysis")
                    # Set status to "running" and notify sensors immediately
                    coord.data.analysis_status = "running"
                    coord.async_set_updated_data(coord.data)
                    try:
                        await coord.async_refresh()
                    except Exception:
                        coord.data.analysis_status = "error"
                        coord.async_set_updated_data(coord.data)
                        raise

        hass.services.async_register(
            DOMAIN,
            SERVICE_RUN_ANALYSIS,
            handle_run_analysis,
            schema=vol.Schema({}),
        )

    if not hass.services.has_service(DOMAIN, SERVICE_CLEAR_DATA):

        async def handle_clear_data(call: ServiceCall) -> None:
            """Handle the clear_data service call."""
            for coord in hass.data[DOMAIN].values():
                if isinstance(coord, QuattStooklijnCoordinator):
                    _LOGGER.info("Clearing Quatt Stooklijn analysis data")
                    coord.data = QuattStooklijnData()
                    coord.async_set_updated_data(coord.data)

        hass.services.async_register(
            DOMAIN,
            SERVICE_CLEAR_DATA,
            handle_clear_data,
            schema=vol.Schema({}),
        )

    if not hass.services.has_service(DOMAIN, SERVICE_UPDATE_DASHBOARD):

        async def handle_update_dashboard(call: ServiceCall) -> None:
            """Zet het meegeleverde dashboard terug, ook over eigen aanpassingen heen."""
            await DashboardManager(hass).async_force_update()

        hass.services.async_register(
            DOMAIN,
            SERVICE_UPDATE_DASHBOARD,
            handle_update_dashboard,
            schema=vol.Schema({}),
        )

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id)
        hass.data[DOMAIN].pop(f"{entry.entry_id}_sources", None)
        hass.data[DOMAIN].pop(room_key(entry.entry_id), None)
        hass.data[DOMAIN].pop(f"{entry.entry_id}_supply_check", None)
        # Zonder deze twee bleef hass.data[DOMAIN] nooit leeg (de services
        # werden nooit afgemeld), en meldde de adviessensor na uitschakelen
        # nog "wordt automatisch bijgestuurd".
        hass.data[DOMAIN].pop(f"{entry.entry_id}_sound_level", None)
        hass.data[DOMAIN].pop(f"{entry.entry_id}_mpc_sensor", None)
        controller = hass.data[DOMAIN].pop(f"{entry.entry_id}_ch_max_water", None)
        if controller is not None:
            # Het plafond gaat terug naar de waarde van vóór de bijsturing,
            # ook bij een herlaad: de nieuwe controller schrijft daarna zelf.
            await controller.async_shutdown("bijsturing uitgeschakeld of herladen")

    # Remove service if no entries left
    if not hass.data[DOMAIN]:
        hass.services.async_remove(DOMAIN, SERVICE_RUN_ANALYSIS)
        hass.services.async_remove(DOMAIN, SERVICE_CLEAR_DATA)
        hass.services.async_remove(DOMAIN, SERVICE_UPDATE_DASHBOARD)

    return unload_ok


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Ruim op bij het verwijderen van de laatste config entry.

    Het dashboard wordt na verwijderen door de gebruiker niet opnieuw
    aangemaakt; dat onthouden we via de vingerafdruk. Wie de hele integratie
    verwijdert en opnieuw installeert, begint schoon en hoort het dashboard
    dan wél terug te krijgen. Tijdens deze aanroep staat de entry zelf nog in
    de lijst, vandaar het filter.
    """
    others = [
        e for e in hass.config_entries.async_entries(DOMAIN)
        if e.entry_id != entry.entry_id
    ]
    if not others:
        await DashboardManager(hass).async_forget()
