"""Diagnostics-export: "Diagnostische gegevens downloaden" op de integratiepagina.

Tweakers 30-11-2026: een gebruiker vroeg om één bestand met de belangrijkste
entiteiten en instellingen, om te delen als er iets niet klopt. HA heeft
daar een standaard voor; dit is die.

Wat erin staat, en waarom:

- **config**: data en opties van de entry. Zonder die opties is een
  afwijking niet na te spelen (marge, bron, drempels, nachtvenster).
- **acties**: wat de integratie deze sessie naar de warmtepomp stuurde, met
  de reden (``actions.py``). Na een herstart leeg; het HA-logboek heeft ze nog.
- **bronnen**: welke entiteit per rol levert, met de huidige waarde. De
  helft van de meldingen tot nu toe was een bron die niet de verwachte was.
- **knoppen**: de stand van de knoppen die we schrijven (max.
  aanvoertemperatuur, geluidsniveau-selects) met min/max/stap, plus wat de
  controller zelf bijhoudt (laatst geschreven, bewaarde eigen waarde,
  ketelhulp).
- **entiteiten**: state en attributen van alle entiteiten van deze entry.
  Daarin staan het advies, de modelparameters en de analyse al.
- **meetlogboek**: de vijfminutenmonsters van de laatste ``LOG_HOURS`` uur
  (aanvoer, retour, debiet, vermogen, plafond, standen van de knoppen).
  Daarmee is na te gaan wat een regelkring deed, niet alleen wat hij nu doet.

Elk onderdeel apart afgevangen: een fout in één ervan mag de rest van de
export niet kosten.
"""

from __future__ import annotations

from collections.abc import Callable
import time
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .actions import recent_actions
from .const import DOMAIN

#: Zoveel uur van het meetlogboek: twee nachten en een dag, ~600 rijen.
LOG_HOURS = 48

#: Locatie hoort niet in een bestand dat op een forum belandt.
TO_REDACT = {"latitude", "longitude", "lat", "lon", "location"}


def _section(build: Callable[[], Any]) -> Any:
    try:
        return build()
    except Exception as exc:  # noqa: BLE001
        return {"fout": f"{type(exc).__name__}: {exc}"}


def _state(hass: HomeAssistant, entity_id: str | None, attributes: bool = True) -> dict | None:
    if not entity_id:
        return None
    state = hass.states.get(entity_id)
    if state is None:
        return {"entity_id": entity_id, "state": None}
    changed = getattr(state, "last_changed", None)
    updated = getattr(state, "last_updated", None)
    out: dict[str, Any] = {
        "entity_id": entity_id,
        "state": state.state,
        "last_changed": changed.isoformat() if changed else None,
        "last_updated": updated.isoformat() if updated else None,
    }
    if attributes:
        out["attributes"] = dict(state.attributes or {})
    return out


def _knob_attrs(hass: HomeAssistant, entity_id: str | None) -> dict | None:
    """Een knop: waarde plus de grenzen die de schrijfactie begrenzen."""
    info = _state(hass, entity_id, attributes=False)
    state = hass.states.get(entity_id) if entity_id else None
    if info is not None and state is not None:
        attrs = state.attributes or {}
        for key in ("min", "max", "step", "unit_of_measurement", "options"):
            if key in attrs:
                info[key] = attrs[key]
    return info


def _sources(hass: HomeAssistant, entry_id: str) -> dict:
    registry = hass.data.get(DOMAIN, {}).get(f"{entry_id}_sources")
    if registry is None:
        return {}
    out = {}
    for role, info in registry.summary().items():
        row = dict(info)
        active = registry.active_entity(role)
        state = hass.states.get(active) if active else None
        row["waarde"] = state.state if state is not None else None
        row["eenheid"] = (state.attributes or {}).get("unit_of_measurement") if state else None
        out[role] = row
    return out


