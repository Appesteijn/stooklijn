# Quatt Stooklijn — vastgestelde principes

Dingen die al eens zijn uitgezocht en niet opnieuw ter discussie horen te
staan. Wie hiervan wil afwijken, meet eerst en past dan dit bestand aan.

## Warmtevermogen niet over een uur middelen als je een model leert

Een uurgemiddelde van het vermogen bewaart de energie, maar gooit weg wanneer
die energie binnenkwam:

```
30 min × 5 kW + 30 min × 0 kW  →  gemiddeld 2,5 kW
60 min × 2,5 kW                →  gemiddeld 2,5 kW
```

Twee verschillende uren, maar hetzelfde getal. Voor alles wat traag is (de
bouwmassa, τ ≈ 100 u) maakt dat niet uit. Voor alles wat in minuten tot uren
reageert wel. Dan gaat het mis:

- **Knikdetectie**: defrosts verdunnen het uurgemiddelde in de koude zone
  (45 min × 5,5 kW + 15 min defrost → 4,1 kW), waardoor de knik te warm
  uitkomt. Filteren lost het niet op. Zie `KNEE_DETECTION_IMPROVEMENTS.md`.
- **2R2C-model**: de snelle knoop (`Ci`, `Hm`, `alpha`, τ_snel van een paar
  uur) is alleen te leren als de timing binnen het uur zichtbaar is. Het
  model leert daarom op de vijfminutenmetingen uit `highres_log`
  (`FIT_DT_HOURS` in `analysis/model_benchmark.py`).

Uurwaarden zijn wél goed voor:

- **toetsen en plannen**: de MPC plant per uur, dus modellen worden per uur
  gescoord (`DEFAULT_DT_HOURS`). Dat het model fijner leert dan het getoetst
  wordt is de bedoeling, en kan omdat de discretisatie exact is.
- **het 1R1C**: dat leert per uur, één stap vooruit, met één warmtebuffer.
  De timing binnen het uur doet er voor dat model niet toe, de energie wel.
  Daarom leert het sinds v0.10.7-beta.6 van het **uurgemiddelde** uit het
  5-minutenlogboek (warmtepomp + ketel), met de momentopname op de timertik
  als terugval als het logboek te weinig monsters heeft. Op een huis met
  alleen een warmtepomp maakte dat niets uit (oktober 2026: stabiele blokken,
  ±5% binnen het uur, +27 W verschil). Een bijspringende ketel stookt in korte
  stoten, en die mist een momentopname of telt hij als een heel uur.
  Nagebootst (21-11-2026, radiatorhuis met ketel): momentopname 3 van de 20
  modellen online, uurgemiddelde 16.

## Het huismodel rekent met warmtepomp plus ketel

Net als de warmteverliesanalyse (`totalHeatPerHour` = warmtepomp + ketel).
Rekent het huismodel alleen met de warmtepomp, dan ziet het bij een hybride
de kamer opwarmen zonder warmte, en verklaart het dat met een negatieve C en
een te grote zonnewinst (Tweakers 21-11-2026: C −674 Wh/K, g 25,7).
Nagebootst met een onzichtbare ketel: C negatief bij 20 van de 20
vloerverwarmingshuizen. De ketelmeting van Quatt bevat geen tapwater (op het
gemeten huis de hele zomer van 2025 precies 0).

Wat dit níét oplost: vloerverwarming met een bijspringende ketel. De warmte
gaat eerst de dekvloer in, en het 1R1C kan die vertraging niet uitdrukken;
in de nabootsing bleef C ook met uurgemiddelde en ketel een factor 3 te hoog
of werd hij negatief. 5-minutendata helpt daar niet bij een fit van één stap
vooruit (C 70.700 tegen 69.400 uit uurdata, echt 23.000). Dat is werk voor
het 2R2C. Een model dat zo ontspoort (C ≤ 0, of NaN in θ) begint opnieuw
(`OnlineRCModel.is_broken`), bij het laden en na elke uurupdate. Tijdens bedrijf
vanaf de warmteverliesanalyse; bij het laden nog niet, want de analyse draait
pas na de platforms. Dan zijn het de standaardwaarden, en komen de ankers bij
de eerste analyse (`_handle_coordinator_update`).

Geschiedenis: dit stond al vast voor de knikdetectie, maar raakte zoek. In
v0.10.3 rekende de modelvergelijking "bewust op uurgemiddelden". Dat is op
15-10-2026 teruggedraaid.

## Het 1R1C heeft een constante warmtewinst nodig

Zonder term voor constante winst (`θ₄ = P_c/C`) klopt de warmtebalans in het
stookseizoen niet: het balanspunt ligt 3–4 K onder de kamertemperatuur, dus er
komt ~1 kW binnen die het model niet kent. Het U-anker houdt U vast, dus de
fout belandt in C. Gemeten in oktober 2026: C van 10.700 naar 7.400 Wh/K in
tien dagen. Nagespeeld met de echte RLS-toestand uit `.storage`: met P_c blijft
C staan en komt P_c zelf op ~1.050 W. Ook 's nachts, dus het is geen zon.

- P_c krijgt één startwaarde uit het balanspunt. Vanaf nul leert RLS hem te
  traag en zakt C intussen toch (`test_vastleggen_zonder_startwaarde_te_traag`).
- θ₄ niet bevriezen in uren zonder warmtevraag. Zijn regressor (dt) is nooit
  nul, en de oude blokupdate van `RLSEstimator` ontregelde P dan. Uitgeprobeerd:
  op het koude-starthuis liep C negatief. Met de huidige update (zie
  "Bevriezen in de RLS" hieronder) is dat niet opnieuw geprobeerd.
- **P_c komt uit de laatste 14 stookdagen** (`analysis/recent_gain.py`, sinds
  v0.10.7-beta.42): U × (kamer − buiten) − warmte − g × zon. De seizoenswaarde hieronder
  is de terugval (< 7 stookdagen in 21 dagen, of een uitkomst buiten bereik).
  Reden: op het testhuis was P_c in november 758 W, in december 100–250 W; het
  vaste anker (~860 W) duwde C omhoog vanaf elke startwaarde. Nagespeeld op het
  logboek (15-10 t/m 26-12-2026, start C 12.000), 12u-fout nov / dec, C eind:
  vast 0,37 / 0,35 K, 29.300; 14 dagen 0,39 / 0,25 K, 20.800. Venster 7, 21 en 28
  dagen scheelt weinig. Slechter: zon niet aftrekken (oktober 0,63 tegen 0,46 K)
  en half terugtrekken naar de seizoenswaarde (december 0,29 K).
  C kruipt nog steeds omhoog: de kamer is te vlak om hem te meten. In december
  wint "niets doen" (0,17 K) ook nu nog van het 1R1C.
- **Geen nieuwe waarde uit de stookdagen: de laatste vasthouden**, hoogstens
  `P_C_HOLD_DAYS` (30) dagen (`OnlineRCModel.hold_recent_p_c`, bron
  `laatste stookdagen, vastgehouden`). Analyse 28-12-2026: in het tussenseizoen
  schommelt het aantal stookdagen rond de grens van 7, en de seizoenswaarde
  ligt dan ~1,3 kW anders; nagebootst (sep–jun) gaf terugspringen een 12u-fout
  van 0,30/1,03 K in mei/juni, vasthouden 0,10/0,09. Op het logboek
  (15-10 t/m 28-12) gelijk aan beta.42. Een bronwissel komt in het log.
