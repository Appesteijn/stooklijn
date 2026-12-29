"""Controle op de aanvoertemperatuursensor.

Het aanvoeradvies rekent vermogen om naar temperatuur met de retour van de
warmtepomp: ``retour + P / (1,16 · debiet)``. Die retour en het vermogen komen
van de sensoren in de units zelf; de aanvoer waarmee het advies vergeleken wordt
(en waarop een regelaar zijn max-aanvoerplafond toetst) komt van een losse
sensor. Wijkt die af, dan lijkt elk advies even ver verschoven, en de
foutsensoren laten dat als modelfout zien.

Gevonden op 18-11-2026: de PT1000 van een niet-gekalibreerde OpenQuatt las 0,65
K boven de uitgang van HP2 als één unit draaide, 0,81 K als beide draaiden,
dag na dag binnen 0,07 K. De CiC-flowmeter van dezelfde installatie lag een
heel seizoen binnen 0,1 K. Wie OpenQuatt gebruikt kan de sensor kalibreren, maar
moet dan wel weten dat het nodig is — vandaar deze melding.

**De vergelijking.** Bij een duo staan de units in serie (de Quatt-integratie
rekent het totale ΔT zelf als hp2-uit − hp1-in). Tussen de uitgang van HP2 en
de aanvoersensor kan het water niet warmer worden, alleen iets afkoelen. Een
aanvoer die structureel boven hp2-uit ligt is dus een sensorafwijking. Op een
solo is hp1-uit de referentie.

**Twee richtingen, twee drempels.** Boven hp2-uit kan de aanvoer niet komen;
daar is 0,3 K al een sensorfout. Onder hp2-uit wel: de leiding van de buitenunit
naar de binnenunit verliest warmte. Een CiC-installatie (Duo hybride, 11-12-2026)
las daardoor −0,30 K, en kreeg een melding over een sensor die niets mankeerde
en die hij ook niet kan kalibreren — de CiC regelt er zelf op. Naar beneden
melden we daarom pas vanaf ``RAISE_BELOW_K``: bij 800 l/h ruim 700 W, meer dan
een geïsoleerde leiding verliest.

**Alleen stabiele momenten.** Bij een start, een stop of een ontdooicyclus lopen
de twee sensoren tijdelijk uiteen omdat het water er niet tegelijk langskomt.
Een monster telt daarom pas als de compressortoestand en het stoken minstens
``STABLE_S`` ongewijzigd zijn, het debiet er is, en de gasketel niet meestookt
(die zit tussen de units en de aanvoersensor). Het oordeel valt op de mediaan
van minstens ``MIN_SAMPLES`` monsters: één verdwaalde meting verandert niets.

**Een stilgevallen referentie.** Sinds OpenQuatt v0.68 (28-12-2026) krijgt de
CiC geen data meer. De Quatt-integratie blijft dan "loaded" en blijft de laatste
waarde melden, alleen verandert die nooit meer. Tegen zo'n bevroren hp2-uit
(27,0 °C) mat de controle een dag later +4,5 K, terwijl de PT1000 0,1 K naast
OpenQuatt's eigen hp2-uit lag. Twee maatregelen daartegen. Een referentie uit
dezelfde bron als de aanvoersensor gaat voor: dezelfde node, dezelfde
tijdbasis. En een referentie die tijdens stabiel stoken langer dan
``STALE_REFERENCE_S`` niet veranderd is, telt als stilgevallen: de monsters
sinds de laatste wijziging gaan eruit en er komen geen nieuwe bij.

**Bewust geen correctie in wat stuurt.** De integratie past de aanvoer niet
aan waar ze rekent of schrijft. Een regelaar toetst het plafond dat we
schrijven aan zijn eigen aanvoersensor; als wij met een gecorrigeerde waarde
rekenen en hij niet, lopen de twee uiteen. Om dezelfde reden leert het
afgiftemodel op de ongecorrigeerde aanvoer: de stooklijnpunten gaan naar een
regelaar die met diezelfde sensor meet. Alleen de afwijkingssensoren (advies −
gemeten aanvoer) trekken de afwijking eraf zolang de melding openstaat
(``correction_for``): die tonen hoe ver het advies ernaast zit, en lieten
anders de meetfout zien als modelfout (live 22-11-2026: −1,4 °C, waarvan
0,88 K de sensor).
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import timedelta
import logging
from statistics import median
from typing import Callable

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
import homeassistant.util.dt as dt_util

from .const import DOMAIN
from .discovery import (
    ROLE_BOILER_HEAT,
    ROLE_COMPRESSOR,
    ROLE_COMPRESSOR_2,
    ROLE_FLOW_RATE,
    ROLE_HP1_WATER_OUT,
    ROLE_HP2_WATER_OUT,
    ROLE_SUPPLY_TEMP,
    ROLE_TOTAL_POWER,
    async_discover_openquatt_entities,
    async_resolve_candidates,
)
from .helpers import get_float_state
from .sources import ROLE_CONF_KEYS, async_source_entity, is_usable

_LOGGER = logging.getLogger(__name__)

ISSUE_TRANSLATION_KEY = "supply_sensor_offset"
STORAGE_VERSION = 1
STORAGE_KEY = f"{DOMAIN}.supply_check"

#: Hoe vaak de toestand gelezen wordt. Fijn genoeg om een ontdooicyclus van een
#: paar minuten te zien; die moet de stabiliteitsklok resetten.
TICK = timedelta(seconds=60)
#: Hoe lang compressortoestand en stoken ongewijzigd moeten zijn. In de meting
#: van 18-11 was het verschil na een kwartier stabiel (dag-tot-dag 0,07 K).
STABLE_S = 15 * 60
#: Minimale afstand tussen twee opgeslagen monsters.
SAMPLE_SPACING_S = 5 * 60
MIN_FLOW_LPH = 300.0
MIN_HEAT_W = 500.0
#: De ketel telt als uit tot dit vermogen; meetruis rond nul mag geen monster kosten.
MAX_BOILER_W = 50.0
#: 12 uur stabiel stoken voordat er een oordeel valt, 24 uur in het venster.
MIN_SAMPLES = 144
WINDOW_SAMPLES = 288
#: Monsters ouder dan dit tellen niet meer: in het voorjaar kan een venster van
#: 24 stookuren anders weken teruggaan.
MAX_AGE_S = 14 * 24 * 3600
#: Melden vanaf deze afwijking, intrekken pas onder de tweede. Bij 800 l/h is
#: 0,3 K ~280 W. De CiC-flowmeter die als goed geldt bleef een seizoen binnen 0,1 K.
#: Aanvoer bóven de uitgang van de laatste unit kan fysiek niet: streng.
RAISE_K = 0.3
CLEAR_K = 0.2
#: Aanvoer ónder die uitgang is deels leidingverlies (gemeten −0,30 K op een CiC
#: zonder sensorfout); pas vanaf ~0,8 K (~740 W bij 800 l/h) is dat geen leiding meer.
RAISE_BELOW_K = 0.8
CLEAR_BELOW_K = 0.6
#: Aparte tekst voor te laag: dan noemt de melding ook de leiding als oorzaak.
ISSUE_TRANSLATION_KEY_LOW = f"{ISSUE_TRANSLATION_KEY}_low"
#: Een kalibratie verschuift de sensor in één keer. Als de laatste
#: ``STEP_RECENT`` monsters zoveel van het hele venster verschillen, tellen
#: alleen die nog, anders duurt het een dag voordat de melding verdwijnt.
STEP_RECENT = 24
STEP_K = 0.3
#: Een gat tussen twee tikken groter dan dit zet de stabiliteitsklok terug.
MAX_GAP_S = 3 * 60
#: Een uitgangstemperatuur die tijdens stoken zo lang op dezelfde waarde blijft
#: staan, komt niet meer van de unit. Live wisselt hij bij stabiel stoken in
#: 0,1 K-stappen binnen minuten; twee uur laat ruim marge.
STALE_REFERENCE_S = 2 * 3600


@dataclass(frozen=True)
class Reading:
    """Eén momentopname van alles wat de controle nodig heeft."""

    supply: float | None
    reference: float | None
    flow: float | None
    heat_w: float | None
    boiler_w: float | None
    #: Per unit of de compressor draait; None als geen enkele frequentie bekend is.
    running: tuple[bool, ...] | None
    #: Seconden sinds de referentie voor het laatst van waarde veranderde.
    reference_age_s: float | None = None


class OffsetTracker:
    """Verzamelt aanvoer − uitgang op stabiele stookmomenten. Kent geen HA."""

    def __init__(self, samples: list[list[float]] | None = None) -> None:
        self.samples: deque[tuple[float, float]] = deque(
            ((float(t), float(v)) for t, v in samples or []),
            maxlen=WINDOW_SAMPLES,
        )
        self._signature: tuple[bool, ...] | None = None
        self._signature_since: float | None = None
        self._heating_since: float | None = None
        self._last_sample: float | None = self.samples[-1][0] if self.samples else None
        self._last_observe: float | None = None

    def observe(self, ts: float, r: Reading) -> bool:
        """Verwerk een momentopname. True als er een monster bij kwam."""
        if self._last_observe is not None and ts - self._last_observe > MAX_GAP_S:
            # Wat er in het gat gebeurde is onbekend; een ontdooicyclus kan erin
            # gevallen zijn. Opnieuw een kwartier afwachten.
            self._heating_since = None
            self._signature_since = ts
        self._last_observe = ts
        heating = (
            r.heat_w is not None
            and r.heat_w > MIN_HEAT_W
            and (r.boiler_w or 0.0) <= MAX_BOILER_W
            and r.running is not None
            and any(r.running)
        )
        if not heating:
            self._heating_since = None
        elif self._heating_since is None:
            self._heating_since = ts

        if r.running != self._signature:
            self._signature = r.running
            self._signature_since = ts

        if (
            heating
            and r.reference_age_s is not None
            and r.reference_age_s > STALE_REFERENCE_S
            and ts - self._heating_since >= STABLE_S
        ):
            # Stoken zonder dat de uitgang beweegt: de referentie is stilgevallen.
            # Wat sinds zijn laatste wijziging verzameld is, is tegen een
            # bevroren getal gemeten.
            self.drop_since(ts - r.reference_age_s)
            return False

        if (
            not heating
            or r.supply is None
            or r.reference is None
            or r.flow is None
            or r.flow < MIN_FLOW_LPH
            or ts - self._heating_since < STABLE_S
            or ts - self._signature_since < STABLE_S
        ):
            return False
        if self._last_sample is not None and ts - self._last_sample < SAMPLE_SPACING_S:
            return False

        while self.samples and ts - self.samples[0][0] > MAX_AGE_S:
            self.samples.popleft()
        self.samples.append((ts, r.supply - r.reference))
        self._last_sample = ts
        self._drop_before_step()
        return True

    def _drop_before_step(self) -> None:
        # Alle recente monsters aan dezelfde kant, niet hun mediaan: anders gaat
        # dit al af zodra de helft nieuw is, en blijven er oude achter.
        if len(self.samples) <= STEP_RECENT:
            return
        recent = [v for _, v in list(self.samples)[-STEP_RECENT:]]
        ref = self.median_all()
        if max(recent) < ref - STEP_K or min(recent) > ref + STEP_K:
            kept = list(self.samples)[-STEP_RECENT:]
            self.samples.clear()
            self.samples.extend(kept)

    def drop_since(self, since: float) -> bool:
        """Gooi de monsters vanaf ``since`` weg. True als er iets wegging."""
        kept = [s for s in self.samples if s[0] < since]
        if len(kept) == len(self.samples):
            return False
        self.samples.clear()
        self.samples.extend(kept)
        self._last_sample = kept[-1][0] if kept else None
        return True

    def median_all(self) -> float:
        return median(v for _, v in self.samples)

    def offset(self) -> float | None:
        """De afwijking, of None zolang er te weinig stabiele monsters zijn."""
        if len(self.samples) < MIN_SAMPLES:
            return None
        return self.median_all()

    def as_list(self) -> list[list[float]]:
        return [[round(t), round(v, 3)] for t, v in self.samples]


class SupplySensorCheck:
    """Leest elke minuut de toestand en meldt een afwijkende aanvoersensor."""

    def __init__(self, hass: HomeAssistant, entry_id: str, config: dict) -> None:
        self._hass = hass
        self._entry_id = entry_id
        self._config = config
        self._store: Store = Store(hass, STORAGE_VERSION, f"{STORAGE_KEY}_{entry_id}")
        self.tracker = OffsetTracker()
        self._pair: tuple[str | None, str | None] | None = None
        #: De afwijking waarmee de melding het laatst is aangemaakt; None = geen melding.
        self._reported: float | None = None

    def correction_for(self, entity_id: str | None) -> float | None:
        """De afwijking van ``entity_id``, zolang die gemeld wordt; anders None.

        Alleen voor weergave (de afwijkingssensoren), niet voor wat stuurt.
        """
        if not entity_id or self._pair is None or entity_id != self._pair[0]:
            return None
        if self._reported is None:
            return None
        return self.tracker.offset()

    @property
    def issue_id(self) -> str:
        return f"{ISSUE_TRANSLATION_KEY}_{self._entry_id}"

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self._pair = (data.get("supply_entity"), data.get("reference_entity"))
        self.tracker = OffsetTracker(data.get("samples"))

    @callback
    def async_setup(self) -> Callable[[], None]:
        cancel = async_track_time_interval(self._hass, self._async_tick, TICK)

        @callback
        def _teardown() -> None:
            # Ook de melding weg: na een herlaad komt hij met de bewaarde
            # monsters bij de eerste tik terug, na verwijderen niet.
            from homeassistant.helpers import issue_registry as ir

            cancel()
            ir.async_delete_issue(self._hass, DOMAIN, self.issue_id)

        return _teardown

    # -- lezen -------------------------------------------------------------

    def _role(self, role: str) -> str | None:
        return async_source_entity(
            self._hass, self._entry_id, role,
            config=self._config, conf_key=ROLE_CONF_KEYS.get(role),
        )

    def _reference_entity(self, supply_entity: str | None) -> str | None:
        """Uitgang van de laatste unit in de serie: hp2 als die meet, anders hp1.

        Komt de aanvoer van OpenQuatt, dan gaat OpenQuatt's eigen uitgang voor:
        zelfde node, zelfde tijdbasis, en de CiC krijgt sinds OpenQuatt v0.68
        geen data meer (de Quatt-entities blijven dan op hun laatste waarde).
        """
        openquatt = async_discover_openquatt_entities(self._hass)
        same_source = bool(supply_entity) and supply_entity in openquatt.values()
        for role in (ROLE_HP2_WATER_OUT, ROLE_HP1_WATER_OUT):
            candidates = async_resolve_candidates(
                self._hass, None, role, openquatt=openquatt,
            )
            if same_source and openquatt.get(role) in candidates:
                candidates.remove(openquatt[role])
                candidates.insert(0, openquatt[role])
            for entity_id in candidates:
                if is_usable(self._hass, entity_id):
                    return entity_id
        return None

    def _age_s(self, entity_id: str | None) -> float | None:
        state = self._hass.states.get(entity_id) if entity_id else None
        if state is None:
            return None
        return (dt_util.utcnow() - state.last_changed).total_seconds()

    def _float(self, entity_id: str | None) -> float | None:
        return get_float_state(self._hass, entity_id) if entity_id else None

    def read(self) -> tuple[Reading, str | None, str | None]:
        supply_entity = self._role(ROLE_SUPPLY_TEMP)
        reference_entity = self._reference_entity(supply_entity)
        freqs = [
            self._float(self._role(role))
            for role in (ROLE_COMPRESSOR, ROLE_COMPRESSOR_2)
        ]
        known = [f for f in freqs if f is not None]
        reading = Reading(
            supply=self._float(supply_entity),
            reference=self._float(reference_entity),
            flow=self._float(self._role(ROLE_FLOW_RATE)),
            heat_w=self._float(self._role(ROLE_TOTAL_POWER)),
            boiler_w=self._float(self._role(ROLE_BOILER_HEAT)),
            running=tuple(f > 0 for f in known) if known else None,
            reference_age_s=self._age_s(reference_entity),
        )
        return reading, supply_entity, reference_entity

    # -- de tik ------------------------------------------------------------

    @callback
    def _async_tick(self, _now=None) -> None:
        reading, supply_entity, reference_entity = self.read()
        pair = (supply_entity, reference_entity)
        if reading.supply is not None and reading.reference is not None and pair != self._pair:
            # Andere sensoren, ander verschil: de oude monsters zeggen niets meer.
            if self._pair is not None and any(self._pair):
                _LOGGER.info(
                    "Aanvoersensorcontrole: bron gewisseld van %s naar %s, "
                    "opnieuw begonnen", self._pair, pair,
                )
            self._pair = pair
            self.tracker = OffsetTracker()
            # Het oordeel hoorde bij het oude paar; met de monsters gaat ook
            # de melding weg, tot het nieuwe paar zelf genoeg zegt.
            self._withdraw()
        if self.tracker.observe(dt_util.utcnow().timestamp(), reading):
            self._store.async_delay_save(self._data_to_save, 1800)
        self._async_evaluate()

    def _data_to_save(self) -> dict:
        return {
            "supply_entity": self._pair[0] if self._pair else None,
            "reference_entity": self._pair[1] if self._pair else None,
            "samples": self.tracker.as_list(),
        }

    @callback
    def _async_evaluate(self) -> None:
        from homeassistant.helpers import issue_registry as ir

        offset = self.tracker.offset()
        if offset is None:
            # Geen oordeel meer (stilgevallen referentie, kalibratiesprong):
            # dan ook geen melding.
            if self._reported is not None:
                self._withdraw()
            return
        low = offset < 0
        raise_k = RAISE_BELOW_K if low else RAISE_K
        clear_k = CLEAR_BELOW_K if low else CLEAR_K
        if abs(offset) >= raise_k:
            # Alleen bij openen of een merkbaar ander getal: de issue-registry
            # schrijft elke wijziging naar schijf, en dit loopt elke minuut.
            if self._reported is not None and abs(offset - self._reported) < 0.05:
                return
            hours = len(self.tracker.samples) * SAMPLE_SPACING_S / 3600
            ir.async_create_issue(
                self._hass,
                DOMAIN,
                self.issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=ISSUE_TRANSLATION_KEY_LOW if low else ISSUE_TRANSLATION_KEY,
                translation_placeholders={
                    "supply_entity": self._pair[0] or "?",
                    "reference_entity": self._pair[1] or "?",
                    "offset": f"{offset:+.2f}",
                    "hours": f"{hours:.0f}",
                    "clear": f"{clear_k:.1f}",
                },
            )
            if self._reported is None:
                _LOGGER.warning(
                    "Aanvoersensor %s wijkt %+.2f K af van %s",
                    self._pair[0], offset, self._pair[1],
                )
            self._reported = offset
        elif abs(offset) < clear_k:
            self._withdraw()

    @callback
    def _withdraw(self) -> None:
        from homeassistant.helpers import issue_registry as ir

        ir.async_delete_issue(self._hass, DOMAIN, self.issue_id)
        self._reported = None
