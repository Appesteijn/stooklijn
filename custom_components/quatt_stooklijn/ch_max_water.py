"""Periodieke bijsturing van de max-aanvoertemperatuur op stooklijn of MPC.

Schrijft maximaal één keer per interval naar de number-entity van de regelaar
die op dat moment daadwerkelijk stuurt — de Quatt CiC, of OpenQuatt als die de
buitenunits regelt. Welke dat is bepaalt `async_resolve_setting_entity`; zie
daar waarom een schrijfactie naar de verkeerde van de twee stil verdampt.

Geschreven wordt het advies plus `margin`. Het advies is de aanvoer die het huis
nodig heeft; een plafond precies daarop laat de regelaar geen ruimte, want die
moduleert al terug vóór het plafond, en een tekort inhalen kan dan niet.

Schrijft alleen als het plafond meer dan `hysteresis` graden afwijkt van de
laatst geschreven waarde.

Welk advies (instelbaar via config): de gedeelde bronnenlijst uit
advice_sources — "stooklijn" (alleen buitentemperatuur) of "mpc" (met
kamercorrectie). Dezelfde keuze bestaat voor de geluidsniveaucompensatie.

Herstel (sinds v0.10.7-beta.7). Vóór de eerste schrijfactie naar een knop wordt
zijn waarde bewaard, per knop en over herstarts heen. Die waarde gaat terug
bij uitschakelen of herladen, bij het stoppen van Home Assistant, als het
advies langer dan ``CH_MAX_WATER_ADVICE_TIMEOUT`` wegblijft, als de warmtevraag
Power House rechtstreeks gaat aansturen, en voor de oude knop als de
bestemming wisselt. Daarvóór bleef het laatste plafond in al die gevallen
staan: een plafond van 30 °C uit zacht weer bleef de vorst in staan als de
adviessensor wegviel. Terug naar de eigen waarde, niet naar het maximum van de
knop: in de Quatt-app stelt de gebruiker zelf een maximum in, en dat moet
blijven gelden. Heeft iemand de knop intussen zelf verzet, dan blijft die
waarde staan.

Ketel laten bijspringen (opt-in, sinds 29-11-2026). Bij een hybride is het
plafond ook een gasrem: de CiC laat de ketel pas bijspringen als de aanvoer ver
genoeg onder de max. aanvoertemperatuur blijft. Wie dat wil, stelt een drempel
in: ligt de kamer al ``CH_MAX_WATER_BOILER_ASSIST_AFTER_S`` meer dan die
drempel onder het setpoint, dan krijgt de knop zijn eigen waarde terug. Zo tot
het tekort onder de helft van de drempel zakt, en minstens
``CH_MAX_WATER_BOILER_ASSIST_MIN_S``. Bewust op gemeten kamer en setpoint, niet
op de geschatte capaciteit (vriescurve): die is wat de pomp ooit leverde, en
bij een hybride leert hij van uren met ketelhulp een nog lagere capaciteit.

Stijgt de kamer met het eigen maximum niet (minder dan
``CH_MAX_WATER_BOILER_ASSIST_MIN_RISE_K`` in
``CH_MAX_WATER_BOILER_ASSIST_PROGRESS_S``), dan helpt de ketelhulp niet en
wordt er weer bijgestuurd, met ``CH_MAX_WATER_BOILER_ASSIST_LOCKOUT_S`` geen
nieuwe ketelhulp (sinds 01-12-2026). Daarvóór bleef het eigen maximum staan tot
het tekort verdween, en dat gebeurde in het gemelde geval niet.

Elke schrijfactie, elk herstel en elke omschakeling van de ketelhulp gaat
ook naar het actielog (``actions.py``): het HA-logboek en de export.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta

from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import HomeAssistant
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
import homeassistant.util.dt as dt_util

from .actions import KIND_BOILER_ASSIST, KIND_MAX_WATER, log_action
from .advice_sources import advice_entity_id, read_advice, valid_source
from .const import (
    CH_MAX_WATER_ADVICE_TIMEOUT,
    CH_MAX_WATER_BOILER_ASSIST_AFTER_S,
    CH_MAX_WATER_BOILER_ASSIST_LOCKOUT_S,
    CH_MAX_WATER_BOILER_ASSIST_MAX_K,
    CH_MAX_WATER_BOILER_ASSIST_MIN_RISE_K,
    CH_MAX_WATER_BOILER_ASSIST_MIN_S,
    CH_MAX_WATER_BOILER_ASSIST_PROGRESS_S,
    CH_MAX_WATER_MARGIN_MAX,
    CONF_CH_MAX_WATER_ENTITY,
    CONF_INDOOR_TEMP_ENTITY,
    CONF_ROOM_SETPOINT_ENTITY,
    ROOM_SETPOINT_MAX,
    ROOM_SETPOINT_MIN,
    DEFAULT_CH_MAX_WATER_MARGIN,
    DEFAULT_CH_MAX_WATER_SOURCE,
    DOMAIN,
    SOURCE_NAMES,
)
from .discovery import (
    ROLE_CH_MAX_WATER,
    ROLE_INDOOR_TEMP,
    ROLE_ROOM_SETPOINT,
    async_entity_has_value,
    async_heat_demand_link,
    async_resolve_setting_entity,
)
from .helpers import CLIMATE_SETPOINT, get_float_state, resolve_own_entity_id
from .room_temperature import room_value
from .sources import async_source_entity

_LOGGER = logging.getLogger(__name__)

# De warmtevraag-sensor uit dezelfde integratie. Wijst de OpenQuatt-bronhelper
# hiernaar, dan loopt de aansturing via de vermogensvraag en heeft deze
# controller niets meer te zoeken — zie ``_demand_link_active``. Dit is de
# vastgepinde id; opgezocht wordt op unique_id (``heat_demand_entity``).
HEAT_DEMAND_ENTITY = "sensor.quatt_warmteanalyse_warmtevraag"
HEAT_DEMAND_UNIQUE_SUFFIX = "heat_demand"

STORAGE_VERSION = 1

#: Een herstel bij het stoppen van HA mag het afsluiten niet ophouden als de
#: knop (CiC-cloud, ESPHome-node) zelf al niet meer reageert.
RESTORE_TIMEOUT_S = 10.0
#: Een gewone schrijfactie mag langer duren (CiC via de cloud).
WRITE_TIMEOUT_S = 30.0


#: Unique-id-achtervoegsel van de schakelaar waarmee de gebruiker de bijsturing
#: tijdelijk uitzet (switch.py). De controller kijkt er zelf naar, elke tik:
#: hij wordt pas na de platforms gemaakt, dus de schakelaar kan hem bij het
#: opstarten nog niet vinden.
SWITCH_UNIQUE_SUFFIX = "ch_max_water_control"
#: Unique-id-achtervoegsel van de sensor met het geschreven plafond
#: (sensor.py). Daar hangen de regels in het HA-logboek aan.
SENSOR_UNIQUE_SUFFIX = "ch_max_water_setting"


def max_water_paused(hass: HomeAssistant, entry_id: str | None) -> bool:
    """Staat de schakelaar uit? Een schakelaar die (nog) niet bestaat of geen
    stand heeft, telt als aan: de optie zelf zegt dan wat er gebeurt."""
    from homeassistant.helpers import entity_registry as er

    if not entry_id:
        return False
    entity_id = er.async_get(hass).async_get_entity_id(
        "switch", DOMAIN, f"{entry_id}_{SWITCH_UNIQUE_SUFFIX}"
    )
    state = hass.states.get(entity_id) if entity_id else None
    return state is not None and state.state == "off"


def max_water_active(hass: HomeAssistant, entry_id: str | None) -> bool:
    """Stuurt deze integratie het waterplafond nu bij: optie aan én schakelaar
    niet uit."""
    controller = hass.data.get(DOMAIN, {}).get(f"{entry_id}_ch_max_water")
    return controller is not None and not max_water_paused(hass, entry_id)


def _round(value: float | None, digits: int = 2) -> float | None:
    return round(value, digits) if value is not None else None


def _k(value: float | None) -> str:
    """Een tekort voor in een logregel."""
    return "onbekend" if value is None else f"{value:.2f} K"


def storage_key(entry_id: str | None) -> str:
    return f"{DOMAIN}.ch_max_water_{entry_id or 'default'}"


def heat_demand_entity(hass: HomeAssistant, entry_id: str | None) -> str:
    """De warmtevraag-sensor van deze entry, op unique_id opgezocht.

    Tot v0.10.7-beta.8 een vaste entity-ID. Een hernoemde sensor, of de sensor
    van een tweede entry, werd dan niet herkend: deze controller schreef door
    terwijl de warmtevraag Power House al aanstuurde.
    """
    if entry_id:
        found = resolve_own_entity_id(hass, "sensor", entry_id, HEAT_DEMAND_UNIQUE_SUFFIX)
        if isinstance(found, str):
            return found
    return HEAT_DEMAND_ENTITY


class ChMaxWaterController:
    """Beheert periodieke schrijfacties naar chMaxWaterTemperature.

    Gebruik:
        controller = ChMaxWaterController(hass, config)
        remove = controller.async_setup()   # registreert timer + stop-listener
        ...
        await controller.async_shutdown()   # zet de knop terug (unload)
        remove()

    Met ``restore_only`` schrijft hij geen plafond, maar probeert hij alleen een
    openstaand herstel af te maken: voor een installatie waar de bijsturing uit
    staat terwijl een eerder herstel mislukte (knop onbereikbaar bij het
    uitschakelen, of HA viel weg zonder netjes te stoppen).
    """

    def __init__(
        self,
        hass: HomeAssistant,
        number_entity: str,
        source: str,
        hysteresis: float,
        interval_minutes: int,
        margin: float = DEFAULT_CH_MAX_WATER_MARGIN,
        entry_id: str | None = None,
        store: Store | None = None,
        restore_only: bool = False,
        anchor_config: dict | None = None,
        boiler_assist_k: float = 0.0,
    ) -> None:
        self._hass = hass
        # Om de adviessensor op unique_id te vinden (advice_sources). Zonder
        # entry_id valt de lezing terug op de vaste entity-slug.
        self._entry_id = entry_id
        # Wat de gebruiker heeft ingesteld — leeg is normaal en betekent
        # "detecteer zelf". Bewust niet één keer opgelost en vastgehouden: de
        # regelaar kan wisselen (OpenQuatt-node die na HA opkomt, of juist
        # losgekoppeld wordt), en dan hoort de schrijfactie mee te verhuizen.
        self._configured_entity = (number_entity or "").strip()
        self._source = valid_source(source, DEFAULT_CH_MAX_WATER_SOURCE)
        self._hysteresis = hysteresis
        self._interval = timedelta(minutes=interval_minutes)
        # Begrensd zoals in de opties: een negatieve marge zou het plafond
        # onder het advies leggen, precies het probleem dat ze oplost.
        self._margin = max(0.0, min(CH_MAX_WATER_MARGIN_MAX, float(margin)))
        self._restore_only = restore_only
        # De metingen van de entry (vermogen, debiet, …): die zeggen bij wélke
        # CiC deze installatie hoort. Zonder dit anker koos de detectie bij twee
        # CiC's in één HA de eerste uit het register, ook die van de buren.
        self._anchor_config = dict(anchor_config or {})
        # Ketel laten bijspringen bij een tekort van meer dan zoveel kelvin;
        # 0 = uit. Zie de moduletekst en _boiler_assist.
        self._assist_k = max(0.0, min(CH_MAX_WATER_BOILER_ASSIST_MAX_K, float(boiler_assist_k or 0.0)))
        # Sinds wanneer het tekort onafgebroken boven de drempel ligt, en
        # sinds wanneer het eigen maximum terug is (epoch-seconden). Niet bewaard:
        # na een herstart begint het wachten opnieuw, hooguit twee uur later.
        self._deficit_since: float | None = None
        self._assist_since: float | None = None
        self._last_deficit: float | None = None
        # De kamer bij de laatste tekortmeting, en (tijd, kamer) zolang de
        # ketelhulp aan staat: om te zien of hij iets uithaalt.
        self._last_room: float | None = None
        self._assist_rooms: list[tuple[float, float]] = []
        # Tot wanneer er na een ketelhulp zonder effect geen nieuwe begint.
        self._assist_blocked_until: float | None = None

        self._last_written: float | None = None
        self._last_written_at: datetime | None = None
        # Het onafgeronde doel (advies + marge) bij de laatste schrijfactie.
        # De hysterese vergelijkt hierop: na afronden op de stap van de knop
        # sprong 0,2 K ruis rond een afrondingsgrens een hele graad, en met
        # stap 1 en hysterese 1,0 gaf dat 48 schrijfacties per etmaal.
        self._last_target: float | None = None
        self._target_entity: str | None = None
        # Eén logregel per keer dat de koppeling actief wórdt, niet elke tick.
        self._demand_link_logged = False

        # Pas bij het eerste gebruik aangemaakt (zie _get_store).
        self._store = store
        # entity_id -> {"original": waarde vóór de eerste schrijfactie,
        #               "written": laatst door ons geschreven waarde}
        self._saved: dict[str, dict[str, float | None]] | None = None
        self._lock = asyncio.Lock()
        # Vanaf de start, niet vanaf de eerste tick zonder advies: na een
        # herstart zonder advies hoort de watchdog gewoon te lopen.
        self._advice_seen_at: datetime = dt_util.utcnow()
        self._stopped = False

    # ------------------------------------------------------------------

    @property
    def source_entity(self) -> str:
        return advice_entity_id(self._hass, self._entry_id, self._source)

    @property
    def target_entity(self) -> str | None:
        """De number-entity waar het laatst naartoe geschreven is."""
        return self._target_entity

    @property
    def margin(self) -> float:
        """Graden boven het advies waarop het plafond komt te liggen."""
        return self._margin

    @property
    def boiler_assist_k(self) -> float:
        """Drempel voor ketelhulp in kelvin; 0 = uit."""
        return self._assist_k

    @property
    def boiler_assist_active(self) -> bool:
        """Staat het eigen maximum nu terug zodat de ketel mag bijspringen?"""
        return self._assist_since is not None

    @property
    def boiler_assist_since(self) -> datetime | None:
        if self._assist_since is None:
            return None
        return dt_util.utc_from_timestamp(self._assist_since)

    @property
    def boiler_assist_blocked_until(self) -> datetime | None:
        """Na een ketelhulp zonder effect: tot wanneer er geen nieuwe begint."""
        if self._assist_blocked_until is None:
            return None
        return dt_util.utc_from_timestamp(self._assist_blocked_until)

    @property
    def last_deficit(self) -> float | None:
        """Tekort (setpoint − kamer) bij de laatste tik, of None."""
        return self._last_deficit

    @property
    def last_written(self) -> float | None:
        return self._last_written

    @property
    def last_written_at(self) -> datetime | None:
        return self._last_written_at

    # ------------------------------------------------------------------

    def async_setup(self):
        """Registreer timer en stop-listener. Geeft de remove-callback terug."""
        if self._restore_only:
            _LOGGER.debug("ChMaxWater: alleen herstel van een eerder plafond")
        else:
            _LOGGER.info(
                "ChMaxWaterController gestart: bron=%s, bestemming=%s, "
                "marge=%.1f°C, hysteresis=%.1f°C, interval=%d min",
                self._source,
                self._configured_entity or "auto-detectie",
                self._margin,
                self._hysteresis,
                self._interval.seconds // 60,
            )
        remove_timer = async_track_time_interval(
            self._hass, self._async_tick, self._interval
        )
        fired = False

        async def _on_stop(_event) -> None:
            nonlocal fired
            fired = True
            await self.async_shutdown("Home Assistant stopt")

        remove_stop = self._hass.bus.async_listen_once(
            EVENT_HOMEASSISTANT_STOP, _on_stop
        )

        def _remove() -> None:
            remove_timer()
            # Een afgevuurde listen_once is al weg; nog eens verwijderen geeft
            # een ValueError in HA's core (zie ook de startup-listener).
            if not fired:
                remove_stop()

        return _remove

    async def async_shutdown(self, reason: str = "bijsturing gestopt") -> None:
        """Zet elke knop terug en schrijf daarna niets meer."""
        async with self._lock:
            self._stopped = True
            await self._async_restore(reason)

    async def _async_tick(self, _now: datetime | None) -> None:
        """Periodieke check: schrijf nieuwe waarde als dat nodig is."""
        async with self._lock:
            if self._stopped:
                return
            if self._restore_only:
                await self._async_restore("bijsturing staat uit")
                return
            await self._async_tick_locked()

    async def async_tick_now(self) -> None:
        """Meteen een tik, niet pas na het interval: na het omzetten van de
        schakelaar moet de knop direct terug (uit) of bijgestuurd (aan)."""
        await self._async_tick(None)

    async def _async_tick_locked(self) -> None:
        if max_water_paused(self._hass, self._entry_id):
            # Tijdelijk uit (schakelaar). Elke knop krijgt zijn eigen waarde
            # terug, en een waarde die de gebruiker intussen zelf instelde
            # blijft staan (zie _async_restore). Herhalen kost niets: zonder
            # bewaarde waarde doet het herstel niets.
            await self._async_restore("bijsturing tijdelijk uit (schakelaar)")
            return
        if self._demand_link_active():
            # Twee routes naar dezelfde grootheid, en ze sluiten elkaar uit.
            # Loopt de warmtevraag rechtstreeks naar Power House, dan is het
            # waterplafond daar geen stuursignaal meer maar een veiligheids-
            # begrenzer (derate binnen 3 K, trip bij +5 K). Er alsnog een
            # aanvoeradvies naartoe schrijven knijpt de vraag die we net zelf
            # hebben gesteld. Een plafond van eerder ook: dat gaat dus terug.
            if not self._demand_link_logged:
                _LOGGER.info(
                    "ChMaxWater: overgeslagen — de warmtevraag stuurt Power "
                    "House rechtstreeks aan. Het waterplafond is dan een "
                    "veiligheidsbegrenzer, geen stuurknop."
                )
                self._demand_link_logged = True
            await self._async_restore("de warmtevraag stuurt Power House aan")
            return
        self._demand_link_logged = False

        if self._boiler_assist(dt_util.utcnow().timestamp()):
            await self._async_restore(
                f"ketel mag bijspringen: kamer al {CH_MAX_WATER_BOILER_ASSIST_AFTER_S // 3600} uur "
                f"meer dan {self._assist_k:.1f} K onder het setpoint"
            )
            return

        recommended = self._read_recommended()
        if recommended is None:
            missing = (dt_util.utcnow() - self._advice_seen_at).total_seconds()
            _LOGGER.debug(
                "ChMaxWater: bronentiteit '%s' niet beschikbaar (%.0f min)",
                self.source_entity, missing / 60,
            )
            if missing >= CH_MAX_WATER_ADVICE_TIMEOUT:
                await self._async_restore(
                    f"geen advies sinds {missing / 60:.0f} minuten"
                )
            return
        self._advice_seen_at = dt_util.utcnow()

        entity_id = self._resolve_number_entity()
        if entity_id is None:
            _LOGGER.warning(
                "ChMaxWater: geen bruikbare number entity gevonden "
                "(ingesteld: %s), schrijfactie overgeslagen",
                self._configured_entity or "auto-detectie",
            )
            return

        # Een knop waar we niet meer naartoe schrijven, krijgt zijn eigen
        # waarde terug (bestemmingswissel CiC <-> OpenQuatt).
        await self._async_restore("bestemming gewisseld", exclude=entity_id)

        target = recommended + self._margin
        clamped = self._clamp(target, entity_id)
        if clamped is None:
            return

        if not self._should_write(clamped, target):
            _LOGGER.debug(
                "ChMaxWater: geen schrijfactie (plafond=%.1f, geschreven=%.1f, hysteresis=%.1f)",
                clamped,
                self._last_written if self._last_written is not None else float("nan"),
                self._hysteresis,
            )
            return

        await self._write(clamped, entity_id, target)

    # ------------------------------------------------------------------

    def _log(self, kind: str, message: str, knop: str | None = None, **data) -> None:
        """Naar het actielog, aan de eigen plafondsensor gehangen (actions.py)."""
        own = None
        if self._entry_id:
            try:
                own = resolve_own_entity_id(
                    self._hass, "sensor", self._entry_id, SENSOR_UNIQUE_SUFFIX
                )
            except Exception:  # noqa: BLE001
                own = None
        log_action(
            self._hass, self._entry_id, kind, message,
            entity_id=own if isinstance(own, str) else None,
            knop=knop, **data,
        )

    def _demand_link_active(self) -> bool:
        """Stuurt de gepubliceerde warmtevraag Power House nu rechtstreeks aan?

        De waarde zelf telt mee, niet alleen de koppeling. Publiceert de sensor
        niets — geen analysedata, of een bronmeting die te oud is — dan stuurt
        er via die route niets, en zou terugtreden beide wegen tegelijk
        stilleggen.
        """
        entity_id = heat_demand_entity(self._hass, self._entry_id)
        if not async_entity_has_value(self._hass, entity_id):
            return False
        return async_heat_demand_link(self._hass, entity_id).active

    def _deficit(self) -> float | None:
        """Setpoint − kamer, of None als een van beide ontbreekt.

        Alleen het setpoint van de thermostaat telt, niet de terugvalwaarde uit
        de opties: op een aanname over het huis gaat er geen gas branden.
        """
        cfg = self._anchor_config
        self._last_room = None
        setpoint_entity = async_source_entity(
            self._hass, self._entry_id, ROLE_ROOM_SETPOINT,
            config=cfg, conf_key=CONF_ROOM_SETPOINT_ENTITY,
        )
        setpoint = (
            get_float_state(self._hass, setpoint_entity, climate_attr=CLIMATE_SETPOINT)
            if setpoint_entity else None
        )
        if setpoint is None or not ROOM_SETPOINT_MIN <= setpoint <= ROOM_SETPOINT_MAX:
            return None
        indoor_entity = async_source_entity(
            self._hass, self._entry_id, ROLE_INDOOR_TEMP,
            config=cfg, conf_key=CONF_INDOOR_TEMP_ENTITY,
        )
        room = room_value(self._hass, self._entry_id, indoor_entity) if self._entry_id else (
            get_float_state(self._hass, indoor_entity) if indoor_entity else None
        )
        self._last_room = room
        if room is None:
            return None
        return setpoint - room

    def _boiler_assist(self, now: float) -> bool:
        """Moet het eigen maximum terug zodat de ketel mag bijspringen?

        Ja als het tekort al ``CH_MAX_WATER_BOILER_ASSIST_AFTER_S`` boven de
        drempel ligt. Daarmee vallen de korte tekorten af: een nachtverlaging
        of een ontdooiing haalt de pomp zelf in, en daarvoor hoort er geen gas
        te branden. Vast tot het tekort onder de helft van de drempel zakt en
        minstens ``CH_MAX_WATER_BOILER_ASSIST_MIN_S``: zonder die hysterese
        wisselt het plafond rond de drempel elke tik, met telkens een
        schrijfactie en misschien een korte ketelbeurt.
        """
        if self._assist_k <= 0:
            self._deficit_since = self._assist_since = self._last_deficit = None
            self._assist_rooms = []
            self._assist_blocked_until = None
            return False
        deficit = self._deficit()
        self._last_deficit = deficit
        if self._assist_since is not None:
            held = now - self._assist_since
            recovered = deficit is None or deficit < self._assist_k / 2
            if recovered and held >= CH_MAX_WATER_BOILER_ASSIST_MIN_S:
                _LOGGER.info(
                    "ChMaxWater: ketelhulp voorbij na %.0f min (tekort %s), plafond weer bijgestuurd",
                    held / 60, "onbekend" if deficit is None else f"{deficit:.2f} K",
                )
                self._log(
                    KIND_BOILER_ASSIST,
                    f"Ketelhulp voorbij na {held / 60:.0f} min "
                    f"(tekort {_k(deficit)}); plafond weer bijgestuurd",
                    tekort_k=_round(deficit),
                )
                self._end_assist()
                return False
            if not recovered and self._no_progress(now):
                rise = self._last_room - self._room_at(now - CH_MAX_WATER_BOILER_ASSIST_PROGRESS_S)
                self._assist_blocked_until = now + CH_MAX_WATER_BOILER_ASSIST_LOCKOUT_S
                _LOGGER.warning(
                    "ChMaxWater: ketelhulp gestopt — kamer in %.0f uur maar %.2f K "
                    "gestegen (tekort %.2f K). Plafond weer bijgestuurd, %.0f uur "
                    "geen nieuwe ketelhulp. Springt de ketel wel bij?",
                    CH_MAX_WATER_BOILER_ASSIST_PROGRESS_S / 3600, rise, deficit,
                    CH_MAX_WATER_BOILER_ASSIST_LOCKOUT_S / 3600,
                )
                self._log(
                    KIND_BOILER_ASSIST,
                    f"Ketelhulp gestopt: kamer in "
                    f"{CH_MAX_WATER_BOILER_ASSIST_PROGRESS_S / 3600:.0f} uur maar "
                    f"{rise:.2f} K gestegen (tekort {_k(deficit)}). Plafond weer "
                    f"bijgestuurd, {CH_MAX_WATER_BOILER_ASSIST_LOCKOUT_S / 3600:.0f} uur "
                    "geen nieuwe ketelhulp",
                    tekort_k=_round(deficit),
                    stijging_k=_round(rise),
                )
                self._end_assist()
                return False
            if self._last_room is not None:
                self._assist_rooms.append((now, self._last_room))
            return True
        if self._assist_blocked_until is not None:
            if now < self._assist_blocked_until:
                self._deficit_since = None
                return False
            self._assist_blocked_until = None
        if deficit is None or deficit <= self._assist_k:
            self._deficit_since = None
            return False
        if self._deficit_since is None:
            self._deficit_since = now
        if now - self._deficit_since < CH_MAX_WATER_BOILER_ASSIST_AFTER_S:
            return False
        _LOGGER.info(
            "ChMaxWater: kamer %.2f K onder het setpoint, al %.0f min boven de "
            "drempel van %.1f K; eigen maximum terug, de ketel mag bijspringen",
            deficit, (now - self._deficit_since) / 60, self._assist_k,
        )
        self._log(
            KIND_BOILER_ASSIST,
            f"Ketelhulp aan: kamer {deficit:.2f} K onder het setpoint, al "
            f"{(now - self._deficit_since) / 60:.0f} min boven de drempel van "
            f"{self._assist_k:.1f} K; eigen maximum terug, de ketel mag bijspringen",
            tekort_k=_round(deficit),
        )
        self._assist_since = now
        self._assist_rooms = [(now, self._last_room)] if self._last_room is not None else []
        return True

    def _end_assist(self) -> None:
        self._assist_since = None
        self._deficit_since = None
        self._assist_rooms = []

    def _room_at(self, t: float) -> float | None:
        """De kamer op het laatste moment op of vóór ``t``, tijdens deze ketelhulp."""
        earlier = [room for at, room in self._assist_rooms if at <= t]
        return earlier[-1] if earlier else None

    def _no_progress(self, now: float) -> bool:
        """Steeg de kamer in het laatste venster te weinig?

        Pas als er een meting van een heel venster terug is. Zonder kamer (of
        met een mock van ``_deficit``) nooit: dan is er niets om op te oordelen.
        """
        if self._last_room is None:
            return False
        then = self._room_at(now - CH_MAX_WATER_BOILER_ASSIST_PROGRESS_S)
        if then is None:
            return False
        return self._last_room - then < CH_MAX_WATER_BOILER_ASSIST_MIN_RISE_K

    def _read_recommended(self) -> float | None:
        """Lees de aanbevolen aanvoertemperatuur van de gekozen bron."""
        return read_advice(self._hass, self._entry_id, self._source)[0]

    def _resolve_number_entity(self) -> str | None:
        """Geef de number-entity van de regelaar die nu daadwerkelijk stuurt.

        Elke tick opnieuw, niet één keer bij het opstarten: welke regelaar de
        buitenunits aanstuurt kan veranderen zonder dat HA herstart. Zie
        ``async_resolve_setting_entity`` voor de voorkeursvolgorde.
        """
        resolved = async_resolve_setting_entity(
            self._hass,
            {**self._anchor_config, CONF_CH_MAX_WATER_ENTITY: self._configured_entity},
            CONF_CH_MAX_WATER_ENTITY,
            ROLE_CH_MAX_WATER,
        )
        # De laatste stap van de resolver mag een terugvalnaam teruggeven die
        # helemaal niet bestaat — prima om in de UI te tonen, niet om naar te
        # schrijven. Zonder deze check loopt _clamp stuk op een lege state.
        if resolved is None or not async_entity_has_value(self._hass, resolved):
            return None

        if (
            self._configured_entity
            and resolved != self._configured_entity
            and self._target_entity != resolved
        ):
            _LOGGER.warning(
                "ChMaxWater: ingestelde entity '%s' geeft geen waarde, "
                "geschreven naar '%s'. Pas de entity-instelling aan om deze "
                "melding te laten verdwijnen.",
                self._configured_entity,
                resolved,
            )

        if self._target_entity is not None and self._target_entity != resolved:
            # Andere bestemming, dus de hysteresis-geschiedenis slaat nergens
            # meer op: die knop staat op zijn eigen waarde en heeft bovendien
            # zijn eigen min/max. Eerstvolgende tick schrijft onvoorwaardelijk.
            _LOGGER.info(
                "ChMaxWater: bestemming gewisseld van '%s' naar '%s'",
                self._target_entity,
                resolved,
            )
            self._log(
                KIND_MAX_WATER,
                f"Bestemming gewisseld van {self._target_entity} naar {resolved}",
                knop=resolved,
            )
            self._last_written = None
            self._last_target = None

        self._target_entity = resolved
        return resolved

    def _clamp(self, value: float, entity_id: str) -> float | None:
        """Begrens waarde op min/max/step van de gekozen number entity.

        Zonder ``min`` of ``max`` geen schrijfactie: een terugval op 0 °C als
        ondergrens schreef een plafond van 20 °C naar een knop die dat niet kan.
        """
        state = self._hass.states.get(entity_id)

        attrs = state.attributes
        min_val = attrs.get("min")
        max_val = attrs.get("max")
        if min_val is None or max_val is None:
            _LOGGER.warning(
                "ChMaxWater: %s meldt geen min/max, schrijfactie overgeslagen",
                entity_id,
            )
            return None
        step = attrs.get("step", 1.0)

        clamped = max(min_val, min(max_val, value))

        # Rond af op de stap van de entity (doorgaans 1°C).
        if step and step > 0:
            clamped = round(clamped / step) * step

        return clamped

    def _should_write(self, new_value: float, target: float | None = None) -> bool:
        """True als het plafond genoeg veranderd is om te schrijven.

        Met ``target`` (het onafgeronde doel) telt de beweging van het advies,
        niet die van de afgeronde waarde; zie ``_last_target``. Een plafond dat
        na afronden gelijk blijft, wordt nooit opnieuw geschreven.
        """
        if self._last_written is None:
            return True
        if new_value == self._last_written:
            return False
        if target is not None and self._last_target is not None:
            return abs(target - self._last_target) >= self._hysteresis
        return abs(new_value - self._last_written) >= self._hysteresis

    async def _write(self, value: float, entity_id: str, target: float | None = None) -> None:
        """Schrijf de waarde naar de gekozen number entity via HA service."""
        saved = await self._async_saved()
        record = saved.get(entity_id)
        if record is None:
            # Eerste schrijfactie naar deze knop: eerst onthouden wat er stond.
            original = get_float_state(self._hass, entity_id)
            if original is None:
                _LOGGER.warning(
                    "ChMaxWater: huidige waarde van %s onbekend, niet "
                    "geschreven (er zou niets zijn om naar terug te zetten)",
                    entity_id,
                )
                return
            record = {"original": original, "written": None}
            saved[entity_id] = record
            await self._async_save()
        before = get_float_state(self._hass, entity_id)
        try:
            # Met time-out: een hangende knop houdt anders het slot vast, en
            # daarmee het herstel bij unload of het stoppen van HA.
            async with asyncio.timeout(WRITE_TIMEOUT_S):
                await self._hass.services.async_call(
                    "number",
                    "set_value",
                    {"entity_id": entity_id, "value": value},
                    blocking=True,
                )
        except Exception as exc:  # incl. TimeoutError
            _LOGGER.error(
                "ChMaxWater: schrijfactie mislukt: %s", exc or type(exc).__name__
            )
            self._log(
                KIND_MAX_WATER,
                f"Schrijfactie naar {entity_id} mislukt ({exc or type(exc).__name__})",
                knop=entity_id,
            )
            return
        self._last_written = value
        self._last_written_at = dt_util.now()
        self._last_target = target
        record["written"] = value
        await self._async_save()
        _LOGGER.info(
            "ChMaxWater: %s ingesteld op %.1f°C (bron: %s, marge %.1f°C)",
            entity_id,
            value,
            self._source,
            self._margin,
        )
        advice = target - self._margin if target is not None else None
        why = (
            f"advies {advice:.1f} + marge {self._margin:.1f}"
            if advice is not None else f"marge {self._margin:.1f}"
        )
        self._log(
            KIND_MAX_WATER,
            f"Max. aanvoertemperatuur {'' if before is None else f'{before:.1f} → '}"
            f"{value:.1f} °C ({why}, bron {SOURCE_NAMES.get(self._source, self._source)})",
            knop=entity_id,
            van=before,
            naar=value,
            advies=_round(advice, 1),
        )

    # ------------------------------------------------------------------
    # Herstel

    def _get_store(self) -> Store:
        if self._store is None:
            self._store = Store(self._hass, STORAGE_VERSION, storage_key(self._entry_id))
        return self._store

    async def _async_saved(self) -> dict[str, dict[str, float | None]]:
        if self._saved is None:
            data = None
            try:
                data = await self._get_store().async_load()
            except Exception:
                _LOGGER.warning("ChMaxWater: opgeslagen herstelwaarden onleesbaar", exc_info=True)
            raw = data.get("entities", {}) if isinstance(data, dict) else {}
            self._saved = {}
            for entity_id, rec in raw.items():
                if isinstance(rec, dict) and isinstance(rec.get("original"), (int, float)):
                    written = rec.get("written")
                    self._saved[entity_id] = {
                        "original": float(rec["original"]),
                        "written": float(written) if isinstance(written, (int, float)) else None,
                    }
        return self._saved

    async def _async_save(self) -> None:
        try:
            await self._get_store().async_save({"entities": self._saved or {}})
        except Exception:
            _LOGGER.warning("ChMaxWater: herstelwaarden opslaan mislukt", exc_info=True)

    async def _async_restore(self, reason: str, exclude: str | None = None) -> None:
        """Zet elke knop met een bewaarde waarde terug, behalve ``exclude``.

        Lukt het niet (knop onbereikbaar), dan blijft de waarde bewaard en
        volgt een nieuwe poging bij de volgende tik of start.
        """
        saved = await self._async_saved()
        changed = False
        for entity_id in [e for e in saved if e != exclude]:
            record = saved[entity_id]
            original = record["original"]
            current = get_float_state(self._hass, entity_id)
            if current is None:
                _LOGGER.debug("ChMaxWater: %s onbereikbaar, herstel later", entity_id)
                continue
            written = record.get("written")
            step = (self._hass.states.get(entity_id).attributes or {}).get("step") or 1.0
            if written is not None and abs(current - written) > step / 2:
                # Iemand heeft de knop zelf verzet (app, dashboard). Dat is de
                # nieuwe instelling; die terugdraaien zou hem overschrijven.
                _LOGGER.info(
                    "ChMaxWater: %s staat op %.1f°C, niet op de geschreven "
                    "%.1f°C; niet teruggezet (%s)", entity_id, current, written, reason,
                )
                self._log(
                    KIND_MAX_WATER,
                    f"Niet teruggezet: {entity_id} staat op {current:.1f} °C, niet op "
                    f"de geschreven {written:.1f} °C, dus zelf verzet ({reason})",
                    knop=entity_id,
                )
            elif abs(current - original) > step / 2:
                try:
                    async with asyncio.timeout(RESTORE_TIMEOUT_S):
                        await self._hass.services.async_call(
                            "number",
                            "set_value",
                            {"entity_id": entity_id, "value": original},
                            blocking=True,
                        )
                except Exception as exc:  # incl. TimeoutError
                    _LOGGER.warning(
                        "ChMaxWater: terugzetten van %s mislukt (%s), later opnieuw",
                        entity_id, exc or type(exc).__name__,
                    )
                    continue
                _LOGGER.info(
                    "ChMaxWater: %s teruggezet op %.1f°C (%s)", entity_id, original, reason
                )
                self._log(
                    KIND_MAX_WATER,
                    f"Eigen waarde terug: {current:.1f} → {original:.1f} °C ({reason})",
                    knop=entity_id,
                    van=current,
                    naar=original,
                )
            del saved[entity_id]
            changed = True
            if entity_id == self._target_entity:
                self._last_written = None
                self._last_written_at = None
                self._last_target = None
        if changed:
            await self._async_save()