- **De terugval trekt de zon níét af.** De analyse van 28-12 vermoedde dat de
  seizoenswaarde de zon dubbel telt (het balanspunt bevat hem, het 1R1C telt
  hem apart), zoals bij het 2R2C. Op het logboek (15-10 t/m 28-12, start C
  12.000) was "min g × zon van de stookdagen" slechter: 12u-fout okt/nov/dec
  0,85/0,49/0,34 tegen 0,68/0,40/0,32 K, en in december 37 % online tegen 85 %.
- **Terugval: P_c vast op de warmteverliesanalyse** (sinds v0.10.7-beta.2):
  P_c = U × (mediaan kamer 14 d − balanspunt), bijgewerkt bij elke analyse,
  net als het U-anker. Vrij geleerd (θ₄ = P_c/C) groeide P_c in watt mee met
  C: 1.406 W tegen ~970 W uit het balanspunt, en het 1R1C voorspelde de kamer
  na 12 uur 0,7 °C te warm (slechter dan niets doen, 0,494 tegen 0,461 K).
  Nagespeeld met de echte RLS-toestand en het logboek (23-10 t/m 20-11-2026):
  met anker C stabiel 12.000–14.700 Wh/K, U 283–287, testfout 0,409 K;
  zonder anker zwierf C van 6.600 tot 18.300 en U van 235 tot 377, testfout
  0,662 K. Met anker telt P_c als bekende warmte in de regressor van θ₃ en
  heeft θ₄ géén regressor (x[3] = 0, waarde 0, kruiscovarianties op nul). Voor
  θ₄ is dat iets anders dan het bevriezen hierboven. **Maar de regressor van θ₃
  wordt daardoor `dt·(Q + P_c)`, en die is nooit nul**, ook niet in de uren
  waarin θ₃ bevroren staat. Tot 21-11-2026 stond hier dat er met anker
  "niets is met een regressor die nooit nul is"; voor θ₃ klopte dat niet. Zie
  de volgende sectie. `seed_constant_gain` heeft sinds `a5f558f` geen
  aanroeper meer: een installatie zonder balanspunt krijgt geen anker en leert
  P_c vanaf nul (en dus te traag, zie hierboven). Bewust zo gelaten tot er zo'n
  installatie is om op te meten.
- Met anker telt θ₄ **niet** mee voor de convergentie (`_n_updates_min`). Zijn
  teller loopt niet op, en in v0.10.7-beta.2 bleef een nieuw model daardoor
  voorgoed op `batch_fallback` (`TestConvergentieMetAnker`).

## Bevriezen in de RLS houdt P geldig (Schmidt-Kalman)

`RLSEstimator.update` met `frozen` zet de gain van de bevroren parameters op
nul, maar telt hun onzekerheid mee in de gain van de rest, en werkt P als
geheel bij in de Joseph-vorm. De vergeetfactor werkt alleen op het actieve
blok, zodat P[2,2] in een zomer niet opblaast (de reden om θ₃ te bevriezen).

De oude blokupdate werkte alleen `P[actief, actief]` bij en liet de
kruistermen staan. Dan is P geen covariantie meer, kan `λ + x'Px` negatief
worden, en krijgt de gain het verkeerde teken zodra de parameter weer
meedoet. Gevonden in een externe analyse (21-11-2026) en nagespeeld op het
echte 5-minutenlogboek (08-09 t/m 21-11-2026), jong model met beide ankers:

| start | oud: uren P indefiniet / online / 12u-fout | nieuw |
|---|---|---|
| 08-09 | 5 / 54% / 0,83 K | 0 / 54% / 0,56 K |
| 15-10 | 373 / 1% / 6,4 K (eind-g 58,7) | 0 / 89% / 0,40 K |
| 01-11 | 131 / 89% / 0,65 K | 0 / 90% / 0,51 K |

Het draaiende model (toestand 26-10) merkte er in vier weken niets van; de
P van 21-11 was nog positief-definiet, met een kleinste eigenwaarde van
3,9e-11. Op een synthetisch herfsthuis werd een rijp model met de oude update
na ~1.850 uur indefiniet, vooral in weken met veel uren onder de ankerdrempel
(het voorjaar). Een P die al indefiniet is opgeslagen, wordt bij het laden
hersteld (`repair_covariance`).

Wat níét werkt:

- **θ₃ met anker gewoon niet bevriezen.** Op echte data vanaf 08-09 liep C
  naar nul; vanaf 15-10 ging het wel goed.
- **Alleen de kruistermen consistent bijwerken**, met θ zoals in de oude
  blokupdate (de onzekerheid van θ₃ telt dan niet mee in de gain). P bleef
  geldig, maar op het herfsthuis met beide ankers eindigden 3 van de 20
  modellen goed, tegen 20 van de 20 met Schmidt-Kalman.

Tests: `tests/test_rls_covariantie.py`.

## Op vijfminutendata niet één stap vooruit fitten

Het gevolg van de vorige regel. De kamertemperatuur komt in 0,01 K binnen
maar flakkert ±0,015 K, ongeveer evenveel als de kamer per vijf minuten
opwarmt. Een eenstapsfit leest die ruis als snelle dynamiek. Op een
synthetisch huis met blokverwarming kwam τ_snel daardoor op 1,1 u uit in
plaats van 3,6 u. Fit daarom over `FIT_HORIZON_HOURS` (6 u) vooruit. De tabel
staat in `analysis/thermal_model_2r2c.py`, de test in `TestFithorizon`. Dat de
poort (`fit_and_score`) de horizon ook echt doorgeeft, bewaakt
`TestPoortBedrading`; de standaardwaarde van `fit()` is 1, dus een vergeten
argument valt stil terug op de eenstapsfit.

## De vooruitblik rekent elk uur zoals het advies

Uur +0 is het advies van nu, met en zonder huismodel. Beide paden gebruiken
`advice_demand`: `simulate_advice_forward` met de kamer uit het 1R1C,
`advice_forward_without_model` zonder (v0.10.7-beta.4). Geef de terugval geen
eigen berekening: tot beta.4 rekende hij met de stooklijn, zon eraf, zonder
inhaalterm of capaciteitsgrens, en een gebruiker las de lege "T binnen"
naast een afwijkend +0 als "de aansturing negeert de kamer". Zonder huismodel
telt de inhaalterm alleen in uur 0: hoe snel een tekort verdwijnt hangt van C
af, en een aangenomen C zit bij een zwaar huis al gauw een factor 2 mis.

## Een negatieve zonnewinst is een waarschuwing, geen ruis om weg te poetsen

Een negatieve g betekent vrijwel altijd dat de hele 1R1C-fit niet klopt, niet
alleen de zonnewinst. Laat `G_MIN = 0` in `_params_sane` het model dus naar de
batch-terugval sturen, ook als U en C binnen hun grenzen liggen. Bewaakt door
`TestNegatieveZonnewinst` (tot 22-11-2026 slaagden alle tests met `G_MIN = -5`).

Uitgezocht op 21-11-2026 (Tweakers: g = −1,96 na 73 uur, U 257 en C 13.280,
model op de terugval). Op een nagebootst novemberhuis (80 jonge modellen, 14
dagen, kamerruis ±0,015 K) hadden de uren met g ≥ 0 een mediaanfout van 2% op
U en 7% op C. In elk uur met −2 ≤ g < 0 zat U er 119% en C 59% naast, binnen de
grenzen. Een plausibele U zegt weinig: in uren zonder warmtevraag staat U
vast op de warmteverliesanalyse.

Wat níét werkt, alle drie geprobeerd:

- **g bij gebruik als 0 tellen** (`max(0, θ₂)`). Dat haalt de waarschuwing
  weg en zet precies de slechte modellen online: vooruitblik,
  prijsverschuiving en de veilige uitlooptijd, die als comfortgrens voor
  sturing van buitenaf bedoeld is.
