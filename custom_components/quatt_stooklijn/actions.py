"""Logboek van wat de integratie zelf naar de warmtepomp stuurt.

Elke schrijfactie naar een knop van de regelaar (max. aanvoertemperatuur,
geluidsniveau) en elke omschakeling die daartoe leidt (ketelhulp aan of uit,
eigen stand terug) gaat hier doorheen. Twee bestemmingen:

- een event ``quatt_stooklijn_action`` op de HA-bus. ``logbook.py`` maakt
  daar een regel van in het logboek van Home Assistant. De recorder bewaart
  het event, dus het staat er na een herstart nog. De regel hangt aan een
  eigen entiteit (``entity_id``: de max-watersensor of de
  geluidsschakelaar), niet aan de knop van de CiC: het logboek van een
  entiteit toont alleen events van de integratie waar die entiteit bij
  hoort (``async_determine_event_types``), dus aan de CiC-knop gehangen zou
  de regel daar nooit verschijnen. De knop staat in ``knop`` en in de tekst;
- een ringbuffer in ``hass.data[ACTIONS_DATA]`` voor de diagnostics-export.
  Bewust niet onder ``hass.data[DOMAIN]``: ``async_unload_entry`` meldt de
  services af zodra die leeg is, en een buffer die een herlaad overleeft
  zou dat tegenhouden.

Waarom: de ``_LOGGER.info``-regels die er al stonden, ziet een gebruiker met
het standaardlogniveau (warning) nooit. Tweakers 01-12-2026: het plafond
sprong 's nachts naar het eigen maximum, en van buitenaf was niet te zien
waarom (ketelhulp).

Bewust geen eigen logregel hier: de aanroeper logt al, met zijn eigen niveau.
"""

from __future__ import annotations

from collections import deque
import logging
from typing import Any

from homeassistant.core import HomeAssistant
import homeassistant.util.dt as dt_util

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

EVENT_ACTION = f"{DOMAIN}_action"

#: Zoveel acties houdt de export vast. Max-water schrijft hooguit elk interval,
#: het geluidsniveau elke vijf minuten; 200 is ruim een etmaal bij veel beweging.
MAX_ACTIONS = 200

# Soorten, ook als filter in de export en het logboek.
KIND_MAX_WATER = "max_aanvoertemperatuur"
KIND_SOUND = "geluidsniveau"
KIND_BOILER_ASSIST = "ketelhulp"
# Geen schrijfactie, maar wel wat Power House stuurt: het nulpunt van de
# gekoppelde warmtevraag wisselde van variant.
KIND_ZERO_POINT = "nulpunt_warmtevraag"


ACTIONS_DATA = f"{DOMAIN}_actions"


def actions_key(entry_id: str | None) -> str:
    return entry_id or "default"


def log_action(
    hass: HomeAssistant,
    entry_id: str | None,
    kind: str,
    message: str,
    entity_id: str | None = None,
    **data: Any,
) -> None:
    """Leg één actie vast: event op de bus plus de ringbuffer.

    Faalt nooit naar de aanroeper: een logboek dat stuk is mag een
    schrijfactie of herstel niet tegenhouden.
    """
    record: dict[str, Any] = {
        "tijd": dt_util.now().isoformat(),
        "soort": kind,
        "bericht": message,
    }
    if entity_id:
        record["entity_id"] = entity_id
    record.update({k: v for k, v in data.items() if v is not None})
    try:
        domain_data = hass.data.setdefault(ACTIONS_DATA, {})
        buffer = domain_data.get(actions_key(entry_id))
        if not isinstance(buffer, deque):
            buffer = deque(maxlen=MAX_ACTIONS)
            domain_data[actions_key(entry_id)] = buffer
        buffer.append(record)
    except Exception:  # noqa: BLE001
        _LOGGER.debug("Actielog: ringbuffer niet bijgewerkt", exc_info=True)
    try:
        # ``entity_id`` in de eventdata koppelt de regel aan onze eigen
        # entiteit; zie de moduletekst waarom niet aan de knop.
        hass.bus.async_fire(EVENT_ACTION, {"entry_id": entry_id, **record})
    except Exception:  # noqa: BLE001
        _LOGGER.debug("Actielog: event niet verstuurd", exc_info=True)


def recent_actions(hass: HomeAssistant, entry_id: str | None) -> list[dict[str, Any]]:
    """De acties van deze sessie, oudste eerst (voor de export)."""
    buffer = hass.data.get(ACTIONS_DATA, {}).get(actions_key(entry_id))
    return list(buffer) if isinstance(buffer, deque) else []