def _max_water(hass: HomeAssistant, entry_id: str) -> dict | None:
    ctrl = hass.data.get(DOMAIN, {}).get(f"{entry_id}_ch_max_water")
    if ctrl is None:
        return None
    blocked = ctrl.boiler_assist_blocked_until
    since = ctrl.boiler_assist_since
    return {
        "bron": ctrl._source,
        "marge": ctrl.margin,
        "hysterese": ctrl._hysteresis,
        "interval_min": int(ctrl._interval.total_seconds() // 60),
        "ingestelde_knop": ctrl._configured_entity or None,
        "knop": _knob_attrs(hass, ctrl.target_entity or ctrl._resolve_number_entity()),
        "laatst_geschreven": ctrl.last_written,
        "laatst_geschreven_om": ctrl.last_written_at.isoformat() if ctrl.last_written_at else None,
        "laatste_doel": ctrl._last_target,
        "eigen_waarden": ctrl._saved,
        "alleen_herstel": ctrl._restore_only,
        "ketelhulp": {
            "drempel_k": ctrl.boiler_assist_k,
            "actief": ctrl.boiler_assist_active,
            "sinds": since.isoformat() if since else None,
            "tekort_k": ctrl.last_deficit,
            "kamer_tijdens": ctrl._assist_rooms,
            "geblokkeerd_tot": blocked.isoformat() if blocked else None,
        },
    }


def _sound(hass: HomeAssistant, entry_id: str, config: dict) -> dict | None:
    from homeassistant.helpers import entity_registry as er

    switch_id = er.async_get(hass).async_get_entity_id(
        "switch", DOMAIN, f"{entry_id}_sound_level_compensation"
    )
    if switch_id is None:
        return None
    switch = _state(hass, switch_id)
    selects = {}
    from .discovery import ROLE_SOUND_DAY, ROLE_SOUND_NIGHT
    from .sources import async_source_entity

    for name, role in (("dag", ROLE_SOUND_DAY), ("nacht", ROLE_SOUND_NIGHT)):
        selects[name] = _knob_attrs(hass, async_source_entity(hass, entry_id, role, config=config))
    return {"schakelaar": switch, "selects": selects}


def _entities(hass: HomeAssistant, entry_id: str) -> dict:
    from homeassistant.helpers import entity_registry as er

    registry = er.async_get(hass)
    out = {}
    for reg in er.async_entries_for_config_entry(registry, entry_id):
        info = _state(hass, reg.entity_id) or {}
        if getattr(reg, "disabled_by", None) is not None:
            info["uitgeschakeld"] = str(reg.disabled_by)
        out[reg.entity_id] = info
    return out


def _log(hass: HomeAssistant, entry_id: str) -> dict | None:
    from .highres_log import COLUMNS

    mpc = hass.data.get(DOMAIN, {}).get(f"{entry_id}_mpc_sensor")
    if mpc is None:
        return None
    rows = mpc.highres_rows(since=time.time() - LOG_HOURS * 3600)
    return {"kolommen": list(COLUMNS), "uren": LOG_HOURS, "rijen": rows}


def _models(hass: HomeAssistant, entry_id: str) -> dict | None:
    mpc = hass.data.get(DOMAIN, {}).get(f"{entry_id}_mpc_sensor")
    if mpc is None:
        return None
    bias = getattr(mpc, "balance_bias", None)
    return {
        "1r1c": mpc.thermal_params,
        "balance_bias": bias.state() if bias is not None else None,
    }


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """De export voor één config entry."""
    from homeassistant.components.diagnostics import async_redact_data
    from homeassistant.const import __version__ as ha_version
    from homeassistant.loader import async_get_integration

    integration = await async_get_integration(hass, DOMAIN)
    entry_id = entry.entry_id
    data = {
        "integratie": {
            "versie": str(integration.version),
            "home_assistant": ha_version,
        },
        "config": {"data": dict(entry.data), "options": dict(entry.options)},
        "acties": _section(lambda: recent_actions(hass, entry_id)),
        "bronnen": _section(lambda: _sources(hass, entry_id)),
        "knoppen": {
            "max_aanvoertemperatuur": _section(lambda: _max_water(hass, entry_id)),
            "geluidsniveau": _section(lambda: _sound(hass, entry_id, {**entry.data, **entry.options})),
        },
        "modellen": _section(lambda: _models(hass, entry_id)),
        "entiteiten": _section(lambda: _entities(hass, entry_id)),
        "meetlogboek": _section(lambda: _log(hass, entry_id)),
    }
    return async_redact_data(data, TO_REDACT)