- **θ₂ in de RLS op nul zetten** zonder P mee te nemen, samen met g 's nachts
  bevriezen: het koude-starthuis van `TestOnlineRCModel` ontspoorde (U
  −477 W/K, C negatief).
- **Alleen 's nachts bevriezen of alleen de ondergrens**: geen verbetering op
  het novemberhuis.

Het echte probleem is dat een jong model in november onstabiel leert. Een
belangrijke oorzaak bleek de covariantie-update (zie "Bevriezen in de RLS"),
opgelost in v0.10.7-beta.7; of het Tweakers-geval daarmee verklaard is, is
niet bewezen (de nabootsing gaf één keer g −2,37 na 73 uur). Wie
daaraan werkt, speelt eerst na op echte data (RLS-toestand en logboek uit
`.storage`), niet alleen synthetisch.

## Namen voor gebruikers staan op één plek

De stuurbronnen heten *Buitentemperatuur*, *Buitentemperatuur + kamer* en
*Huismodel + kamer* (`SOURCE_NAMES` in `const.py`, ontwerp 22-11-2026). De
interne waarden `stooklijn`, `mpc` en `1r1c` blijven, net als de entity-ID's:
daar hangen opgeslagen opties, het dashboard en automations aan. Kaarten lezen
de naam uit een attribuut (`bron_naam`, `advies_bron_naam`), niet uit een eigen
tabel. `tests/test_namen.py` houdt de keuzelijst in vier talen gelijk aan de
tabel en weert de oude woorden uit dashboard en `nl.json`.

Het sturingseffect bewaart per dag de sleutel (`max_water=mpc;sound=uit;demand=0`),
niet de naam. Tot beta.8 werd de tekst bewaard, en dan splitst een hernoeming
elke instelling in twee groepen. Wie een naam verandert, hoeft daar dus niets
voor te migreren; wie de sleutel verandert wel (`migrate_config`).

## Het 2R2C mag pas rekenen als het ook de afkoeling kent

Vrij gefit voorspelt het 2R2C de kamer twaalf uur vooruit goed, maar zijn
opslag (Ci, Cm) is niet te bepalen en hij kent de afkoeling bij een
stilstaande pomp niet: in november staat de pomp geen uur uit. Nagespeeld op
het logboek van 08-09 t/m 22-11-2026 (32 stookloze vensters van vier uur,
allemaal september en oktober): gemeten −0,25 K; 1R1C fout −0,04, vrij 2R2C
+0,25 (nauwelijks afkoeling), 2R2C met ankers en afkoelgewicht +0,06
(spreiding 0,13 tegen 0,20 bij het 1R1C).

- **U vast op de warmteverliesanalyse** kost niets (12 u: 0,262 tegen 0,266 K).
- **De totale gratis warmte vast**, niet P_int alleen: P_int = gratis − g·zon.
  P_int als constante vastzetten telt de zon dubbel en kostte 7–16 %.
  **Gratis warmte en zon komen uit de stookdagen van het fitvenster zelf**
  (`anchors_from_rows`, U × (kamer − buiten) − warmte), niet uit het balanspunt
  met de zon van de laatste 14 dagen. Dat laatste trok in december de
  decemberzon (15 W/m²) af van een balanspunt dat de zon van het hele venster
  bevat (42 W/m²): live 28-12-2026 P_int 682 W, 12 u vooruit +0,155 K te warm.
- **Vooruitrekenen met P_int uit de laatste stookdagen** (`current_p_int`, in
  `params` en `params_use`; de geleerde waarde in `P_int_fit`). De fit, de
  toetsen en de afkoeltoets houden de geleerde P_int: die hoort bij hun
  periode. Nagespeeld op het logboek (28-12-2026; fit op alles vóór de week,
  vier weken december, 12 u vooruit, RMSE / afwijking): oud 0,312 / +0,24 K;
  anker uit het venster 0,265 / +0,19; plus P_int uit de stookdagen 0,205 /
  +0,07. Ook het fitanker uit de laatste 14 stookdagen voorspelde zo goed
  (0,198), maar duwde P_int in de fit op zijn ondergrens 0 en g naar 15,9: dan
  dwingt het anker niets meer af. Hele logboek: weggehouden 0,213 → 0,203 K,
  omgedraaid 0,186 → 0,172 (poort nog dicht).
- **Stookloze vensters wegen extra** (`COOLING_WEIGHT` 0,5).
- **Goedkeuring voor gebruik** (`Comparison.approved`) vraagt de gewone toets,
  de toets met de weken omgedraaid, een fit op het hele logboek, en een
  afkoeltoets: minstens 10 vensters, gemiddelde fout ≤ 0,10 K én ≤ 15 % van
  de gemeten daling (ondergrens 0,03 K), en niet slechter dan het 1R1C. De
  relatieve grens kwam erbij na beta.9: live haalde het 2R2C de vaste 0,10 K
  met +0,068 K op −0,248 K (27 %), en gaf een uitlooptijd van 237 minuten
  tegen 145 bij het 1R1C. Pas dan rekent de driftgrens met het 2R2C; de
  veilige uitlooptijd rekent met beide en neemt de kortste. De kamerlijnen (vooruitblik en prijsverschuiving) tonen al eerder een
  2R2C, de fit die de poort haalde, ter informatie; na goedkeuring rekenen ze
  met dezelfde parameters als de driftgrens (`params_use`). Een goedkeuring
  vervalt na 48 uur zonder nieuwe meting (`_approved_for_use`). Het advies
  rekent met de warmteverliesanalyse, niet met het 2R2C.
- Een installatie die in de winter begint, heeft geen stookloze vensters; dan
  blijft het 1R1C staan tot het tussenseizoen. Dat is de bedoeling.

## Aanvoer uit vermogen: het afgiftemodel, behalve nu met draaiende pomp

`analysis/emitter.py`: `P = k·(T_gem − T_kamer)^n`, eens per etmaal uit de
uurgemiddelden van de recorder. Gemeten op het testhuis (november 2026, getoetst
op andere weken dan geleerd), benodigde aanvoer:

| methode | gem. fout | gem. afwijking |
|---|---|---|
| retour van dit uur | +0,01 K | 0,09 K |
| afgiftemodel | ±0,1 K | 0,42–0,45 K |
| retour van vier uur eerder | −0,11 K | 0,61 K |
| vaste retour 28 °C / 800 l/u | +1,79 K | 1,83 K |

Dus: het advies van nu met draaiende pomp blijft op de gemeten retour; al het
andere (uren vooruit, stilstaande pomp, stooklijnpunten) rekent met het
afgiftemodel. De exponent wordt gekozen op de fout in de aanvoer, niet op
log-vermogen.

De COP op aanvoertemperatuur is uit de meting niet te leren: de aanvoer volgt
de stooklijn (een fit op buiten én aanvoer gaf een verkeerd teken). De
prijsverschuiving gebruikt daarom de verhouding van twee Carnot-waarden ten
opzichte van de vlakke reeks (`cop_supply_factor`). Beide vermogens worden
eerst geklemd op het minimumvermogen: daaronder pendelt de installatie op dat
minimum, met de aanvoer die daarbij hoort. Alleen de referentie klemmen gaf een
restje onder het minimum een COP-bonus (review 22-11: 30 % besparing op een
zachte dag, 0 % zonder aanvoer-COP); geen van beide klemmen strafte een blok op
het minimum af tegen een vermogen dat de installatie niet kan leveren.

