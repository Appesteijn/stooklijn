"""Regels in het logboek van Home Assistant voor de acties van de integratie.

Zie ``actions.py``. Met ``entity_id`` in het event staat de regel ook in het
logboek van die eigen entiteit (max-watersensor, geluidsschakelaar).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant, callback

if TYPE_CHECKING:
    from homeassistant.core import Event

from .actions import EVENT_ACTION
from .const import DOMAIN

# De sleutels van een logboekregel. Dezelfde waarden als LOGBOOK_ENTRY_NAME,
# LOGBOOK_ENTRY_MESSAGE en LOGBOOK_ENTRY_ENTITY_ID uit
# homeassistant.components.logbook; als tekst, zodat dit bestand zonder die
# import te laden en te testen is.
_NAME = "name"
_MESSAGE = "message"
_ENTITY_ID = "entity_id"

LOGBOOK_NAME = "Quatt Warmteanalyse"


def describe_action(event: Event) -> dict[str, Any]:
    data = event.data or {}
    entry: dict[str, Any] = {
        _NAME: LOGBOOK_NAME,
        _MESSAGE: str(data.get("bericht") or data.get("soort") or "actie"),
    }
    if data.get("entity_id"):
        entry[_ENTITY_ID] = data["entity_id"]
    return entry


@callback
def async_describe_events(
    hass: HomeAssistant,
    async_describe_event: Callable[[str, str, Callable[[Event], dict[str, Any]]], None],
) -> None:
    """Meld het actie-event aan bij het logboek."""
    async_describe_event(DOMAIN, EVENT_ACTION, describe_action)