## Ontdooiingen horen niet in het advies (ReturnHold)

Het advies van nu rekent op de gemeten retour (zie hierboven, 0,09 K). Rond een
ontdooiing klopt die aanname niet: de warmtepomp koelt zelf het water, dat komt
~3 minuten na het einde als retour terug (testhuis: dieptepunt 2,4 K onder de
waarde ervoor, mediaan; bij twee units tegelijk 5 K) en herstelt in 20–40
minuten. `ReturnHold` (`helpers.py`) houdt dan de hoogste retour van de tien
minuten ervoor vast, en rekent nooit lager dan gemeten.

- **Herkennen op vermogen én vlag.** Thermisch vermogen < −1000 W ving op het
  testhuis 128 van 128 ontdooiingen zonder valse melding (−500 W: 2 vals,
  −100 W: 30, stilstand en opstarten). De Quatt-vlag (`hp1.computedDefrost`)
  stond op hetzelfde huis een week lang uit, OpenQuatt meldde ze wel. Dus
  alle vlaggen tellen, niet één winnaar, en het vermogen erbij. De vlaggen
  zitten niet in de bronregistry: die rekent met getallen.
- **Herstel pas na de transittijd** (`DEFROST_TRANSIT_MIN`): vlak na het einde
  staat de retour nog op de oude waarde. Zonder die wachttijd zou het
  vasthouden daar meteen loslaten, vóór het koude water aankomt. Op het
  testhuis scheelde het in de nagespeelde dips weinig (p90 1,20 → 1,08 K met
  vlaggen); het is een vangnet voor een vlag die uitgaat voor de retour zakt.
- **Tijdens de ontdooiing mag de waarde nog omhoog.** De OpenQuatt-vlag gaat
  ~6 minuten vóór de omkering aan; live 24-11 steeg de retour in die minuten
  van 28,28 naar 28,40 en rekende het dal met 28,28. Alleen omhoog en alleen
  zolang er ontdooid wordt: koud water is altijd lager, en na het einde is een
  stijgende retour herstel. Naspeling: dip mediaan 0,30 → 0,23 K (met vlaggen).
- Losgelaten na 30 minuten zonder ontdooiing: 10 min liet een dip van 0,8 K
  staan, 30 min 0,2 K, 45 min 0,18 K bij meer vastgehouden tijd. Een duo dat om
  beurten ontdooit herstelt soms een uur niet; daarom hoogstens 90 minuten.
- Het afgiftemodel is hier geen alternatief: met draaiende pomp is het 0,4 K
  minder nauwkeurig, en een ontdooiing duurt maar 8 minuten.

## Net na een start: retour of afgiftemodel, het hoogste (`warming_up`)

Ook na een stilstand klopt "retour van nu" niet: eerst komt het water terug
dat in de leidingen stilstond. Tweakers 06-12-2026 (Duo, radiatoren,
aan/uit-thermostaat): na 4,5 uur stilstand retour 17,7 °C, advies 22,6, plafond
25, en de pomp stopte na één monster weer; vier schrijfrondes in twee dagen
landden zo kort na een start (25–30 °C tegen 34–38 ervoor en erna). De retour
trok daar in 60–90 minuten bij.

Daarom rekenen alle adviezen (stooklijn, MPC/1R1C, vooruitblik uur 0) de
eerste `STARTUP_WARMUP_MIN` (90) minuten na een start met het hoogste van de
retour en het afgiftemodel. Het hoogste: een retour die al hoger is telt
meteen. Een start telt na een **gemeten** stilstand (debiet onder
`MIN_FLOW_LPH`); een sensor die even `unavailable` geeft is geen stop.
**Draait de pomp bij de eerste meting na een herstart, dan telt dat ook als
start.** Tot beta.32 gold de start dan als onbekend en de retour als
bruikbaar; Tweakers 08-12-2026: HA herstartte terwijl de pomp aanging (retour
20,4), het advies schreef 29 °C, de CiC hing een half uur op 27–28 en de kamer
zakte 18,8 → 18,4. Draait de pomp al lang, dan kost het hoogste van de twee
hooguit de afwijking van het afgiftemodel (~0,4 K), 90 minuten na elke
herstart. Op een installatie waar de pomp blijft rondpompen geldt dat dus ook
alleen na een herstart. Tests: `tests/test_opstart_retour.py`.

## De capaciteitsgrens kapt alleen de inhaalterm (`cap_demand`)

De vriescurve (`slope_local`/`intercept_local`) is de bovenrand van de
uurgemiddelden onder de knik: wat de pomp ooit leverde, niet wat hij kan.
Ontdooiverdunning, stille modus en ons eigen waterplafond drukken hem, en een
plafond dat de pomp afknijpt leert zo zijn eigen te lage capaciteit. Onder de
koudste meting wordt hij lineair doorgetrokken. Tweakers 24-11-2026: helling
≥ 640 W/K (testhuis 374), bij −2,8 °C ≤ 2,5 kW tegen 4,2 kW verlies; tien uur
`advies_begrensd`, advies 31 → 26 °C, kamer 19,6 → 18,6 °C.

Daarom `min(totaal, max(capaciteit, stationair + 10·U·1 K))`: nooit onder het
warmteverlies plus de inhaalterm van de eerste kelvin tekort
(`CAPACITY_FREE_CATCHUP_K`). Kan de pomp het echt niet halen, dan levert hij
wat hij kan en kost een hoger advies bij een all-electric niets.

**Bij een hybride kost een hoger plafond wél iets.** De CiC laat de ketel
bijspringen als de aanvoer ver genoeg onder de max. aanvoertemperatuur blijft;
het plafond is daar ook een gasrem. Tweakers 29-11-2026 (verguldebarman): vraag
7,5 kW (4,6 verlies + 2,9 inhalen), pomp vol op ~5,9 kW ≈ capaciteit, aanvoer
43,6 tegen plafond 48. Dat gat (4,4 K) bleef onder de keteldrempel; met 50 met
de hand (6,4 K) sprong de ketel bij. Het advies klopte; alleen wil de een
sneller warm en de ander minder gas (ketelwarmte ~15 ct/kWh, uit de pomp ~9).

Daarom **niet** automatisch "geen plafond als de vraag boven de capaciteit
ligt". Dat leunt op de vriescurve, juist het getal hierboven dat onbetrouwbaar
is, en bij een hybride leert die van uren met ketelhulp een nog lagere
capaciteit: een lus die steeds vaker gas laat branden. De vraag bevat bovendien
de inhaalterm, en die schiet na elke nachtverlaging boven de capaciteit; de
ketel zou dan elke koude ochtend bijspringen. Wel gebouwd:

- de schakelaar `switch.quatt_warmteanalyse_max_aanvoertemperatuur_bijsturing`
  (met de hand uit = eigen waarde terug);
- de opt-in `ch_max_water_boiler_assist_k` (standaard 0 = uit): ligt de kamer
  al twee uur meer dan zoveel kelvin onder het setpoint, dan krijgt de knop
  zijn eigen waarde terug (`ChMaxWaterController._boiler_assist`). Op gemeten
  kamer en thermostaatsetpoint, nooit op de terugvalwaarde en nooit op de
  capaciteit. Eigen maximum tot het tekort onder de helft van de drempel zakt
  en minstens een uur, tegen pendelen. Het sturingseffect telt die uren als eigen stand
  (`ketelhulp`), dus BalanceBias leert er niet van.
  Stijgt de kamer met het eigen maximum in twee uur minder dan 0,1 K, dan
  stopt de ketelhulp en volgt vier uur geen nieuwe (Tweakers 01-12-2026: vijf
  uur eigen maximum tot een herstart). Op de kamer, niet op het tekort: het
  setpoint gaat 's ochtends omhoog.

Tot 25-11-2026 was de ondergrens alleen het verlies. Tweakers (Duo, kamer
0,9 K onder setpoint, vriescurve onder het verlies): de hele inhaalterm viel
weg, advies "buiten + kamer" = advies "buiten" (30,8 °C), plafond hield de pomp
op ~2 kW (halve kracht), kamer zakte 0,5 K in een nacht, en omdat het advies
begrensd was leerde `BalanceBias` niet. De lus van hierboven, nu ook nog met
de correctie uitgeschakeld. De vrije kelvin is gelijk aan
`BALANCE_BIAS_MAX_DEFICIT_K`: zolang de correctie mag leren, is het advies
nooit begrensd. Doorlopend in capaciteit en tekort; "geen grens als de
capaciteit onder het verlies ligt" gaf een sprong van 10·U·tekort waar de
curve het verlies kruist.

De grens zelf blijft nodig: hij is de vangrail tegen adviespieken bij een groot
tekort (nachtverlaging inhalen). Wat de lijn als capaciteit mag zeggen staat in
`freezing_capacity` (analysis/stooklijn.py), het enige pad via `_capacity_w`:

- **Niet doortrekken.** Kouder dan het koudste gemeten uur onder de knik
  (`capacity_min_temp`, na de uitbijterfilter) geen grens. Tweakers 24-11,
  tweede ronde: 832 W/K, knik 0,75 °C, nul bij −4,8 °C.
- **Gemeten ondergrens.** Een uur met P bij T' bewijst minstens P voor elke
  T ≥ T' (`measured_capacity_steps`, trap op `capacity_measured`). Slechte uren
  trekken niets omlaag, dus ook de terugkoppeling via ons eigen plafond niet.
  Testhuis, alleen november 2025: bij −3/−5 °C 4,1/2,9 → 4,3/4,3 kW (hele
  winter 5,6/4,9). Hele cache: −4/−6 °C 5,2/4,5 → 5,7/5,3 kW.
- **Geen stabiliteitsfilter.** `_filter_stable_hours` op de vriescurve getest
  op maandvensters: helling 577 → 518–536 W/K, nauwelijks verschil. Het
  probleem is het aantal uren per vak, niet halve uren.
- De Power House-kalibratie gebruikt de lijn nog rechtstreeks (snijpunt met het
  verlies); daar verandert niets.
- **De analyse draait elke ochtend** (`ANALYSIS_DAILY_HOUR`, 06:30), niet
  alleen bij het opstarten. Anders telt een nacht waarin de pomp meer liet
  zien pas na de volgende herstart mee (Tweakers 26-11-2026: ~5 kW geleverd
  bij −1 °C, `capaciteit_w` bleef 2,8 kW). De dagrun loopt via
  `async_scheduled_refresh`, niet via `async_refresh`: mislukt hij, of vindt hij
  geen stookdata, dan blijft de vorige analyse staan. Een mislukte
  `async_refresh` zet `last_update_success` op False, en dan is ook het
  MPC-advies onbeschikbaar.

## De warmteverliesanalyse leert ook van dagen tegen ons eigen plafond

Vermoeden (analyse 08-12-2026, §1): op een dag waarop ons max-water-plafond de
pomp afknijpt, ligt de geleverde warmte onder de vraag, trekt de dag de lijn
omlaag, en wordt het plafond nog lager. Gemeten op de diagnose-exports
(28-12-2026, 66 dagen van 4 installaties met CiC-sturing; afwijking van de
dag tegen U × graaddagen uit het sturingseffect, mediaan):

| max-water aan, tijd tegen het plafond | dagen | afwijking | kamer |
|---|---|---|---|
| < 10 % | 13 | −3,8 % | −0,08 K |
| 10–30 % | 19 | +6,2 % | −0,06 K |
| ≥ 30 % | 14 | +12,5 % | −0,13 K |

Begrensde dagen liggen **boven** de lijn: het plafond grijpt in op dagen met
veel vraag (inhalen na een koude nacht). Ze weglaten trekt de lijn verder
omlaag. Daarom geen filter in `calculate_heat_loss`. Wie dit opnieuw wil
toetsen: `tegen_max_aanvoer_pct` en `graaddagen` staan per dag in de
attributen van het sturingseffect, dus in elke diagnose-export.

## De oude standaardbron van max-water wordt gemeld, niet stil omgezet

`_async_pin_ch_max_water_source` zet een installatie van vóór beta.9 met
max-water aan en zonder opgeslagen bron vast op *Buitentemperatuur*, zodat de
knop na de update niet ongemerkt anders stuurt. Dat bleef stil en voorgoed:
zo'n installatie mist de kamerterm, de inhaalterm en `BalanceBias` (analyse
08-12-2026, §2). Daarom een melding onder Reparaties
(`_async_check_legacy_source`, `repairs.LegacySourceRepairFlow`) zolang
max-water aan staat op *Buitentemperatuur*: overstappen of houden. Of de bron
vastgezet of bewust gekozen is, valt niet meer te zien; "houden" bewaart
`ch_max_water_legacy_source_ack`, en de optiestroom geeft die vlag door (hij
staat niet in het formulier). Niet automatisch omzetten: dat is precies wat de
vastzetting moest voorkomen.

## Een blijvend tekort werkt het I-deel weg (`BalanceBias`)

De inhaalterm is een P-regelaar (10·U per K). Zit het warmteverlies te laag
geschat, dan blijft er een vaste afwijking van fout / (11·U) staan; Tweakers
24-11-2026: 0,38 K, vijf uur stabiel. `BalanceBias` telt het tekort op
(`bias += 10·tekort·dt/Ti`) en schuift het balanspunt in `_heat_loss_line`, dus
ook de vooruitblik en het voorspellende advies rekenen ermee.

- **Ti = 48 u.** Regelkring 1R1C met PI: ζ = U(1+N)/(2·√(N·U·C/Ti)). Zware
  vloer (U 219, C 30 kWh/K): ζ 1,0 bij 48 u, 0,7 bij 24 u. Met de 2R2C-vloer
  is de werkelijke kring trager; daarom de ruime keuze. Nagespeeld in
  `TestRegelkring`: geen doorschieten.
- **Alleen leren als max-water op dit advies stuurt.** Stuurt het advies
  niets, dan komt een tekort niet van het advies, en loopt een integrator tot
  zijn grens. Dat is de stand `mpc`, en ook `1r1c_terugval`: zolang het
  huismodel niet online is, geeft de bron `1r1c` dit advies door, mét de
  correctie (tot beta.32 leerde hij daar niet; analyse 08-12-2026, §3e). Met
  het huismodel online rekent het advies zonder correctie, en leert hij niet.
  Ook niet bij begrensd advies, een tekort > 1 K, of binnen drie uur na een
  setpointwissel (nachtverlaging inhalen).
- **Setpoint en wisselmoment worden bewaard** (`BalanceBias.state`), niet
  alleen de bias. Tot beta.14 telde de eerste tik na elke herstart als
  setpointwissel: drie uur niets leren na elke update of herstart. Alleen
  zonder bewaard setpoint (eerste start, oude opslag) wacht hij één keer.
- Grens ±3 K. Op het testhuis (22–24-11, twee dagen setpointkolom) gemiddeld
  tekort 0,05 K, 's nachts 0,13–0,23 K; een opengelusde naspeling zegt niets
  over de gesloten kring, dus effect daar nog niet gemeten.

## De PV-schaal: eigen monsters, dan bewaard, dan aangevuld, dan boven 10°

Gemeten zon komt uit PV-vermogen gedeeld door een schaal (W per W/m² op het
paneel bij heldere hemel), het 97e percentiel over momenten met de zon boven
15° (`estimate_pv_scale`, minstens 100). In een venster van 30 dagen haalt dat
op 52° NB begin januari 53 momenten, in Groningen geen. Daarom
(`measured_ghi`, v0.10.7-beta.11), in deze volgorde: de eigen
vijfminutenmonsters boven 15°; de laatste schaal die zo bepaald is (per
zonnesensor, `.storage`); met de uuraanvulling erbij boven 15°; idem boven 10°.
Alleen de eerste wordt bewaard.

**Niet ijken op de uuraanvulling.** Een uurgemiddelde, lineair geïnterpoleerd,
vlakt de dag af: per monster op heldere momenten 0,92× de echte waarde, op
donkere 1,36×. Het percentiel pakt de heldere, dus de schaal komt te laag uit
en alle gemeten zon te hoog. Testhuis 13–23-11-2026, dezelfde monsters: 4,32
uit de aanvulling tegen 4,59 uit de vijfminutenstatistiek van de recorder
(−6 %). Live stond 4,18 (1.530 van 1.643 monsters aangevuld); uit de eigen
monsters 4,73. Voor de straling zelf blijft de aanvulling in gebruik (beter
dan geen meting); hoe groot de fout per uur daar is, is niet gemeten.

Gemeten op het testhuis (20–23-11-2026, panelen 195°): 4,75 uit 10–15° tegen
4,74 boven 15°. Met de richting 15° verkeerd (180°): 5,07 tegen 4,76. Lage zon
is dus gevoeliger voor de richting; daarom gaat de bewaarde schaal voor.
Paneelrichting 180 of 195° maakte boven 15° nauwelijks uit (4,76 / 4,74),
dus de bewaarde schaal is niet aan de geleerde richting gekoppeld.

## Perioden ouder dan een week: langetermijnstatistiek, niet de ruwe historie

`state_changes_during_period` leest de ruwe recorderhistorie, en die wordt na
`purge_keep_days` (standaard 10) weggegooid. De gasperiode ligt per definitie
vóór de warmtepomp; GitHub #3 (purge 7 dagen) vond daardoor nooit gasdata.
`analysis/gas.py` leest nu eerst de uurstatistiek (`change` voor de meter,
`mean` voor de buitentemperatuur) en valt alleen terug op de ruwe historie bij
een sensor zonder `state_class`. `start` is in de Python-API een epoch in
seconden (de websocket geeft milliseconden). Wie een nieuwe historische
periode ophaalt: zelfde volgorde.

Twee dingen uit de tweede ronde van #3 (beta.15):

- **Alle temperatuursensoren samen, niet de eerste met data.** Per uur wint
  de eerste in de configuratievolgorde die een waarde heeft; de rest vult de
  gaten (`combine_first`). Een warmtepompsensor begint pas bij de installatie,
  dus overlapte hij alleen met de staart van de gasperiode: 27 dagen, 11 W/K
  tegen ~300 uit een Hue-sensor met een heel jaar.
- **Temperatuur in °C opvragen** (`STATS_UNITS` in `const.py`). Met
  `units=None` komt statistiek binnen in de eenheid waarin HA hem opsloeg, en
  een Hue-sensor kan °F hebben. Geldt voor elke `statistics_during_period`
  die temperatuur leest.

Dagstatistiek (`period="day"`) loopt van lokale middernacht tot lokale
middernacht; `start` van de dag van 20-11 is 19-11 23:00 UTC. Label met
`dt_util.as_local(...)`, en begin het venster op lokale middernacht. Met de
UTC-datum schoof `_async_fetch_recorder_daily` elke dag één dag terug (en
"vandaag" werd gisteren). Uurstatistiek heeft dit probleem niet.

## Een COP over meerdere dagen is warmte gedeeld door stroom

Niet het gemiddelde van de dag-COP's: dat laat een zachte dag met 5 kWh warmte
even zwaar tellen als een koude dag met 80 kWh. Testhuis (sep 2025 – nov 2026,
277 stookdagen): 3,98 als gemiddelde, 3,39 als warmte / stroom. Tweakers
25-11-2026 las "gemiddelde COP 4,06" naast een tabel die nergens boven 3,68
kwam. `cop_energy` + `seasonal_cop` (`analysis/utils.py`) zijn het ene pad,
voor de gemiddelde COP en voor de tabel per buitentemperatuur.

De tabel (`cop_at_temperature`) neemt de stookdagen binnen ±2,5 K, minstens 3,
met een gemiddelde temperatuur binnen 1,5 K van het label; anders geen waarde.
Niet interpoleren door losse dagen: `np.interp` gaf de COP van één toevallige
dag, telde dagen met COP 0 mee (testhuis 0,0 bij 15 °C) en trok de koudste dag
vlak door (Tweakers: drie keer 2,2 bij −10, −5 en 0 °C). De ketel hoort niet in
een COP: alleen `totalHpHeat`.

## Stroom en warmte per dag: OpenQuatt gaat voor op Quatt

De stroom van Quatt (cloud én CiC) is een schatting die bij hoog vermogen te
hoog uitvalt. Tegen de slimme meter op het testhuis (135 nachturen, november
2026, geen PV): netafname = basislast + a × WP-stroom gaf voor OpenQuatt
a = 0,997 met basislast 357 W, gelijk aan de nachten met de pompen uit
(354–365 W, september en oktober). Voor Quatt a = 0,837. Rond 800 W lopen ze
gelijk, bij 2 kW zit Quatt ~10 % te hoog. De warmte was gelijk (0,4 %). Over
het seizoen (48 stookdagen) scheelde de dag-COP daardoor alleen op koude dagen:
−5…2,5 °C 2,86 (OpenQuatt) tegen 2,63.

Wat eronder ligt is altijd Quatt, ook met de cloud uit: de cloud-cache (dagen
van toen hij aan stond), en daarna de recorder. Die tak kiest zijn sensoren op
bestaan (`async_resolve_entity`, Quatt-detectie eerst) en leest dus de
CiC-sensoren van de Quatt-integratie, terwijl het bronnenregister live
OpenQuatt gebruikt, tenzij warmte en stroom in de opties zijn ingesteld.
Testhuis: cloud uit sinds 27-08-2026 en de opties op de OpenQuatt-sensoren,
dus daar las de recorder al OpenQuatt en verandert stap 7 niets. Zijn
dag-COP's van vorige winter komen uit de cloud-cache (Quatt) en drukken de
koude kant van de COP-tabel.

Daarom legt `apply_openquatt_days` (`analysis/quatt.py`, stap 7) warmte en
stroom van OpenQuatt per dag over het samengevoegde resultaat:

- uit de **uurstatistiek** van "Total Heat Power" en "Total Power Input" (op
  firmwarenaam), alleen dagen met minstens 22 uur aan beide. Een dag met gaten
  houdt de Quatt-waarden;
- alleen **stookdagen**: OpenQuatt telt koelen apart, zijn warmte is op een
  koeldag 0 en de dag zou anders stilstand worden;
- de ketel blijft zoals hij was in de warmtevraag;
- heeft de gebruiker warmte of stroom op een andere sensor gezet, dan gaat dat
  voor (bijvoorbeeld een eigen kWh-meter).

Dagen van vóór OpenQuatt blijven Quatt-data. De koude kant van de COP-tabel
schuift dus pas mee naarmate er koude dagen met OpenQuatt bijkomen.

## De kamertemperatuur komt uit `room_value`, nooit rechtstreeks van de entity

Een thermostaat waar de zon op valt, meet zichzelf. Testhuis (november 2026):
de iSense liep op zonnige middagen tot +2,3 K op (uurgemiddelde +0,9) terwijl
drie andere sensoren in dezelfde kamer vlak bleven; OpenQuatt kneep de pomp
daardoor af (~4 kW minder) en het 2R2C leerde een te grote zonnewinst (g op de
grens) en een raamrichting van 135° bij ramen op ~180°. Zie
`KAMERSENSOREN_PLAN.md`.

Daarom kan de gebruiker extra kamersensoren opgeven (`indoor_temp_reference_entities`),
en leest alles in de integratie de kamertemperatuur via
`room_temperature.room_value` (advies, 1R1C, BalanceBias, meetlogboek,
sturingseffect, uitlooptijd, spiegelsensor). `test_niemand_leest_de_thermostaat_nog_zelf`
bewaakt dat. Zonder extra sensoren is het de thermostaat zelf, bit voor bit.

De regels, alle drie gemeten op het testhuis (2R2C 12 u, beide splitsingen):

- **De thermostaat blijft de bron, de referenties begrenzen alleen naar
  beneden**: `min(thermostaat, mediaan(referentie + verschil) + 0,3 K)`. Zon
  maakt alleen warmer, en het setpoint hoort bij de thermostaat. Een mediaan
  inclusief de thermostaat was slechter dan niets (0,287/0,274 tegen
  0,234/0,276); begrensd op midden + bewegingsmelder 0,217/0,214.
- **Vast verschil per referentie uit de nachturen** (0–6 u, 7 dagen): daar
  schijnt geen zon. Op bewolkte dagen was het verschil de hele dag gelijk.
- **Een referentie die zelf zon krijgt, telt in die uren niet** (`sun_hours`,
  zonnige min bewolkte uren ≥ 0,4 K, 14 dagen). Begrensd op de bench (zon
  10–12 u) werd het slechter dan zonder referentie (0,268/0,267). Helderheid
  per uur uit de zonnesensor, anders Open-Meteo (`async_hourly_clearness`).

Wat níét kan: met alleen de thermostaat zon op de sensor onderscheiden van een
kamer die echt snel opwarmt. Nagebootst: een licht huis met grote ramen gaf
5 van 5 keer dezelfde pieken als zon op de sensor; vormregels (steilheid,
snelle daling) maakten het testhuis slechter en hielden het lichte huis niet
tegen. Een melding zonder referenties moet dus neutraal zijn (plan, stap 2).

`highres_log` bewaart de thermostaat zelf in `t_indoor_raw` als er extra
sensoren zijn; `t_indoor` is dan de begrensde waarde.

**Het oude logboek wordt achteraf begrensd** (`RoomTemperature._async_backfill`,
`history_corrections`), één keer per set referenties. Het 2R2C leert van het
hele logboek (90 dagen), dus anders leert het nog maanden van de zon op de
sensor. Uit de uurgemiddelden van de recorder, met dezelfde regels als live en
elk uur alleen met wat er toen bekend was; de correctie van een uur gaat over
zijn vijfminutenmonsters, de thermostaat zelf naar `t_indoor_raw`. Andere
referenties: eerst terugdraaien (`restore_indoor`), dan opnieuw. Geen
referenties meer: terug naar de thermostaat. Testhuis (08-09 t/m 27-11-2026,
368 uur gecorrigeerd), 2R2C 12 u **getoetst op de begrensde kamer**, beide
splitsingen:

| zon in het model | geleerd op ruw | geleerd op begrensd |
|---|---|---|
| horizontaal | 0,220 / 0,258 K | 0,194 / 0,183 K |
| op de ramen (180°) | 0,202 / 0,274 K | 0,202 / 0,206 K |

g van 14–20 naar ~11. Vergelijk niet de fout op ruw met de fout op begrensd:
"niets doen" zakt mee (0,461 → 0,343 K), want het doel zelf wordt rustiger.

## Zon in het 2R2C: horizontaal, niet op de ramen

Van v0.10.6-beta.12 tot beta.19 rekende de modelvergelijking ook een 2R2C met
de gemeten zon (PV) op de ramen, met een raamrichting die geleerd werd uit vijf
kandidaten (of opgegeven, beta.18). Die variant won alleen door de zon op de
thermostaat (zie hierboven). Op het begrensde logboek (testhuis, 12 u, beide
splitsingen, alles geleerd en getoetst op de begrensde kamer):

| zon in het model | fout |
|---|---|
| Open-Meteo, horizontaal (de hoofdvergelijking) | 0,194 / 0,183 K |
| PV-gemeten, horizontaal | 0,181 / 0,200 K |
| PV-gemeten, op de ramen (180°) | 0,202 / 0,206 K |

135° en 180° gelijk: de richting is niet te leren. Daarom is de variant er in
beta.20 uit, met de optie `window_azimuth` en tien extra fits per meting. De
zonnesensor blijft voor de helderheid per uur (zonuren per kamersensor) en de
toets van de zonverwachting. `solar_geometry.window_irradiance` staat er nog,
zonder aanroeper. Wie de ramen terug wil: eerst meten, in het voorjaar
(hogere zon, en dan verschilt verticaal glas het meest van horizontaal), op
een begrensde kamertemperatuur.

## De schaduwvoorspelling bewaart momenten, geen voorspellingen

`analysis/shadow_forecast.py` (MPC_ZON_PLAN.md, stap 1) legt per uur vast wat
de kamerlijn op dat moment wist (begintoestand, parameters, `lead_factor`) en
rekent pas achteraf door, met het echte vermogen en de echte buitentemperatuur.
Zo verschilt alleen de zon, en kunnen er varianten bij zonder nieuwe data.

- **Zon voor stap k: vooruitkijktijd k+1.** Het moment ligt net na het hele
  uur; de ophaling van dat uur kan nog komen. De verwachting van het uur ervoor
  was er zeker.
- **Correctie: `lead_factor`, niet gemeten / verwacht.** Het 2R2C leerde g op
  de Open-Meteo-waarde van het lopende uur (de zonkolom); gemeten / verwacht
  haalt de zon dan een tweede keer omlaag (zie `SolarForecastLog.lead_factor`).
- **Waarheid op het eind van de stap**, het vijfminutenmonster binnen 10 min,
  niet het uurgemiddelde: de kamerlijn voorspelt de kamer op het hele uur.
- `test_juiste_zon_geen_fout` houdt de uitlijning exact (fout 0 op een
  gesimuleerd huis met de juiste zon).

## De zonplanner speelt na op vijf minuten, met de firmware erom

`replay.replay_sun_planner` (MPC_ZON_PLAN.md, stap 3) rekent niet per uur zoals
de oude naspeelvarianten, maar op vijf minuten met OpenQuatt Power House als
regelaar (`sun_planner.power_house`: feedforward + Kp × de afstand tot de
**rand** van de band −0,1/+0,3 K, zoals `oq_power_house_demand_logic.h`). De
planner levert de feedforward (vermogen van het uur) en het doel van de band
(de geplande kamer). Op uurstappen is die band niet te zien, en dan lijkt
"doorschieten" iets anders dan het is.

- **Vergelijk de planner met zichzelf zonder zon**, niet alleen met
  `firmware`. Het verschil met `firmware` bevat ook een andere gemiddelde
  kamer (de feedforward uit het balanspunt kent alleen de gemiddelde zon van
  zijn eigen periode); `zonplanner_zonder_zon` → `zonplanner` is wat de zon
  kennen oplevert. Testhuis, november 2026: 0,4 %; nagebootst voorjaar 2 %.
- **De responsie `G` is per kW** (`SunPlanner.G`, `test_responsie_per_kw`).
  Het prototype rekende per mW; de planner zette dan alles op vol en de kamer
  liep 1,7 K boven het setpoint, zonder dat er iets crashte.
- Het huis en de planner zijn hetzelfde goedgekeurde 2R2C met de echte
  toestand: een bovengrens. Een planner met g × 1,5 ging het eerst te koud.

## Ontdooiingen tellen per draaiuur, niet per dag

`defrost.py` (Tweakers 29-11-2026). Herkennen zoals `ReturnHold`: een vlag van
Quatt of OpenQuatt óf thermisch vermogen onder `DEFROST_POWER_W`; een duo dat
tegelijk ontdooit telt als één. Twee periodes met minder dan `MERGE_GAP_S`
ertussen zijn één ontdooiing (de vlag valt kort uit, het vermogen gaat rond de
omkering even boven de drempel).

- **Per draaiuur vergelijken.** Bij kou draait de pomp meer uren en ontdooit
  hij dus vaker per dag, ook als het per draaiuur niet erger wordt. De tabel
  per buitentemperatuur en luchtvochtigheid deelt daarom door draaiuren
  (> `RUNNING_W`, een ontdooiing telt mee), en een uur doet pas mee bij een
  half uur draaien.
- **Gaten niet invullen.** Langer dan `SAMPLE_MAX_GAP_S` tussen twee monsters
  (herstart, bron weg) telt niet; een ontdooiing die openstond sluit op het
  laatste monster, ook na een herstart.
- **De recorder krijgt alleen het aantal.** De attributen zijn groot en
  veranderen elke meting: `_unrecorded_attributes`, en de state alleen bij
  een begin of eind of om de `STATE_EVERY_TICKS` tikken.
- Luchtvochtigheid: eigen buitensensor (`outdoor_humidity_entity`) gaat voor,
  anders `humidity` van de weer-entity.
- **Terugblik** (`replay_history`, `merge_before`): bij de eerste start de
  laatste `BACKFILL_DAYS` uit de ruwe recorderhistorie, nagespeeld op 30 s met
  dezelfde regels als live. Niet uit de langetermijnstatistiek: een
  ontdooiing duurt minuten, een uurgemiddelde ziet hem niet. Testhuis 28/29-11
  nagespeeld: zelfde 49 ontdooiingen en 1,58 kWh als het losse script. De
  luchtvochtigheid van de weer-entity is een attribuut: die komt uit
  `get_significant_states(significant_changes_only=False)`, niet uit
  `state_changes_during_period` (alleen statewissels).

## Het nulpunt van de warmtevraag kiest zichzelf op de score

`choose_zero_point` (`analysis/solar_demand.py`), gebruikt door
`QuattHeatDemandSensor._published_zero`. Het nulpunt van de regelaar is een
seizoensgemiddelde en bevat de gemiddelde zon van zijn periode. Testhuis,
dagstatistiek bij U 283: nulpunt okt 15,8 / nov 16,3 / dec 19,0 °C (PV gem.
350 / 236 / 70 W). Met het vaste 17,0 lag de vraag in december 709 W onder de
levering (25 dagen, score van de schaduwsensor); OpenQuatt's comfortgeheugen
zat op zijn plafond (0,2 K) en de kamer hing op setpoint − 0,15 K. Zonder zon
geleerd: −310 W, met zon: −80 W (analyse 02-01-2027).

- **De schaduwsensor legt het nulpunt van de regelaar vast, niet het gekozen.**
  `_demand` en `_zero_point` blijven de basis; alleen zo meet `vast` in de
  score ook later wat het vaste nulpunt had gedaan. Wie dat omdraait, laat de
  keuze zichzelf bevestigen.
- **Van eenvoudig naar rijk, met marge** (50 W én 10 %): `zonder_zon` moet
  `vast` duidelijk verslaan, `met_zon` wat er dan staat. Geen zonverwachting
  voor vandaag: `met_zon` valt af.
- **Boven de stookgrens van de regelaar blijft de vraag nul**, ook als het
  gekozen nulpunt hoger ligt (de regel onder `_zero_point`). De firmware zelf
  gebruikt haar nulpunt alleen voor haar eigen huismodel; met een externe vraag
  is het geen harde grens, dus die grens houden wij.
- **Hoogstens 1 K per uur, niet per dag.** Per dag begrenzen dooft de
  zonverwachting uit: die verandert om middernacht.
- **Binnen 3 K van de basis** (`MAX_ZERO_SHIFT_K`); testhuis dec: donkere dag
  19,9 tegen 17,0.
- Niet gemeten: het voorjaar, en de terugkoppeling. De geleverde warmte bevat
  wat de comfortterm deed, en stuurt de gekozen variant mee, dan volgt de
  levering hem beter. De marge remt dat, maar wie de keuze beoordeelt, kijkt
  ook naar de kamer (afstand tot setpoint) en niet alleen naar de score.

## Wat de integratie naar de regelaar stuurt, gaat naar het actielog

Elke schrijfactie naar een knop van de regelaar (max. aanvoertemperatuur,
geluidsniveau), elk herstel van de eigen waarde en elke omschakeling die
daartoe leidt (ketelhulp), loopt via `actions.log_action`, met de reden in
gewone taal. Het `_LOGGER.info` ernaast ziet een gebruiker niet: HA logt
standaard vanaf warning. Tweakers 01-12-2026: het plafond stond vijf uur op
het eigen maximum, en niemand kon zien waarom.

- **De regel hangt aan een eigen entiteit, niet aan de knop.** Het logboek van
  een entiteit toont alleen events van de integratie waar die entiteit bij
  hoort (`async_determine_event_types` in HA's logbook). Aan de CiC-knop
  gehangen verschijnt de regel daar nooit. De knop staat in `knop` en in de
  tekst.
- **De buffer staat niet onder `hass.data[DOMAIN]`**: `async_unload_entry`
  meldt de services af zodra dat leeg is.
- Wie een nieuwe knop gaat schrijven, logt via dezelfde weg. De
  diagnostics-export (`diagnostics.py`) neemt de buffer mee.

## Panelen: één vlak of oost/west, niet meer

`estimate_pv_planes` (Tweakers 02-12-2026: oost/west kwam als zuid uit). Naast
één vlak (90–270°, 30°) twee vlakken tegenover elkaar: oost 75–120°, aandeel
west 30–70 %, helling 15/25/35°. Twee vlakken winnen alleen onder
`PV_EAST_WEST_MAX_RATIO` (0,8) × de beste enkele.

- **Helling meenemen bij oost/west.** Met alleen 30° zwierf de richting bij een
  plat dak en bij 25°, en was de dagvorm in december slechter dan zuid.
- **Geen 60° als oostkandidaat.** Met alleen voorjaarsdata won 60/240 soms;
  op 1.350 nagebootste gevallen 10× slechter dan zuid met 60°, 5× zonder.
- **Toets op de dagvorm, niet op de hoek.** Binnen oost/west scoren 75/255 tot
  120/300 bijna gelijk; het aandeel is scherp. Wat telt is dat de geleerde
  dag in dec/mrt/jun dichter bij de echte ligt dan zuid.
- Testhuis (zuid, PV dec 2025–mei 2026): tweevlaks 1,23–1,46× de enkele,
  blijft zuid. Meer dan twee vlakken of vrije combinaties: niet gebouwd, meer
  knoppen geven meer kans op een vals oost/west.
