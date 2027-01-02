# Changelog

Alle noemenswaardige wijzigingen per release, opgebouwd uit de
commitgeschiedenis. Versienummers volgen [SemVer](https://semver.org).

## v0.10.7-beta.45 — 2027-01-02

- **De warmtevraag kiest zelf haar nulpunt.** Tot nu toe rekende de warmtevraag
  met het nulpunt van de regelaar (de stookgrens van Power House), een
  seizoensgemiddelde met de gemiddelde zon van herfst en voorjaar erin. In
  december ligt het echte nulpunt hoger: op het testhuis 19,0 °C tegen 17,0.
  Met het vaste nulpunt vroeg de warmtevraag in december gemiddeld ~700 W te
  weinig, en vulde OpenQuatt dat aan door de kamer 0,15 K onder het setpoint
  te laten hangen. De warmtevraag kiest nu op de score van de schaduwsensor
  "warmtevraag met zon", over de laatste 14 dagen: het vaste nulpunt, het
  geleerde nulpunt zonder zon, of het geleerde nulpunt met de zonverwachting
  van vandaag. Een andere variant neemt het alleen over als hij duidelijk
  beter scoort (minstens 50 W en 10 %). Het nulpunt blijft binnen 3 K van dat
  van de regelaar, beweegt hoogstens 1 K per uur, en boven de stookgrens van
  de regelaar blijft de vraag nul. Elke wissel komt in het logboek. Wie de
  bronhelper van OpenQuatt op de warmtevraag heeft staan, hoeft niets te doen.

## v0.10.7-beta.44 — 2026-12-29

- **Geen valse melding meer over de aanvoersensor als de CiC stilvalt.** Sinds
  OpenQuatt v0.68 krijgt de Quatt CiC geen data meer. De Quatt-integratie blijft
  dan "geladen" en blijft de laatste waarde tonen, alleen verandert die nooit
  meer. De controle van de aanvoersensor mat daardoor op het testhuis een
  afwijking van +4,5 K tegen een bevroren 27,0 °C, terwijl de sensor 0,1 K
  naast de echte uitgang van de warmtepomp lag. Komt de aanvoer van OpenQuatt,
  dan vergelijkt de controle nu met OpenQuatt's eigen wateruitgang. Een
  vergelijkingssensor die tijdens stabiel stoken langer dan 2 uur niet
  verandert, telt als stilgevallen. De melding verdwijnt vanzelf zodra er geen
  oordeel meer is, en begint opnieuw te verzamelen tegen de nieuwe sensor.
- **Melding onder Reparaties voor max-water op de oude standaardbron.**
  Installaties van vóór beta.9 met het max-water-plafond aan stonden nog op
  "Buitentemperatuur" en misten zo de kamerterm, de inhaalterm en de
  BalanceBias. De melding biedt de keuze om over te stappen op
  "Buitentemperatuur + kamer", of de oude bron bewust te houden.

## v0.10.7-beta.43 — 2026-12-28

- **De vooruitblik met het 2R2C komt in de winter niet meer te warm uit.** De
  gratis warmte van het 2R2C trok de zon van de laatste twee weken af van een
  balanspunt dat de zon van het hele seizoen bevat; in december kwam de interne
  warmte daardoor ~300 W te hoog uit (testhuis: 682 W). De fit krijgt nu de
  warmtebalans van de stookdagen uit zijn eigen venster, en wie vooruitrekent
  (vooruitblik, driftgrens, uitlooptijd) gebruikt de interne warmte uit de
  laatste 14 stookdagen, net als het 1R1C sinds beta.42. De geleerde waarde
  staat in `P_int_fit`. Nagespeeld op het testhuis (vier weken december,
  12 uur vooruit): 0,31 → 0,21 K, gemiddelde afwijking +0,24 → +0,07 K.
- **De constante warmtewinst van het 1R1C springt niet meer terug** zodra er
  even te weinig stookdagen zijn (in het tussenseizoen schommelt dat rond de
  grens). De laatste waarde uit de stookdagen blijft dan tot 30 dagen staan,
  met bron `laatste stookdagen, vastgehouden`. Een wissel van bron staat in het
  log.
- **Geen hapering meer door de schaduwsensor "warmtevraag met zon".** De scores
  werden op de hoofdthread berekend; op het testhuis gaf dat al 0,69 s
  "Updating state took", en met een vol logboek wordt dat meer. Het rekenen
  gebeurt nu op de achtergrond.
- Dashboard, kaart "Lerend huismodel": de constante warmtewinst heet nu wat hij
  is, een restpost (bewoners en apparaten, maar ook wind en meetfouten, dus soms
  negatief), en kent de nieuwe bron.

## v0.10.7-beta.42 — 2026-12-26

- **De thermische massa van het huismodel loopt in de winter niet meer zo ver
  weg.** De constante warmtewinst stond vast op één waarde voor het hele seizoen
  (testhuis ~860 W), terwijl de warmtebalans in de donkere decemberweken
  100-250 W gaf. Het model verwachtte elk uur een opwarming die niet kwam en
  maakte het huis daarom steeds zwaarder: 15.000 → 17.800 Wh/K in tien dagen.
  De waarde komt nu uit de laatste 14 stookdagen, met de zon eraf. Bij minder dan
  7 stookdagen in drie weken geldt de warmteverliesanalyse, zoals voorheen.
  Nagespeeld op het testhuis (15-10 t/m 26-12): december 12 uur vooruit
  0,35 → 0,25 K, november gelijk (0,37 → 0,39 K). Het attribuut
  `model_constant_gain_source` toont `laatste stookdagen`. De warmtevraag naar
  OpenQuatt verandert niet; adviezen met de bron "Huismodel + kamer" wel.

## v0.10.7-beta.41 — 2026-12-24

- **Home Assistant hapert niet meer elk uur door de MPC-sensor.** Het leren van
  het minimumvermogen las elk uur het hele meetlogboek op de hoofdthread. Met een
  vol logboek (90 dagen) duurde dat op het testhuis meestal 150-220 ms, met een
  uitschieter van 0,67 s, en dan stond "Updating state for ... took 0.6 seconds"
  in het log. Het rekenen gebeurt nu op de achtergrond. De uitkomst is dezelfde.
- **`capaciteit_w` loopt bij zacht weer niet meer onbeperkt op.** De vriescurve
  werd doorgetrokken: op het testhuis 12 kW bij 9,6 °C, voor een Duo van ongeveer
  9 kW. De grens ligt nu 25 % boven het hoogste vermogen dat minstens tien uren
  bevestigen, zodat een losse meetpiek niet telt en de pomp nog kan laten zien
  dat hij meer kan. Raakt het advies alleen bij een groot kamertekort. De
  Power House-kalibratie verandert niet.

## v0.10.7-beta.40 — 2026-12-23

- **Uurdata komt nu ook uit de recorder** (stap 2 naar andere warmtepompen dan
  een Quatt). De vriescurve en de terugval van de knikdetectie rekenden alleen
  met uren uit de Quatt-cloud. Met de cloud uit leerden ze niets meer bij, en
  bij een ander merk bleven ze leeg. Elk uur dat de cloud niet leverde, komt nu
  uit de langetermijnstatistiek van Home Assistant. Uren die er al waren
  veranderen niet. Nagerekend op het testhuis: over 10.494 gedeelde uren is het
  mediane verschil 0 W en 0,02 °C. Nieuw attribuut `hourly_recorder_hours` op
  `data_statistieken`.
- **Energietellers in kWh als invoer** voor een warmtepomp zonder
  vermogenssensor. Nieuwe velden "Warmteteller" en "Stroomteller" bij het
  toevoegen en in de opties (sectie Metingen). Een vermogenssensor gaat altijd
  voor; de teller vult alleen wat ontbreekt. De integratie beoordeelt zelf hoe
  fijn de teller is: een grove teller telt alleen per dag mee, en een teller die
  maar een of twee keer per dag ververst niet. Te zien in het attribuut
  `energy_counters` op `data_statistieken`. Alleen voor de analyse.
- **Een kWh-teller in een vermogensveld geeft nu een foutmelding.** Die werd stil
  als W gelezen.

## v0.10.7-beta.39 — 2026-12-23

- Kaart "Warmtevraag met zon": toont nu ook de geleerde windfactor, zodra er
  genoeg stookdagen met een windverwachting zijn.
- **Alle grafieken hebben weer een legenda en geen losse waarden in de kop**
  (issue #4). apexcharts-card 3 draaide beide standaarden om; beta.36 loste dat
  voor drie grafieken op, nu geldt het voor alle dertien. Met apexcharts-card 2
  werken dezelfde instellingen ook.

## v0.10.7-beta.38 — 2026-12-19

- **Schaduwsensor `warmtevraag_met_zon` meet nu ook de wind** (idee van
  Tweakers, 19-12-2026). Wind vergroot het warmteverlies; hoeveel leert de
  sensor per huis uit de windverwachting van Open-Meteo. Nieuwe attributen
  `vraag_met_zon_en_wind_w` en `score_wind`, en een extra tabel op de kaart.
  Nagerekend op het testhuis met het weer achteraf: gemiddelde fout 398 → 379 W
  per dag, op de winderige helft van de dagen 423 → 387 W. Begint leeg en heeft
  28 stookdagen nodig. Stuurt niets; de stand van de sensor en de score van de zon
  veranderen niet.

## v0.10.7-beta.37 — 2026-12-16

- Losse `>`-tekens weg uit de uitleg bij lege grafieken "Komend etmaal".
- **"COP nu" zonder gele foutmelding** (Tweakers 16-12-2026). Zonder gemeten
  COP rond de huidige buitentemperatuur is de sensor bewust leeg; de meter
  toonde dan "Entiteit is niet-numeriek". Nu staat er een korte uitleg
  (te weinig stookdagen rond deze temperatuur, of nog niet beschikbaar na een
  herstart) en verschijnt de meter zodra er een waarde is.

## v0.10.7-beta.36 — 2026-12-14

- **Geen misleidende N/A meer boven "Huis thermisch profiel", "COP vs
  Buitentemperatuur" en "Optimale stooklijn"** (Tweakers 14-12-2026).
  apexcharts-card 3 (13-12-2026) toont standaard de laatste waarde van elke
  reeks in de kop: N/A bij de lijnen, en een dagpunt in W met de eenheid W/°C.
  Deze drie grafieken houden ook hun legenda (`layout: classic`).
- **Kaart "Lerend huismodel": bij een te hoge thermische massa een gerichte
  aanwijzing.** De kaart vroeg altijd om meer koude uren af te wachten. Boven de
  grens van 30.000 Wh/K noemt hij nu een trage of afgevlakte kamertemperatuur
  als mogelijke oorzaak.
- **"Prijsverschuiving" zegt nu waarom de grafieken "Komend etmaal" leeg zijn.**
- **Spook meldt geen ontbrekende attributen meer** op de sensor
  kamertemperatuur. Zonder extra kamersensoren staan ze er nu leeg in.

## v0.10.7-beta.35 — 2026-12-12

- **Nieuwe schaduwsensor `warmtevraag_met_zon`.** De warmtevraag rekent met één
  vast nulpunt, maar dat schuift met de zon van de dag (testhuis, oktober tot
  december 2026: 18,4 °C op een donkere dag, 15,2 °C op een zonnige). De sensor
  rekent met de zonverwachting van de avond ervóór en zet dat per dag naast de
  geleverde warmte, samen met het vaste nulpunt en een bijgeleerd nulpunt zonder
  zon. Hij stuurt niets; bedoeld om in het voorjaar te beoordelen. De afgelopen
  maand wordt bij de eerste start teruggevuld. Nieuwe kaart onder *Zon* op het
  dashboard.
- **Geen Power House-kalibratie zolang een Duo op één warmtepomp draait.**
  OpenQuatt kan een Duo sinds v0.64.0 op "HP1 only" of "HP2 only" zetten. De
  capaciteit achter het advies is met twee units gemeten en is dan te hoog. De
  sensor meldt nu "geen advies: één warmtepomp actief", met uitleg in
  `toelichting` en de stand in `enkelvoudig_bedrijf`. Op "Auto (Duo)", op een
  solo en met oudere firmware verandert er niets.
- README: wat *Power House run extension enabled* van OpenQuatt doet als de
  warmtevraag uit deze integratie komt.

## v0.10.7-beta.34 — 2026-12-11

- **Melding over de aanvoersensor alleen nog bij een echte afwijking naar
  beneden** (Tweakers 11-12-2026: CiC-flowmeter −0,30 K onder de uitgang van
  HP2, zonder sensorfout). Aanvoer lager dan de uitgang van de laatste unit is
  deels leidingverlies tussen buiten- en binnenunit. Naar boven (fysiek
  onmogelijk) blijft de grens 0,3 K; naar beneden meldt de integratie pas
  vanaf 0,8 K (~740 W bij 800 l/h) en trekt de melding onder 0,6 K weer in,
  met een eigen tekst die ook de leiding als oorzaak noemt. Een openstaande
  melding van −0,3 K verdwijnt na de update vanzelf.

## v0.10.7-beta.33 — 2026-12-09

- **Thermostaat als climate-entiteit als bron voor kamer en setpoint**
  (Tweakers 09-12: Honeywell Lyric via resideo_native). Bij *Kamertemperatuur*
  en *Kamersetpoint van de thermostaat* kan nu ook een `climate.`-entiteit
  gekozen worden: de kamer komt uit `current_temperature`, het setpoint uit
  `temperature` (bij heat/cool `target_temp_low`). Werkt ook voor Tado, Nest,
  Netatmo enzovoort. Alleen lezen: het setpoint blijft van de thermostaat.
  Een climate-entiteit heeft geen uurstatistiek; daarom komt er dan een
  sensor `kamertemperatuur_thermostaat_ruw` bij (de thermostaat zelf,
  onbegrensd, met statistiek). Het afgiftemodel en de extra kamersensoren
  leren daarvan. Die historie begint bij de keuze: extra kamersensoren
  begrenzen na ongeveer een week.

## v0.10.7-beta.32 — 2026-12-08

- **Balanspuntcorrectie leert nu ook met "Huismodel + kamer" zolang het
  huismodel nog leert.** In die stand stuurt het advies van "Buitentemperatuur
  + kamer", mét de correctie erin, maar de correctie zelf stond stil. Een
  blijvend tekort werd dan nooit weggewerkt (Tweakers: twee weken op 0,00 K
  bij een kamer die elke dag 0,1–0,2 K te koud bleef). Is het huismodel
  online, dan rekent het advies zonder correctie en leert hij, zoals
  voorheen, niet. Wie op deze bron staat, ziet `balanspunt_correctie_k` na de
  update dus voor het eerst bewegen.
- **Tekst bij "Externe begrenzer" klopt weer.** Geknepen minuten tellen niet
  mee in de knikdetectie en de stooklijnfit; de warmteverlies- en COP-analyse
  rekenen met dagtotalen en tellen ze nog wel mee. De tekst beloofde meer.

## v0.10.7-beta.31 — 2026-12-08

- **COP vs Buitentemperatuur: de oranje "laatste 3 dagen" lopen niet meer
  achter** (Tweakers 07-12). De reeks kwam uit de COP-prestatie, en daar staan
  alleen dagen in die de bevroren norm kan scoren. Een dag kouder dan de norm
  ooit zag viel weg, en dan bleef oranje op dagen van een week eerder staan.
  Nu komt de reeks uit alle stookdagen van de COP-grafiek zelf, die daarvoor
  een datum per punt meekrijgen. Tot de eerste analyse op deze versie
  (herstart of 06:30) blijft oranje leeg.

## v0.10.7-beta.30 — 2026-12-06

- **Eerste stap naar andere warmtepompen dan een Quatt.** De warmteanalyse
  rekende al met wat je in de opties kiest, maar ging uit van Quatt-sensoren.
  - **Vermogen in kW of MW wordt overal omgerekend naar W.** Een sensor in kW
    werd tot nu toe als W gelezen, een factor 1000 te laag, zonder foutmelding.
    Geldt voor de live waarden, de knikdetectie en de recorderstatistiek.
  - **Nieuwe optie "Laagste afgifte warmtepomp (W)"** (sectie Analyse,
    standaard 2000 W = Quatt). Warme dagen waarop het huis minder vraagt dan
    dit minimum tellen niet mee in de stooklijn per dag; voor een ander merk
    kun je hier zijn eigen minimale modulatie invullen.
  - **Zonder Quatt-integratie wordt de Quatt-cloud niet meer gevraagd.** Dat
    gaf elke analyse 30 waarschuwingen in het log.
  - **De Power House-kalibratie verschijnt alleen met Quatt of OpenQuatt.**
  Voor bestaande Quatt- en OpenQuatt-installaties verandert er niets.

## v0.10.7-beta.29 — 2026-12-06

- **Geen te laag plafond meer vlak na een start** (Tweakers 06-12). Na een
  stilstand is de retour eerst het water dat in de leidingen stilstond, en dan
  kwam het advies (retour + vraag / debiet) 6–13 K te laag uit. Viel een
  schrijfronde van de max-water-bijsturing net daar, dan kreeg de CiC 25–30 °C
  in plaats van 34–38; één keer stopte de pomp daardoor meteen weer. De
  eerste 90 minuten na een start rekent het advies nu met het hoogste van de
  retour en het afgiftemodel. Attribuut `opstarten` op het advies van
  buitentemperatuur + kamer, `aanvoer_uit: opstarten` op het stooklijnadvies.

## v0.10.7-beta.28 — 2026-12-06

- **De lopende dag telt niet meer mee in de dagelijkse analyse.** De analyse
  draait om 06:30 en nam de dag van vandaag mee met pas een paar uur warmte,
  gedeeld door 24 uur. Zo verscheen er elke dag een zachte dag met weinig
  warmte in de warmteverliesanalyse, de COP-grafiek en de COP-prestatie
  (Tweakers 02-12: 5,8 °C met 761 W gemiddeld, waar het huis ~3 kW nodig had).
  Nu rekent de analyse alleen met complete dagen.
- **COP vs Buitentemperatuur: de laatste drie dagen in oranje** (Tweakers
  06-12). Wie een instelling verandert, ziet zo meteen waar de dagen erna in
  de puntenwolk vallen. De lopende dag telt niet mee: de analyse van 06:30
  bevat daarvan pas een paar uur. Of een wijziging echt iets doet, zegt de
  COP-prestatie met een startdatum voor de vergelijking; drie punten zeggen
  vooral iets over het weer.

## v0.10.7-beta.27 — 2026-12-03

- **Soundslider-sensor niet beschikbaar als de sturing uit staat** (Tweakers
  02-12). De sensor toont het niveau dat de SoundSlider-sturing kiest, geen
  uitlezing van de CiC. Na het uitzetten bleef hij op het ingestelde maximum
  (`normal`) staan, terwijl de CiC de hele dag `silent` had. Nu wordt hij
  'niet beschikbaar' zodra de sturing uit gaat. De echte stand van de CiC staat
  in de attributen `cic_day` en `cic_night` van de switch Soundslider-sturing.

## v0.10.7-beta.26 — 2026-12-02

- **Oost/west-panelen worden herkend** (Tweakers 02-12). De richting van de
  panelen werd geleerd als één dakvlak; een oost/west-opstelling kwam dan als
  zuid (180°) uit, omdat geen enkel vlak die brede, platte dag past. Nu probeert
  de integratie ook twee vlakken tegenover elkaar, met de verdeling over de
  twee kanten en de helling (15, 25 of 35°) erbij. Twee vlakken winnen alleen
  als ze duidelijk beter passen, zodat een zuiddak zuid blijft. De PV-meting
  wordt daarmee bij oost/west goed omgerekend naar zon.
- **Zonverwachting laat zien wat er geleerd is.** Nieuwe attributen
  `richting_panelen_2`, `aandeel_panelen_2`, `helling_panelen` en
  `richting_panelen_geleerd`. De Zon-kaart zegt "oost/west: 105° en 285°,
  40/60 %", en meldt het als er nog te weinig PV-historie is en met zuid
  gerekend wordt. Tot nu toe stond daar altijd "geleerd", ook bij de
  standaardwaarde.
- **README: Power House-kalibratie uitgelegd** (Tweakers 02-12). Wat
  stookgrens (T0), House cold temp (Tc) en Rated maximum house power (Pr)
  betekenen, waarom OpenQuatt geen nominaal vermogen bij −10 °C kent, en waar
  het advies voor de drie staat.

## v0.10.7-beta.25 — 2026-12-01

- **Diagnostics-export: balanspuntcorrectie als waarden.** In beta.24 stond
  in het exportbestand onder `modellen.balance_bias` de naam van een functie in
  plaats van de correctie zelf. Nu staan de bias, het setpoint en het
  wisselmoment erin.

## v0.10.7-beta.24 — 2026-12-01

- **Diagnostische gegevens downloaden** (Tweakers 30-11). Op de
  integratiepagina staat nu de standaardknop van Home Assistant: één JSON-bestand
  met de opties, welke entiteit per meting levert, de knoppen die de integratie
  schrijft (met min/max en de bewaarde eigen waarde), de ketelhulp, het
  huismodel, alle eigen entiteiten en de vijfminutenmetingen van de laatste 48
  uur. Locatie wordt weggelaten. Handig om mee te sturen bij een vraag.
- **Logboek van wat de integratie naar de warmtepomp stuurt** (Tweakers
  30-11). Elke wijziging van de max. aanvoertemperatuur of het geluidsniveau,
  elk terugzetten van je eigen waarde, en de ketelhulp aan of uit, staat nu in
  het logboek van Home Assistant, met de reden erbij ("advies 34.0 + marge 2.0",
  "aanvoer 2.4 K boven het advies", "kamer 0.80 K onder het setpoint"). Te zien in
  het algemene logboek, en bij de sensor Max. aanvoertemperatuur (geschreven)
  en de schakelaar Geluidsniveau-compensatie.
  Niet bij de CiC-knop zelf: HA toont daar alleen regels van de Quatt-integratie.
- **Ketelhulp stopt als de kamer niet bijkomt** (Tweakers 01-12). Met het
  eigen maximum terug moet de kamer stijgen. Steeg hij in twee uur minder dan
  0,1 K, dan helpt de ketelhulp niet (de CiC laat de ketel niet bijspringen, of
  die kan het ook niet): het plafond wordt weer bijgestuurd en er volgt vier
  uur geen nieuwe ketelhulp. Gemeten op de kamer, niet op het tekort: een
  setpoint dat 's ochtends omhoog gaat telt niet als "geen voortgang". Tot nu
  toe bleef het eigen maximum staan tot het tekort verdween, in het gemelde
  geval vijf uur, tot een herstart. Nieuw attribuut `ketelhulp.geblokkeerd_tot`.

## v0.10.7-beta.23 — 2026-11-29

- **Zonplanner in de naspeler** (tweede stap naar sturen met de zon). Zodra
  het huismodel (2R2C) goedgekeurd is, rekent de naspeler ook na wat een
  planner zou doen die 24 uur vooruit kijkt en vóór de zon minder stookt,
  naast OpenQuatt zoals het nu regelt: kWh, graaduren boven en onder het
  setpoint, met de zon die kwam, met de bewaarde verwachting, en zonder zon.
  Attribuut `naspeler.zonplanner` op de modelvergelijking. Stuurt niets.
- **Schakelaar voor de max. aanvoertemperatuur** (Tweakers 29-11). Nieuwe
  `switch.quatt_warmteanalyse_max_aanvoertemperatuur_bijsturing`, als de
  bijsturing in de opties aan staat. Uit = de integratie schrijft niets meer en
  zet de knop terug op je eigen waarde; stelde je hem intussen zelf in (bijv.
  50 °C zodat de ketel mag bijspringen), dan blijft die staan. Aan = meteen
  weer bijsturen. Het sturingseffect telt een uitgezette schakelaar als "uit",
  en de balanspuntcorrectie leert dan niet.
- **Ontdooiingen tellen** (Tweakers 29-11). Nieuwe sensor
  `sensor.quatt_warmteanalyse_ontdooiingen`: het aantal vandaag, en in de
  attributen per dag de duur, de warmte die de pomp uit het cv-water haalde,
  het deel van de geleverde warmte, met de gemiddelde
  buitentemperatuur en luchtvochtigheid. Plus een tabel: ontdooiingen per
  draaiuur, per buitentemperatuur en luchtvochtigheid. Herkend op de
  ontdooivlag én een negatief thermisch vermogen (zoals de retourcorrectie).
  Bij de eerste start kijkt hij tot 10 dagen terug in de recorder (zover
  die de ruwe historie bewaart); daarna telt hij live. Kaart onder Systeem.
- **Ketel laten bijspringen** (opt-in voor een hybride, Tweakers 29-11).
  Nieuwe optie onder Max. aanvoertemperatuur: "Ketel laten bijspringen bij een
  tekort van (K)", standaard 0 = uit. Ligt de kamer twee uur lang meer dan die
  drempel onder het setpoint, dan zet de integratie de knop terug op je eigen
  waarde, zodat de CiC de ketel kan laten bijspringen. Het plafond komt terug
  als het tekort onder de helft van de drempel zakt, na minstens een uur.
  Sneller warm, maar meer gas; daarom alleen als je het zelf aanzet. Zichtbaar
  in de kaart Max. aanvoertemperatuur en als eigen stand in het sturingseffect.
- **Luchtvochtigheid buiten** als optionele meting (Opties → Metingen). Leeg =
  de luchtvochtigheid uit de weer-entity.

## v0.10.7-beta.22 — 2026-11-28

- **Afwijking voor *Huismodel + kamer*** (Tweakers 28-11). Nieuwe sensor
  `sensor.quatt_warmteanalyse_1r1c_fout_aanvoertemperatuur`: het advies van
  het huismodel min de werkelijke aanvoer, op dezelfde manier als de andere
  twee. Zolang het huismodel nog leert, is hij gelijk aan die van buiten +
  kamer. De tegels op Huismodel en vooruitblik staan nu per bron op een rij
  (advies links, afwijking rechts), en de afwijkingsgrafiek heeft een derde
  lijn, in dezelfde kleuren als de adviesgrafiek.

## v0.10.7-beta.21 — 2026-11-28

- **Schaduwvoorspelling** (eerste stap naar sturen met de zon). Elk uur legt de
  integratie vast waarmee het huismodel (2R2C) de kamer zou voorspellen, en
  rekent dat twaalf uur later na met de zon die toen verwacht werd, naast de
  gemeten kamer. Zo is te zien of de zonverwachting goed genoeg is om op te
  sturen, voordat er iets gestuurd wordt. Nieuwe kaart onder de
  modelvergelijking; het doel (zonnige uren: ≤ 0,25 K op 3 uur, ≤ 0,30 K op
  6 uur, over vier weken) staat erbij. Stuurt niets.

## v0.10.7-beta.20 — 2026-11-28

- **Het oude meetlogboek wordt achteraf begrensd** zodra je extra
  kamersensoren kiest. Het huismodel (2R2C) leert van de laatste 90 dagen;
  zonder dit leerde het nog maanden van de zonpieken op de thermostaat. De
  integratie rekent met de uurgemiddelden van de recorder uit wat de extra
  sensoren toen hadden afgekapt, en bewaart de thermostaat zelf ernaast, zodat
  het terug te draaien is (haal je de extra sensoren weg, dan gebeurt dat
  vanzelf). Testhuis: het huismodel voorspelt de kamer 12 uur vooruit 0,19
  in plaats van 0,22–0,26 K mis, en de zonnewinst komt van de grens af. De
  kaart Kamersensoren meldt hoeveel uur er achteraf is begrensd.
- **"Zon op de ramen" is eruit**, met de raamrichting (geleerd of in de opties,
  sinds beta.18). Die variant van het huismodel was alleen beter door de zon
  op de thermostaat; met een schone kamertemperatuur voorspelt de gewone
  (horizontale) zon even goed of beter, en is de richting van de ramen uit de
  data niet te leren. Het scheelt tien extra modelfits per vergelijking. Een
  ingevulde raamrichting wordt genegeerd. De geleerde richting van de panelen
  staat nu op de kaart Zonverwachting.

## v0.10.7-beta.19 — 2026-11-27

Kamertemperatuur (testhuis 27-11: zon op de thermostaat):

- **Extra kamersensoren** (Opties → Metingen). Temperatuursensoren in dezelfde
  kamer als je thermostaat begrenzen de thermostaat als de zon erop valt. De
  thermostaat blijft de bron: de extra sensoren kappen alleen af, nooit omhoog.
  Per sensor leert de integratie het vaste verschil met de thermostaat (op de
  nachturen) en welke uren hij zelf zon krijgt; in die uren telt hij niet mee.
  Leeg laten = alles zoals voorheen. De kamertemperatuur-sensor toont de
  begrensde waarde, met de thermostaat zelf en de details per sensor in de
  attributen.
- **Melding als de thermostaat zonpieken lijkt te maken**, ook zonder extra
  sensoren. Schiet de kamertemperatuur op zonnige dagen rond hetzelfde uur snel
  op en weer af, dan verschijnt er een melding onder Reparaties met het advies
  een tweede sensor te plaatsen. Zonder tweede sensor is niet te zien of het zon
  op de sensor is of een kamer die echt snel opwarmt; met een tweede sensor wel,
  en dan wordt de melding concreet of verdwijnt hij. Een extra sensor die zelf
  zon krijgt, krijgt ook een melding.
- **Kaart "Kamersensoren"** op het dashboard (onder Databronnen): per sensor het
  verschil met de thermostaat, wanneer hij zon krijgt, en of hij nu gebruikt
  wordt; hoeveel er de laatste 14 dagen is afgekapt.

## v0.10.7-beta.18 — 2026-11-27

COP (testhuis 27-11, "de COP van OpenQuatt verschilt erg van de geschatte actuele COP"):

- **Warmte en stroom per dag komen van OpenQuatt als dat er is.** Tot nu toe
  van Quatt: de cloud-cache, of de sensoren van de CiC. Quatts stroommeting
  is een schatting die bij hoog vermogen te hoog uitvalt. Tegen de slimme
  meter (135 nachturen) klopte OpenQuatt (helling 0,997), Quatt zat bij 2 kW
  ~10 % te hoog. De warmte was gelijk. **Op koude dagen stijgt de dag-COP
  daardoor**; met de CiC-sensoren bij −5 tot 2,5 °C 2,63, met OpenQuatt 2,86.
  Zacht weer verandert niet. Dagen van vóór OpenQuatt blijven zoals ze waren,
  en een dag met gaten in de OpenQuatt-data ook. Heb je warmte of stroom zelf
  op een andere sensor gezet, dan blijft die gelden. Wie warmte en stroom al
  op de OpenQuatt-sensoren had gezet (zoals het testhuis), merkt hier niets
  van: dat ging al goed.
- **"Geschatte actuele COP" rekent met de COP-tabel.** Hij interpoleerde nog
  door losse dagen, de fout die de tabel in beta.16 kwijtraakte. Nu tussen
  twee punten van dezelfde tabel, en een streepje waar de tabel er geen heeft.

Zon op de ramen:

- **De richting van de ramen is in te stellen** (Opties → Metingen, in
  graden: 90 oost, 180 zuid, 270 west). Uit de data leren bleek ruis: op het
  testhuis koos de integratie de ene keer 225°, de andere keer 135°, bij ramen
  op ~180°. Alle richtingen van oost tot west voorspelden binnen 0,01 K even
  goed. Leeg laten = leren zoals voorheen. Het dashboard toont of de richting
  ingesteld of geleerd is.

## v0.10.7-beta.17 — 2026-11-26

Analyse (Tweakers 26-11, "capaciteit_w 2.826 W" na een nacht met ~5 kW):

- **De analyse draait nu ook elke ochtend om 06:30.** Tot nu toe alleen bij
  het opstarten en als je hem zelf startte. Daardoor telden nieuwe uren pas
  mee na een herstart. Dat gold ook voor de capaciteit van de warmtepomp
  waarop het advies begrensd wordt: een nacht waarin de pomp ~5 kW leverde
  bij −1 °C, veranderde niets aan een capaciteit van 2,8 kW. Nu telt een
  koude nacht dezelfde ochtend mee.
- **Een mislukte ochtendanalyse zet niets uit.** Lukt de analyse niet, of
  vindt hij geen stookdata, dan blijft de vorige staan, en daarmee ook het
  advies en de max-water-sturing. De status toont dan "error". Bij het
  opstarten blijft het zoals het was.

## v0.10.7-beta.16 — 2026-11-25

COP (Tweakers 25-11, "gemiddelde COP 4,06, maar de tabel komt niet boven 3,68"):

- **De gemiddelde COP is nu totale warmte gedeeld door totale stroom.** Tot
  nu toe was het het gemiddelde van de dag-COP's, waarin een zachte dag met
  weinig warmte even zwaar telde als een koude dag. Dat gaf een te hoog getal.
  **Na deze update zakt de gemiddelde COP daarom zichtbaar**; op het testhuis
  van 3,98 naar 3,39. Er is niets slechter geworden, het getal klopt nu.
  Nieuw attribuut `stookdagen`: over hoeveel dagen gerekend is.
- **De COP-kolom in "Warmtevraag per temperatuur" middelt per temperatuur.**
  Hij nam de COP van de één of twee dagen die toevallig het dichtst bij
  lagen, telde ook dagen met COP 0 mee, en trok de koudste dag door naar
  kouder weer (drie keer 2,2 bij −10, −5 en 0 °C). Nu: de stookdagen binnen
  2,5 °C van die temperatuur samen. Zijn er te weinig, dan staat er een
  streepje.

Gasvergelijking (GitHub #3, tweede ronde):

- **Buitentemperatuur uit alle ingestelde sensoren samen.** Alleen de eerste
  sensor met data telde. Een warmtepompsensor begint pas bij de installatie,
  dus bleef er van de gasperiode bijna niets over (27 dagen, 11 W/K). Nu vult
  de volgende sensor de uren aan die de eerste mist.
- **Temperaturen altijd in °C.** Een sensor waarvan HA de statistiek in °F
  bewaart (sommige Hue-sensoren) kwam onomgerekend binnen.
- **De gasperiode staat in de opties** (sectie "Gasvergelijking"). Aanpassen
  kan nu zonder de integratie opnieuw toe te voegen. Loopt de gasperiode door
  tot in de warmtepompperiode, dan staat er een waarschuwing in het log.

## v0.10.7-beta.15 — 2026-11-25

Aanvoeradvies (Tweakers 25-11, Quatt Duo met ketel op zomerstand):

- **Een klein kamertekort wordt altijd ingehaald.** Lag de vriescurve onder
  het warmteverlies, dan viel de hele inhaalterm weg. "Advies buiten + kamer"
  werd dan gelijk aan "Advies buiten" (30,8 °C), het plafond hield de Duo een
  nacht lang op halve kracht (2 kW), en de kamer zakte een halve graad. De
  vriescurve is wat de pomp leverde, niet wat hij kan, en ons eigen plafond
  drukt dat getal. Nu blijft de inhaalterm voor de eerste graad tekort altijd
  vrij; de capaciteitsgrens kapt alleen wat daarboven komt. Een groot tekort
  (nachtverlaging inhalen) blijft begrensd, en het advies springt niet als de
  curve het verlies kruist.
- **De balanspuntcorrectie leert weer in die situatie.** Ze leert alleen als
  het advies niet begrensd is. Bij een tekort tot 1 °C, precies waar ze voor
  bedoeld is, is dat nu altijd zo. `balanspunt_correctie_k` bleef daardoor 0,0.

Opgelost:

- **Na een herstart leert de balanspuntcorrectie meteen verder.** De eerste
  meting na elke herstart telde als setpointwissel, waarna de correctie drie
  uur niets leerde, dus na elke update opnieuw. Het setpoint en sinds wanneer
  het zo staat worden nu bewaard. Eén keer wachten na deze update hoort erbij.

## v0.10.7-beta.14 — 2026-11-25

Opgelost:

- **De gasvergelijking vindt haar data weer** (#3). De gasperiode ligt vóór de
  warmtepomp, en de analyse las die uit de ruwe recorderhistorie. Die gooit HA
  standaard na 10 dagen weg, dus wie de integratie installeerde nadat de
  warmtepomp er al was (de normale volgorde), kreeg nooit een gasvergelijking.
  Nu komen het gasverbruik en de buitentemperatuur uit de
  langetermijnstatistiek, die HA blijvend bewaart. De ruwe historie is alleen
  nog de terugval voor een gasmeter zonder `state_class`. Vindt de analyse
  niets, dan zegt de waarschuwing nu ook waarom. Gemeld door jwb66, met
  analyse en oplossing.
- **Dagen uit de recorder hebben weer de juiste datum.** HA telt een dag van
  lokale middernacht tot lokale middernacht, en die begint in UTC de avond
  ervoor. De analyse gebruikte de UTC-datum, waardoor elke dag uit de recorder
  één dag te vroeg binnenkwam en de lopende dag als gisteren meetelde. Dat
  raakte vooral wie de Quatt-cloud uit heeft staan, want dan komen alle nieuwe
  dagen uit de recorder. Het ophaalvenster miste ook het eerste uur van de
  eerste dag.

## v0.10.7-beta.13 — 2026-11-24

Aanvoeradvies (Tweakers 24-11, vervolg):

- **De capaciteitsgrens zakt bij vorst niet meer weg.** Het advies wordt
  begrensd op wat de warmtepomp volgens de vriescurve kan leveren. Die curve is
  een lijn door een handvol koude uren, en werd doorgetrokken tot ver onder de
  koudste meting. Bij een gebruiker daalde hij 832 W per graad: 1,5 kW bij
  −3 °C en nul bij −4,8 °C, terwijl het huis daar 4,3 kW verliest. Twee
  aanpassingen:
  - Kouder dan het koudste gemeten uur trekt het advies de lijn niet meer door;
    daar geldt geen grens. Nieuw attribuut `koudste_meting` op de
    vriesprestatie-sensor.
  - De grens komt nooit onder wat de pomp bij dezelfde of een koudere
    buitentemperatuur aantoonbaar per uur leverde. Uren met minder (ontdooien,
    stille modus, ketel, het eigen waterplafond) trekken de grens niet omlaag.
  Testhuis, alleen november-data: bij −3/−5 °C van 4,1/2,9 naar 4,3/4,3 kW;
  over de hele winter bij −4/−6 °C van 5,2/4,5 naar 5,7/5,3 kW. De Power
  House-kalibratie is ongewijzigd.
- **Ontdooiing: de vastgehouden retour mag nog stijgen zolang er ontdooid
  wordt.** De ontdooivlag gaat zo'n zes minuten vóór de omkering aan, en in die
  minuten liep de retour soms nog op. Het advies rekende in het dal dan met de
  waarde van vóór de vlag (live gemeten: 28,28 in plaats van 28,40 °C). Nu volgt
  de vastgehouden waarde de retour omhoog tot het einde van de ontdooiing,
  nooit omlaag. Naspeling van 109 ontdooiingen: dip mediaan 0,30 → 0,23 K.

## v0.10.7-beta.12 — 2026-11-24

Aanvoeradvies (Tweakers 24-11):

- **Ontdooiingen zakken niet meer door in het advies.** Het advies rekent met
  de gemeten retour: retour + vraag / (1,16 · debiet). Bij een ontdooiing haalt
  de warmtepomp warmte uit het water, dat koude water komt een paar minuten
  later als retour terug, en alle adviezen zakten mee terwijl het huis niets
  anders nodig had. Wie het advies als waterplafond gebruikt, kreeg dat plafond
  soms net na een ontdooiing een half uur te laag. Nu houdt het advies tijdens
  en na een ontdooiing de retour van de tien minuten ervoor vast, tot de retour
  hersteld is (op 0,2 K, na minstens 5 minuten), tot 30 minuten na de laatste
  ontdooiing, of hoogstens 90 minuten. Het rekent nooit met minder dan de
  gemeten retour. Een ontdooiing wordt herkend aan de ontdooivlag van Quatt of
  OpenQuatt, of aan een thermisch vermogen onder −1000 W. Testhuis (duo,
  17–24 nov, 109 ontdooiingen): adviesdip van 2,4 K (p90 4,8 K) naar 0,2 K
  (p90 1,1 K). Nieuwe attributen `retour_vastgehouden` op beide adviezen en
  `retour_advies` op het MPC-advies; `return_temp` blijft de gemeten waarde.
- **De capaciteitsgrens komt niet meer onder het warmteverlies.** Het advies
  wordt begrensd op wat de warmtepomp volgens de vriescurve kan leveren. Die
  curve is het meeste dat de pomp ooit per uur leverde, niet wat hij kan:
  ontdooiingen, stille modus en het eigen plafond drukken dat getal, en onder
  de koudste meting wordt hij doorgetrokken. Bij een gebruiker gaf hij bij
  −2,8 °C hooguit ~2,5 kW, terwijl het huis 4,2 kW verloor. Het advies zakte
  tien uur lang van 31 naar 26 °C terwijl het kouder werd, en de kamer van
  19,6 naar 18,6 °C. Nu kapt de grens alleen nog de inhaalterm af; het
  warmteverlies zelf blijft altijd staan. Geldt voor alle adviezen, de
  vooruitblik en het voorspellende advies.
- **Geen blijvend tekort meer onder het setpoint.** De inhaalterm vraagt
  10·U per graad tekort, maar alleen zolang het tekort er is. Zit het geschatte
  warmteverlies te laag, dan blijft de kamer daardoor vast onder het setpoint
  staan (Tweakers 24-11: vijf uur lang 19,62 bij 20,0 °C; het verlies zat
  ~830 W te laag). Een nieuwe correctie telt het tekort langzaam op en schuift
  daarmee het balanspunt waar het advies mee rekent, zoals het I-deel van een
  PI-regelaar: integratietijd 48 uur, hoogstens ±3 K. Hij leert alleen als de
  max-water-bijsturing op dit advies stuurt, het advies niet begrensd is, het
  tekort binnen 1 K ligt en het setpoint al drie uur hetzelfde is (een
  nachtverlaging inhalen blijft werk voor de inhaalterm). Bewaard over
  herstarts. Nieuw attribuut `balanspunt_correctie_k` op het MPC-advies.

## v0.10.7-beta.11 — 2026-11-23

Zonnesensor (Tweakers 22/23-11):

- **De ijking van de zonnesensor blijft bewaard.** Om PV-vermogen om te
  rekenen naar zon is een schaal nodig, bepaald uit minstens 100 momenten met
  de zon boven 15° in de laatste 30 dagen. Eind november zijn dat er ~35 per
  dag, allemaal rond het middaguur. Met een kort logboek bleef de grafiek "Zon
  vandaag" daardoor tot de middag leeg en vulde hij zich daarna met
  terugwerkende kracht. Rond de jaarwisseling haalt bijna niemand de 100 nog,
  in het noorden komt de zon dan helemaal niet boven 15°. Nu wordt de laatste
  goede schaal per zonnesensor bewaard en gebruikt als het venster te weinig
  zon heeft. Attribuut `pv_schaal_bron` op de zonverwachting zegt waar hij
  vandaan komt: `gemeten`, `bewaard`, `aangevuld` of `lage_zon`.
- **De ijking komt niet meer uit de uuraanvulling.** Monsters van vóór de
  zonnesensor krijgen PV uit de uurstatistiek van de recorder. Een uurgemiddelde
  vlakt de dag af, op heldere momenten 8 % te laag, en daardoor kwam de schaal
  6 % te laag uit en de gemeten zon 6 % te hoog (testhuis: 4,32 tegen 4,59 op
  dezelfde dagen; live 4,18, nu 4,73). De schaal komt nu eerst uit de eigen
  vijfminutenmonsters, dan de bewaarde schaal, en pas daarna uit de aanvulling.
  Voor de straling zelf telt de aanvulling nog wel.
- **Winterdrempel.** Is er nog niets bewaard (nieuwe installatie in de
  winter), dan wordt de schaal bepaald met de zon boven 10°. Op het testhuis
  gaf dat 4,75 tegen 4,74 boven 15°.
- **Alleen vermogen als zonnesensor.** De keuzelijst toont alleen sensoren met
  apparaatklasse vermogen. Een energiesensor (Wh, kWh, MWh) werd als W gelezen;
  hij wordt nu genegeerd, met één waarschuwing in het logboek en de reden op
  de zonverwachting.

## v0.10.7-beta.10 — 2026-11-22

Bevindingen na de installatie van beta.9:

- **Veilige uitlooptijd: de kortste van beide huismodellen.** Met alleen het
  2R2C gaf hij live 237 minuten tegen 145 bij het lerende huismodel; het 2R2C
  koelde in de afkoeltoets ruim een kwart te traag af. Attribuut `per_model`
  toont beide.
- **Strengere afkoeltoets.** Naast de 0,10 K mag de fout hoogstens 15 % van
  de gemeten daling zijn (met een ondergrens van 0,03 K). Op het testhuis
  valt het 2R2C daardoor voorlopig terug op het lerende huismodel; de kaart
  Modelvergelijking zegt waarom.
- **Afgiftemodel:** na het leren werken de stooklijnpunten (Quatt-advies,
  OpenQuatt-stooklijn) meteen bij; bleven tot de volgende analyse op de vaste
  retour. Bij een eerste installatie leert het tien minuten na het opstarten
  in plaats van na een uur.
- **Afwijkingssensoren rekenen de gemelde afwijking van de aanvoersensor eraf**
  (attribuut `aanvoer_correctie_k`). Op het testhuis was 0,88 K van een
  afwijking van −1,4 °C een niet-gekalibreerde PT1000. Wat stuurt of leert
  blijft op de ongecorrigeerde aanvoer: de regelaar meet met diezelfde sensor.

## v0.10.7-beta.9 — 2026-11-22

**Nieuwe namen.** De stuurbronnen heten naar wat ze meenemen, en elke knop heeft
overal dezelfde naam. Je instellingen blijven precies zoals ze waren; alleen wat
je leest is anders.

| Was | Nu |
|---|---|
| Stooklijn (bron) | **Buitentemperatuur** |
| MPC | **Buitentemperatuur + kamer** |
| Huismodel (1R1C) | **Huismodel + kamer** |
| Soundslider-compensatie | **Soundslider-sturing** |
| Aanvoertemperatuur begrenzing, Max aanvoertemperatuur instelling | **Max. aanvoertemperatuur** |
| Tabblad MPC | Tabblad **Huismodel en vooruitblik** |

- **Keuzehulp.** Bovenaan het tabblad Systeem staat een nieuwe kaart "Sturing:
  wat past bij jouw installatie": welke knop bij jouw regelaar hoort (CiC,
  OpenQuatt, OpenQuatt in Power House), hoe ze nu staan, en waar je op moet
  letten. In de opties staat bij de bronkeuze waarmee je begint, en de README
  heeft een nieuwe sectie "Choosing how to steer".
- **De max. aanvoertemperatuur begint bij een nieuwe installatie op
  "Buitentemperatuur + kamer"**, net als de soundslider: een knop die warmte
  begrenst, moet kunnen loslaten als de kamer achterblijft. Had je de max.
  aanvoertemperatuur al aan, dan blijft hij op de bron waarop hij stuurde.
- **Het sturingseffect bewaart de stand van de knoppen nu los van de namen.**
  Zo blijft een instelling één groep, ook na een hernoeming. De dagen die al
  bewaard waren, worden bij de update eenmalig omgezet.
- **README rechtgezet** op zes plekken die sinds beta.5 en beta.6 niet meer
  klopten: het advies "Buitentemperatuur + kamer" kan wel degelijk sturen (als
  je het als bron kiest), het huismodel kan sturen via "Huismodel + kamer", en
  het leert van het uurgemiddelde met ketel in plaats van één meting per uur.
- **Zon in de vooruitblik op de schaal waarop het huismodel leert.** De uren
  vooruit gaan met een factor naar wat Open-Meteo zegt als het uur er is
  (`zon_vooruitblik_factor`, pas na 60 zonuren, begrensd op 0,7–1,3). Bewust
  niet de factor gemeten / verwacht van de zonverwachtingssensor: de huismodellen
  leren hun zonfactor op de Open-Meteo-waarde van het lopende uur, en die factor
  zou de zon dan dubbel omlaag halen.
- **Het meetlogboek bewaart meer, en kleiner.** Naast kamer, buiten, warmte, zon
  en PV nu ook aanvoer, retour, debiet, opgenomen vermogen, kamersetpoint, de
  waarde op de max. aanvoertemperatuur en de stand van de drie knoppen, elke
  vijf minuten. Overgenomen uit de meting van het sturingseffect, dat ze al
  las maar alleen dagsommen bewaarde. Grondstof voor een afgiftemodel, een COP
  op buiten- én aanvoertemperatuur en een naspeler. Het bestand is compact
  opgeslagen: op een testlogboek van 74 dagen 0,7 MB in plaats van 2,3 MB.
  Een terugstap naar een oudere versie kan het nieuwe formaat niet lezen; het
  logboek blijft dan staan en wordt niet overschreven.
- **Het 2R2C rekent mee, maar pas als het de afkoeling kent.** De fit zet U en
  de totale gratis warmte vast op de warmteverliesanalyse en laat stookloze
  uren extra meetellen. Goedgekeurd voor gebruik is het pas na de gewone toets,
  dezelfde toets met de weken omgedraaid, en een afkoeltoets tegen het lerende
  huismodel. Dan rekenen de veilige uitlooptijd, de driftgrens van de
  prijsverschuiving en de kamerlijn in de vooruitblik ermee (`model_source:
  2r2c`, `driftmodel: 2r2c`); anders blijft alles op het lerende huismodel. De
  uitkomst wordt bewaard over een herstart (hoogstens 48 uur oud). Op het
  testhuis: twaalf uur vooruit 0,26 K in beide splitsingen (huismodel 0,43),
  afkoeling met de pomp uit 0,13 K tegen 0,20 K. De kaart Modelvergelijking
  toont of het in gebruik is en waarom niet.
- **Afgiftemodel: de aanvoer uit het vermogen, niet uit een geleende retour.**
  Eens per etmaal geleerd uit 60 dagen uurgemiddelden van de recorder
  (aanvoer, retour, debiet, warmte, kamer): `P = k·(T_water − T_kamer)^n`. Het
  rekent de stooklijnpunten (Quatt-advies en OpenQuatt-stooklijn) in plaats van
  een vaste retour van 28 °C en 800 l/u, de uren vooruit in de vooruitblik in
  plaats van de retour van nu, en het advies als de pomp stilstaat (dan is de
  retour afgekoeld water). Met draaiende pomp blijft het advies van nu op de
  gemeten retour. Op het testhuis, november, getoetst op andere weken dan
  geleerd: gemiddelde afwijking in de aanvoer 0,4 K, tegen 1,8 K te hoog met de
  vaste retour en 0,6 K met de retour van vier uur eerder. Attributen
  `afgiftemodel`, `afgiftemodel_reden`, `stooklijn_punten_bron`.
- **Prijsverschuiving: de COP rekent met de hogere aanvoer van een voller uur.**
  Met het afgiftemodel krijgt de verschoven reeks een COP volgens Carnot ten
  opzichte van de vlakke reeks (`cop_met_aanvoer`). Warmte samenballen kost
  aanvoertemperatuur; zonder deze correctie was de voorspelde besparing te
  gunstig. Uit de meting zelf is dat niet te leren: de aanvoer volgt de
  stooklijn en beweegt dus mee met buiten.
- **Naspeler.** Met een goedgekeurd 2R2C rekent de modelvergelijking elke nacht
  de laatste 21 dagen opnieuw door met een andere regelaar: zonder kamerterm,
  inhaalfactor 5, 10 en 20, en voorspellend. Op hetzelfde weer, dus in één
  nacht te vergelijken in plaats van weken A/B. Attribuut `naspeler`, tabel op de
  kaart Modelvergelijking. Een modeluitkomst, geen meting; het sturingseffect
  blijft de controle. Op het testhuis: kamerfout 0,34 K zonder kamerterm,
  0,14 K met factor 10, 0,10 K voorspellend, bij gelijke energie.
- **Voorspellend schaduwadvies** (`advies_voorspellend` op de MPC-sensor): de
  inhaalterm op de kamer over drie uur volgens het 2R2C, met de verwachte
  buitentemperatuur en zon. Stuurt niets; bedoeld om te zien wat het bij zware
  vloeren zou doen.
- **Plan nu (schaduw)**, nieuwe sensor `sensor.quatt_warmteanalyse_plan_nu`
  (alleen met een tarief): het vermogen van dit kwartier uit het verschoven
  plan van de prijsverschuiving, met het vlakke vermogen, de
  setpointverschuiving die erbij hoort en (met het afgiftemodel) de aanvoer.
  Stuurt niets.

Herstellingen na de review van 22-11:

- **Prijsverschuiving rekenwijze 3.** De driftgrens van het 2R2C en de
  aanvoer-COP veranderen de besparing; oude dagen tellen niet meer mee in het
  seizoenstotaal.
- **Aanvoer-COP tegen het minimumvermogen.** Ligt het vlakke vermogen onder
  het minimum, dan is het minimum de referentie: de installatie pendelt daar
  toch al. Op zachte dagen viel de voorspelde besparing te laag uit.
- **Afgiftemodel wordt bewaard.** Na een herstart sprongen de stooklijnpunten
  anders tot het eerste leren terug naar de vaste retour. Een mislukte poging
  probeert het volgende uur opnieuw in plaats van een dag later.
- **Kamerlijn en driftgrens uit hetzelfde 2R2C**, en de kaart zegt met welk
  model de driftgrens rekent.
- **Gevelzonvariant met dezelfde ankers** als de hoofdvergelijking.
- **Bron Buitentemperatuur bij stilstaande pomp** rekent met het afgiftemodel
  in plaats van afgekoeld retourwater (attribuut `aanvoer_uit`).
- **Goedkeuring van het 2R2C vervalt** na 48 uur zonder nieuwe meting, en een
  afkoelfout die geen getal is keurt niet meer goed.
- **Meetlogboek:** het tijdstip staat elke dag voluit, zodat een onleesbare
  regel niets verschuift; opmaken en inlezen gebeuren buiten de event loop.
  Komt er tijdens het opslaan een monster bij, dan staat daarna weer een
  uitgestelde opslag klaar (anders kon een herstart tot een uur kosten).
- **Aanvoer-COP:** ook het verschoven vermogen wordt op het minimum geklemd;
  een restje eronder kreeg anders een COP-bonus.
- **Kaarten:** de prijsverschuiving geeft geen sjabloonfout meer zonder
  driftgrens; de modelvergelijking zegt niet meer "In gebruik" na een verlopen
  goedkeuring.
- **Bron Buitentemperatuur** zonder kamersensor rekent met het kamerdoel in
  plaats van een vaste 20 °C.
- **Prijsverschuiving:** attribuut `per_model` verdeelt het seizoenstotaal naar
  driftmodel en aanvoer-COP.
- **Afgiftemodel:** een recorder die blijft falen geeft één waarschuwing, niet
  elk uur een traceback.
- **Stooklijnpunten met het afgiftemodel** rekenen met de kamer waarbij het
  model geleerd is, niet met vast 20 °C. Het advies voor de max.
  watertemperatuur (ondergrens bij -10 °C) neemt het hoogste van afgiftemodel
  en vaste retour: het afgiftemodel wordt daar doorgetrokken buiten wat het
  gezien heeft.
- **Bron Buitentemperatuur** heeft bij een stilstaande pomp geen retour nodig
  en volgt de kamer en het kamerdoel.
- **Event loop:** kamermediaan, 2R2C-begintoestand, kamerlijn en zonverwachting
  kopiëren alleen het deel van het meetlogboek dat ze nodig hebben.
- **Recorder:** `afgiftemodel` en `advies_voorspellend` op de MPC-sensor gaan
  niet meer de geschiedenis in.
- **Keuzehulp:** de bronnamen komen uit het attribuut `bron_namen`.

## v0.10.7-beta.8 — 2026-11-22

- **De soundslider zet je eigen geluidsniveaus terug.** Bij het inschakelen
  onthoudt de integratie wat er in de Quatt-app stond voor dag en nacht. Die
  stand komt terug als je de compensatie uitzet, bij herladen en bij het
  stoppen van Home Assistant. Tot nu toe gingen beide selects naar het
  ingestelde maximum. De compensatie gaat ook nooit boven je eigen stand: een
  nachtlimiet uit de app blijft gelden (die verdween tot nu toe bij het
  inschakelen). Stond de compensatie al aan bij het bijwerken, dan geldt het
  oude gedrag tot de eerste keer dat Home Assistant netjes stopt.
- **Herladen met de soundslider uit laat de niveaus staan.** Elke opgeslagen
  optie herlaadt de integratie, en dat zette de niveaus terug, ook met de
  switch uit.
- **De soundslider-watchdog werkt ook na een herstart.** Kwam er na een
  herstart geen advies, dan bleef een laag niveau tot een etmaal staan.
- **Geen herhaalde schrijfacties meer.** Na een time-out schreef de
  soundslider elke vijf minuten beide selects opnieuw, ook als ze al goed
  stonden. Nu alleen als er echt iets verandert.
- **Een bevroren sensor stuurt de soundslider niet meer.** Aanvoer, debiet en
  advies die een half uur niets gemeld hebben, tellen als onbekend.
- **Twee Quatt-installaties in één Home Assistant:** soundslider en max.
  aanvoertemperatuur schrijven nu naar de CiC van de eigen installatie, niet
  naar de eerste die gevonden wordt.
- **Max. aanvoertemperatuur: minder schrijfacties.** Ruis in het advies rond
  een afrondingsgrens gaf tot 48 schrijfacties per etmaal. De hysterese kijkt
  nu naar hoeveel het advies echt verandert.
- **Het optiescherm stelt geen CiC-knop meer voor bij de max.
  aanvoertemperatuur.** Wie opsloeg, legde die vast, en met OpenQuatt erbij
  werd er dan naar een knop geschreven die niets doet. Leeg betekent: de
  integratie kiest zelf, met OpenQuatt voorop. Wie al een knop had opgeslagen,
  houdt die; maak het veld leeg om de automatische keuze te krijgen.
- **Een hernoemde warmtevraag-sensor wordt herkend.** De max.
  aanvoertemperatuur stapt opzij zodra de warmtevraag OpenQuatt aanstuurt; dat
  werkte alleen met de standaardnaam van de sensor.
- **Modelvergelijking:** een meetfout die geen getal is, telt niet meer als
  "beter op weggehouden data".
- **Geen valse melding "covariantie hersteld" meer bij een herstart.** De
  controle uit beta.7 las een gezond, rijp huismodel soms als kapot en paste
  het dan een beetje aan. Nu wordt alleen een echt ongeldig model hersteld.
- **Een advies dat geen getal is, schrijft geen maximum meer.** De max.
  aanvoertemperatuur kon dan op het maximum van de knop (70 °C) komen.
- **Minimaal Home Assistant 2024.8.** Het optiescherm met secties (beta.6)
  werkt niet op oudere versies; de opgegeven minimumversie was nog 2024.1.

## v0.10.7-beta.7 — 2026-11-21

- **Een nieuw huismodel leert stabiel, ook als het in het stookseizoen
  begint.** Het lerende huismodel (1R1C) zet zijn warmtecapaciteit in uren
  zonder warmtevraag even vast. De rekenstap die dat deed, liet de
  onzekerheden van het model daarbij uit elkaar lopen, en zodra de
  warmtecapaciteit weer meedeed kon het model de verkeerde kant op leren.
  Nagespeeld op echte meetdata: een model dat half oktober begon, stond met de
  oude rekenstap 1% van de tijd aan en eindigde met een zonnewinst van 58; met
  de nieuwe 89%, met normale waarden. Een draaiend model merkt er weinig van,
  maar zou na een paar maanden met veel uren zonder warmtevraag (het voorjaar)
  ook ontsporen. Een opgeslagen model waarvan de onzekerheden al ongeldig
  waren, wordt bij het laden hersteld.
- **Een sensor die "nan" doorgeeft, verstoort niets meer.** Zo'n waarde werd
  als getal gelezen. Het stooklijnadvies werd dan 55 °C met status "advies",
  en één zo'n meting zette het huismodel blijvend uit. Nu telt "nan" of "inf"
  als onbekend, slaat het huismodel zo'n uur over en schrijft het
  meetlogboek hem niet weg. Een huismodel dat al door een NaN geraakt was,
  begint opnieuw vanaf de warmteverliesanalyse.
- **De max. aanvoertemperatuur gaat terug naar je eigen instelling.** Voor de
  eerste aanpassing onthoudt de integratie wat er stond. Die waarde komt terug
  als je de bijsturing uitzet, bij het stoppen van Home Assistant, als het
  advies langer dan een uur wegblijft, als de warmtevraag OpenQuatt
  rechtstreeks gaat aansturen, en voor de oude regelaar als er van CiC naar
  OpenQuatt gewisseld wordt. Tot nu toe bleef het laatste plafond in al die
  gevallen staan, ook een laag plafond uit zacht weer tot in de vorst. Heb je
  de waarde intussen zelf veranderd (bijvoorbeeld in de Quatt-app), dan blijft
  jouw waarde staan. Na een herstart staat het plafond tot de eerste
  aanpassing (standaard 30 minuten) op je eigen instelling.
- **Na uitschakelen meldt de adviessensor niet meer "wordt automatisch
  bijgestuurd".** De bijsturing bleef na uitschakelen intern geregistreerd.
- **Een regelaar die geen minimum of maximum doorgeeft, krijgt geen
  plafond meer.** Er werd dan 20 °C geschreven.

## v0.10.7-beta.6 — 2026-11-21

- **Het huismodel telt de gasketel mee.** Het lerende huismodel (1R1C) en het
  5-minutenlogboek rekenden alleen met de warmte van de warmtepomp; de
  warmteverliesanalyse telde de ketel al wel mee. Bij een hybride die
  bijspringt zag het model de kamer opwarmen zonder warmte, en leerde het een
  negatieve warmtecapaciteit en een veel te grote zonnewinst (gemeld op
  Tweakers). Nu rekent het met warmtepomp plus ketel. De ketelmeting van Quatt
  bevat geen tapwater.
- **Het huismodel leert van het uurgemiddelde.** In plaats van één meting op
  het hele uur gebruikt het nu het gemiddelde van de 5-minutenmetingen. Een
  bijspringende ketel stookt in korte stoten, en die mist één meting per uur
  of telt hij als een heel uur. Zonder ketel verandert er vrijwel niets.
- **Een ontspoord huismodel begint opnieuw.** Een model met een
  warmtecapaciteit van nul of lager herstelt zich anders pas na weken. Het
  begint nu opnieuw vanaf de warmteverliesanalyse, bij het opstarten en na
  elke uurupdate, met een melding in de log.
- **Bekende beperking:** vloerverwarming met een bijspringende ketel blijft
  lastig voor het huismodel. De warmte gaat eerst de dekvloer in, en dat kan
  dit eenvoudige model niet volgen. Het blijft dan terecht op de terugval; de
  sturing heeft daar geen last van.
- **De optiepagina is opgedeeld in secties, met een helptekst bij elk veld.**
  Tot nu toe was het één lijst van 45 velden zonder uitleg. Nu zijn er zes
  secties: Huis en comfort, Max. aanvoertemperatuur, Soundslider (alleen CiC),
  Prijsverschuiving, Analyse en Metingen. Een knop die uit staat is ingeklapt,
  en de metingen ook, omdat de auto-detectie die meestal zelf vindt. De
  omschrijving zegt waar de warmtevraag naar OpenQuatt wordt ingesteld (in
  OpenQuatt), en de sectie Max. aanvoertemperatuur waarschuwt dat die niet
  bij OpenQuatt in Power House hoort. De instellingen worden bewaard zoals
  voorheen: er verandert niets aan een bestaande installatie. Een ongeldige
  datum of een dynamisch tarief zonder prijssensor wordt nu bovenaan het
  formulier gemeld.
- **Opgeruimd:** de vertalingen van de OTGW-compensatie (die bestond al lang
  niet meer), dode velden bij de eerste configuratie, en twee constanten met
  OTGW in de naam die de soundslider gebruikte.

## v0.10.7-beta.5 — 2026-11-21

- **Nieuwe sensor "Sturingseffect": wat de knoppen opleveren.** De
  foutsensoren meten hoe dicht een advies bij de aanvoer ligt die de
  installatie zelf koos, en dat zegt niet of sturen helpt. Deze sensor houdt per
  dag bij hoe de knoppen stonden (max. aanvoertemperatuur, soundslider,
  warmtevraag naar OpenQuatt, en met welke bron) en wat dat opleverde: kamer ten opzichte van het setpoint
  en uren te koud, kWh stroom per graaddag en COP, compressorstarts per
  stookuur, het aandeel gas, en hoe vaak de aanvoer tegen de ingestelde max.
  aanvoertemperatuur aanliep.
  Per instelling staan de gemiddelden naast elkaar, zodat je een week op
  "stooklijn" en een week op "MPC" kunt vergelijken op comfort en verbruik.
  Met alle knoppen uit meet hij de referentie. Kaart "Sturingseffect" op het
  tabblad Systeem. Het is geen harde A/B-test: weer en gedrag verschillen per
  week, dus vergelijk over meerdere weken.
- **Het lerende huismodel (1R1C) als stuurbron.** Naast "Stooklijn" en "MPC"
  kan de max. aanvoertemperatuur en de soundslider nu ook op "Huismodel (1R1C)"
  sturen: het warmteverlies, de zon van nu en de constante warmtewinst uit het
  lerende model, met dezelfde kamercorrectie en capaciteitsgrens als MPC. Dat
  de rechte lijn beter stuurt dan het 1R1C is in november alleen op één huis
  vastgesteld, met een 1R1C dat toen nog een fout in de constante warmtewinst
  had. Met deze bron en het sturingseffect is het op meer huizen te meten.
  Zolang het huismodel niet online is, stuurt deze bron met het MPC-advies; dat
  staat op de kaarten en apart in het sturingseffect ("terugval op MPC"). Nieuwe
  sensor `sensor.quatt_warmteanalyse_1r1c_aanbevolen_aanvoertemperatuur`, ook als
  lijn in de grafiek "Advies vs Werkelijk". De omschrijving van MPC zegt nu dat
  het niet met het lerende huismodel rekent. De warmtevraag naar OpenQuatt krijgt
  bewust geen bronkeuze: Power House corrigeert zelf voor de kamer, dus een
  kamercorrectie hier zou dubbel tellen.
- **Per knop kiezen welk model stuurt.** De max. aanvoertemperatuur en de
  soundslider-compensatie kiezen nu allebei uit dezelfde lijst: "Stooklijn"
  (alleen buitentemperatuur) of "MPC" (warmteverlies plus kamercorrectie: hoger
  als de kamer onder het setpoint zit, lager als hij erboven zit). Tot nu toe had
  alleen de max. aanvoertemperatuur die keuze, en volgde de soundslider-compensatie altijd MPC. De
  keuzelijst laat nu ook zien wat elke bron doet. De standaarden blijven zoals
  ze waren (max. aanvoertemperatuur: Stooklijn, soundslider: MPC), dus zonder iets te veranderen
  stuurt alles hetzelfde als voorheen.
- **Attributen van de soundslider-compensatie hernoemd.** `mpc_advised`,
  `mpc_advies_status` en `mpc_error` heten nu `advies`, `advies_status` en
  `advies_fout`, omdat het advies niet meer per se van MPC komt. Nieuw zijn
  `advies_bron` en `advies_entiteit`. Gebruik je de oude namen in een eigen
  automatisering of kaart, pas die dan aan. Het meegeleverde dashboard is
  bijgewerkt en toont ook op welk model de compensatie stuurt.
- **Het stooklijnadvies zegt waarom er geen advies is** (`advies_status`:
  `geen_vraag` boven het balanspunt, `geen_invoer` als een meting ontbreekt),
  net als het MPC-advies. Zo stapt de soundslider-compensatie ook op de stooklijn
  omlaag als er niets te stoken valt, in plaats van na tien minuten naar het
  maximum te gaan.
- **"Geluidsniveau" heet nu "soundslider"**, zoals in de Quatt-app: in de
  opties, de namen van de switch en de sensor, en op de dashboardkaarten
  ("Soundslider-compensatie", "Soundslider & gasketel"). De entity-ID's blijven
  hetzelfde, dus automatiseringen werken door. Bij het nachtvenster staat nu
  dat het gelijk moet zijn aan de nachttijden in de Quatt-app.
- **Duidelijkere namen in het sturingseffect**: de stand leest als
  `max. aanvoertemp: MPC · soundslider: uit · warmtevraag OpenQuatt: uit`, met
  dezelfde woorden als in de opties. "Gepauzeerd (warmtevraag stuurt)" betekent
  dat de warmtevraag OpenQuatt Power House rechtstreeks aanstuurt en de max.
  aanvoertemperatuur dan niets schrijft.
- **README:** de max. aanvoertemperatuur hoort niet bij OpenQuatt in Power House.
  Daar is de maximale watertemperatuur een veiligheidsbegrenzer, geen stuurknop.

## v0.10.7-beta.4 — 2026-11-21

- **De vooruitblik zonder huismodel rekent zoals het advies.** Zolang het
  huismodel nog niet geleerd is (`batch_fallback`), rekende de vooruitblik met
  de stooklijn. Hij trok de verwachte zon af en kende geen inhaalterm en geen
  capaciteitsgrens. Uur +0 lag daardoor naast het advies, en het leek alsof de
  aansturing de kamertemperatuur negeerde (gemeld op Tweakers). Nu rekent elk
  uur met dezelfde berekening als het advies, dus +0 is het advies. Het extra
  vermogen om een kamer onder het setpoint bij te trekken telt alleen in uur
  +0: hoe snel de kamer daarna bijtrekt hangt van de thermische massa af, en
  die is zonder huismodel nog niet bekend. Vanaf +1 wordt een tekort dus
  onderschat; de kaart legt dat uit. Omdat de zon niet meer wordt afgetrokken,
  kunnen de getallen op zonnige uren hoger uitkomen dan voorheen. Het
  advies zelf verandert niet. Nieuw attribuut `vooruitblik_basis`.

## v0.10.7-beta.3 — 2026-11-21

- **Het huismodel komt weer online op een nieuwe installatie.** Sinds
  v0.10.7-beta.2 staat de constante warmtewinst vast op de
  warmteverliesanalyse, en leert het model hem dus niet meer zelf. De
  convergentiecheck telde hem toch mee als parameter die 48 updates nodig had.
  Een model dat met die vaste waarde begon (een nieuwe installatie, of een
  model dat bij de update nog geen 48 bruikbare uren had) bleef daardoor
  voorgoed op `batch_fallback` staan. Nu tellen alleen de parameters die het
  model zelf leert. Een model dat al `online` stond merkte hier niets van. Het
  MPC-advies rekent met het batchmodel en was niet geraakt.
- **Geluidsniveaucompensatie controleert wat de CiC werkelijk heeft.** De
  compensatie schreef alleen bij een stap en las de selects nooit terug.
  Binnen de dode band gebeurt er soms urenlang niets, en een afwijking bleef
  dan staan: een schrijfactie die niet aankwam, of een herstart (het niveau
  komt uit de vorige state, de CiC kan intussen iets anders hebben). Gemeld
  op Tweakers: de integratie stond op `library`, de CiC een hele nacht op
  `building87`, en de kamer zakte een halve graad. Nu leest elke cyclus
  beide selects terug. Wijkt er een twee cycli achter elkaar af, dan wordt
  hij teruggezet; na een herstart meteen. Nieuwe attributen `cic_day`,
  `cic_night`, `corrections` en `last_correction`. Let op: een niveau dat je
  in de Quatt-app wijzigt terwijl de compensatie aan staat, wordt nu binnen
  tien minuten teruggezet. Zet de compensatie uit om het met de hand te doen.

## v0.10.7-beta.2 — 2026-11-20

Betaversie waarin het huismodel de kamer niet meer te warm voorspelt.

- **Het huismodel (1R1C) voorspelt de kamer niet meer te warm.** De constante
  warmtewinst (bewoners, apparaten) leerde het model zelf, en die groeide mee
  met de warmtecapaciteit: op het gemeten huis 1.406 W, terwijl het balanspunt
  van de warmteverliesanalyse ~970 W zegt. Het model voorspelde de kamer na
  12 uur 0,7 °C te warm en scoorde in de modelvergelijking slechter dan "niets
  doen". Nu staat de constante warmtewinst vast op U × (kamertemperatuur −
  balanspunt) uit de warmteverliesanalyse, en volgt hij die analyse. Nagespeeld
  op vier weken echte data: de warmtecapaciteit blijft stabiel rond 14.000
  Wh/K en de voorspelfout op 12 uur daalt van 0,66 naar 0,41 K (niets doen:
  0,46 K). Dit raakt de vooruitblik (T binnen, buffer), de veilige
  uitlooptijd, de opgeslagen warmte en de basisreeks van de prijsverschuiving;
  het MPC-advies niet. Een bestaand model schakelt bij de eerste analyse na de
  update om en heeft een paar dagen nodig om C bij te stellen.
- **Kaart "Thermisch model"** zegt waar de constante warmtewinst vandaan komt.
- **Kaart "Modelvergelijking":** de zin over de geleerde richtingen staat
  weer onder de tabel in plaats van erin, en de getallen breken niet meer af.

## v0.10.7-beta.1 — 2026-11-20

Betaversie over de zon: het goede uur, een optionele zonnesensor, en een sensor die meet hoe goed de zonverwachting is.

- **De zon kwam een uur te laat.** Open-Meteo geeft de straling als gemiddelde
  over het voorafgaande uur, met het eind van dat uur als stempel. De integratie
  las die waarde als het lopende uur. Gemeten tegen PV-opbrengst paste de oude
  reeks het best bij het uur ervóór, en het zwaartepunt van de dag lag 0,8 uur
  te laat. Alle modellen, de vooruitblik en het meetlogboek krijgen nu de zon
  van het goede uur.
- **Zonnesensor (optioneel).** Stel het PV-vermogen van je installatie in; meer
  hoeft niet. Het PV-vermogen gaat mee in het meetlogboek. Op het gemeten huis
  voorspelde het 2R2C met de zon op de ramen (uit PV) de kamer 14–20 % beter dan
  met horizontale straling.
- **Richting van panelen en ramen wordt geleerd.** De panelen eens per etmaal
  uit een jaar PV-statistiek (bij de juiste richting heeft de opbrengst op
  heldere dagen de vorm van de zonnestand; op het gemeten huis 180°, gelijk aan
  de omvormer). De ramen grof in de nachtelijke modelvergelijking: vijf
  richtingen, de beste op twee onafhankelijke toetsen. Op het gemeten huis
  voorspelde alles tussen 135° en 250° even goed; oost en west waren duidelijk
  slechter. Beide staan op het dashboard.
- **Modelvergelijking met gevelzon.** Met een zonnesensor fit de
  modelvergelijking het 2R2C ook op de zon zoals de ramen hem zien, naast het
  huidige. Voor het verleden wordt PV aangevuld uit de uurstatistiek van de
  recorder, zodat er meteen een uitkomst is. Beide zonfactoren staan als
  attribuut in de historie, zodat te zien is of ze stabiliseren. Het stuurt
  niets aan.
- **Nieuwe sensor `zonverwachting`.** Bij elke ophaling wordt vastgelegd wat
  Open-Meteo voor de komende twaalf uur verwacht. Elk uur wordt dat gescoord
  tegen wat er kwam: gemeten met de zonnesensor, of zonder zonnesensor tegen de
  laatste verwachting. Per vooruitkijktijd (1, 2, 3, 6, 12 uur) de afwijking en
  de fout, met een zonnesensor ook naast "helderheid van nu aanhouden" en een
  correctiefactor. De stand is de fout op drie uur vooruit.
- **Dashboard:** tabel "Zonverwachting", grafieken "Zon vandaag — verwacht en
  gemeten" en "Leren over de zon — per meting", en een regel voor de gevelzon in
  de modelvergelijking.

## v0.10.6 — 2026-11-20

Stabiele afsluiting van v0.10.6-beta.1 t/m beta.11, zonder codewijzigingen
ten opzichte van beta.11. Voor wie geen beta's volgt, alles sinds v0.10.5:

**Nieuw**

- **Stookgrens en nominaal vermogen van de CiC zelf invullen** in de opties.
  De CiC geeft ze niet door en de Quatt-app toont ze niet. Ingevuld krijg je
  een concreet advies "van X naar Y"; leeg blijft onbekend, er wordt niets
  geschat.
- **Marge op de bijsturing van de max-aanvoertemperatuur**, standaard 2 °C.
  Het advies is wat het huis nodig heeft; het plafond moet daar ruimte boven
  laten, anders kreeg het huis structureel te weinig. Wie de bijsturing al
  gebruikt, krijgt de marge automatisch; zet hem op 0 voor het oude gedrag.
- **Melding als de aanvoersensor afwijkt** (onder Reparaties): als die over
  minstens 12 uur stoken 0,3 °C of meer naast de wateruitgang van de
  warmtepomp ligt. Bij OpenQuatt verhelpt de kalibratie van de watersensoren
  dat.
- **Kolom "T binnen (2R2C)" in de vooruitblik**: de kamer volgens het
  2R2C-model bij hetzelfde vermogen, zodra de modelvergelijking het 2R2C heeft
  goedgekeurd.
- **Zonneplan-prijzen** worden gelezen door de prijsverschuiving, ook de
  oudere Zonneplan ONE-vorm.

**Verbeterd**

- **Rustiger en nauwkeuriger MPC-advies.** Het basisdeel komt uit de
  warmteverliesanalyse. Een kamertekort wordt ingehaald met 10 × het
  warmteverlies per graad × het tekort, in plaats van binnen één uur, en het
  advies is begrensd op wat de warmtepomp kan leveren. Nagerekend over 10
  dagen: gemiddeld binnen 0,1 °C van de werkelijke aanvoer.
- **Gladgestreken debiet**: geen adviespieken van 40 °C en meer na een
  pompstart.
- **De vooruitblik rekent zoals het advies.** Uur +0 is het advies van nu, en
  T binnen laat zien hoe snel het huis werkelijk opwarmt.
- **Geluidsniveau-compensatie** stapt een niveau omlaag als de kamer al warm
  genoeg is, in plaats van vrij spel te geven. De MPC-sensor heeft daarvoor
  het attribuut `advies_status`.

**Opgelost**

- De sensor met de ingestelde max-aanvoertemperatuur stond na een herstart op
  "Unknown"; nu toont hij de vorige waarde.
- Spookpunt bij 20 °C in de temperatuurgrafieken, en misleidende waarden in de
  legenda.

## v0.10.6-beta.11 — 2026-11-20

Betaversie zonder spookpunt in de temperatuurgrafieken.

- **Geen spookpunt meer bij 20 °C.** In "Huis thermisch profiel", "COP vs
  Buitentemperatuur" en "Optimale stooklijn" staat de buitentemperatuur op een
  tijd-as, met 20 °C als "nu". De grafiekkaart verlengt de laatste waarde
  standaard tot nu, en zo verscheen het laatste dagpunt een tweede keer
  helemaal rechts (bijv. 2.817 W bij 20 °C). De legenda toont geen waarden meer:
  dat was dezelfde laatste waarde met de eenheid van de sensor ("2.817 W/°C") of
  "N/A" bij de lijnen.

## v0.10.6-beta.10 — 2026-11-20

Herstelversie: de MPC-sensor is weer leesbaar.

- **MPC-sensor weer leesbaar.** In beta.8 en beta.9 kon Home Assistant de
  MPC-adviessensor niet naar JSON omzetten: het nieuwe veld `begrensd` in de
  vooruitblik was een numpy-boolean. De API gaf een 500-fout en het dashboard
  kreeg de sensor niet binnen. Nu een gewone `true`/`false`.

## v0.10.6-beta.9 — 2026-11-20

Betaversie met de kamer volgens het 2R2C in de vooruitblik.

- **De vooruitblik toont ook de kamer volgens het 2R2C.** Nieuwe kolom
  "T binnen (2R2C)": wat het vermogen uit de tabel met de kamer doet volgens
  het 2R2C-model. Dat voorspelt de kamer beter (twaalf uur vooruit 0,27 K, 46%
  beter dan het 1R1C), en laat bij een huis met een zware vloer zien dat de
  lucht eerst sneller opwarmt en daarna afvlakt. Het vermogen in de tabel komt
  nog steeds uit het 1R1C: het 2R2C rekent alleen mee. De kolom blijft leeg
  zolang de modelvergelijking het 2R2C niet heeft goedgekeurd; de reden staat
  onder de tabel.

## v0.10.6-beta.8 — 2026-11-20

Betaversie waarin de vooruitblik rekent zoals het advies.

- **De vooruitblik rekent zoals het MPC-advies.** Sinds beta.6 rekent het
  advies met warmteverlies + een inhaalterm, begrensd op wat de warmtepomp kan.
  De vooruitbliktabel rekende nog op de oude manier: het hele tekort binnen één
  uur inhalen, zonder grens. Bij een zwaar huis (± 21 kWh/K) en 0,8 °C tekort
  toonde +0 daardoor 21 kW en 52,9 °C, naast een advies van 36,8 °C. Nu rekent
  elk uur van de tabel met dezelfde functie als het advies, met de
  kamertemperatuur die het model voor dat uur voorspelt. Uur +0 is daarmee
  gelijk aan het advies van nu, en T binnen laat zien hoe snel het huis
  werkelijk opwarmt. De kolom "Aanvoer (geen zon)" volgt een kamer zonder zon.
  De prijsverschuiving rekent ongewijzigd.

## v0.10.6-beta.7 — 2026-11-20

Betaversie die de dynamische prijzen van Zonneplan leest.

- **Zonneplan-prijzen worden herkend.** De prijsverschuiving bleef op € 0 staan
  en de grafieken van het komende etmaal bleven laden: de attributen van
  Zonneplan (`start_date` met een geneste `price_tax_included: {amount: …}`)
  werden niet gelezen. Nu wel, met de prijs inclusief belasting. Zonneplan
  rekent in 10⁻⁷ euro; de reeks wordt op de toestand van de sensor gelijkgezet,
  zodat de bedragen in euro's kloppen. Dat geldt ook voor de oudere Zonneplan
  ONE-vorm (`datetime` + `electricity_price`).

## v0.10.6-beta.6 — 2026-11-18

Betaversie met een rustiger aanvoeradvies en een controle op de aanvoersensor.

- **Een tekort wordt niet meer binnen één uur ingehaald.** Stond de kamer onder
  het setpoint, dan wilde het MPC-advies dat binnen een uur goedmaken. Hoeveel
  vermogen dat vroeg, hing af van de warmteopslag van het huis: bij een zware
  vloer gaf 0,3 °C tekort al meer dan 6 kW extra, en bleef het advies
  urenlang op het maximum hangen. Nu is het extra vermogen 10 × het
  warmteverlies per graad × het tekort. Bij een huis dat 230 W per graad
  verliest is 0,3 °C tekort ~690 W extra, ongeveer 0,7 °C meer aanvoer. Een
  kamer boven het setpoint verlaagt het advies op dezelfde manier.
- **Het basisdeel van het advies komt uit de warmteverliesanalyse.** Het
  zelflerende model kwam de afgelopen weken 300–400 W te laag uit; de
  warmteverliesanalyse klopte op het gemiddelde tot op 1%. Nagerekend over
  10 dagen: het advies ligt gemiddeld binnen 0,1 °C van de werkelijke
  aanvoer (was +0,4 °C), 's nachts, overdag en met zon, en schiet nog maar
  0,4% van de tijd meer dan 2 °C te hoog (was 2,5%). Het zelflerende model
  blijft de vooruitblik, de uitlooptijd en de opgeslagen warmte voeden.
- Nieuwe attributen op de MPC-sensor: `heat_demand_w` (warmteverlies),
  `inhaal_w`, `inhaalfactor`, `net_demand_w` (de som) en `advies_basis`.
- **Melding als de aanvoersensor afwijkt.** De integratie vergelijkt op
  stabiele stookmomenten de aanvoertemperatuur met de wateruitgang van de
  warmtepomp. Ligt die er over minstens 12 uur stoken 0,3 °C of meer naast,
  dan verschijnt er een melding onder Reparaties. Aanleiding: een
  niet-gekalibreerde OpenQuatt-aanvoersensor las 0,7 °C te hoog, waardoor elk
  advies te laag leek. Wie OpenQuatt gebruikt, lost dat op met de kalibratie
  van de watersensoren; de melding verdwijnt daarna vanzelf.

## v0.10.6-beta.5 — 2026-11-18

Betaversie met een kleine reparatie aan de aanvoertemperatuur-bijsturing.

- **Geen "Unknown" meer na een herstart.** De sensor met de ingestelde
  max-aanvoertemperatuur stond na een herstart of het herladen van de
  integratie op Unknown, tot de bijsturing weer iets schreef (tot een
  interval later). Daardoor verdween ook de dashboardkaart "Aanvoertemperatuur
  begrenzing", terwijl de warmtepomp gewoon op de vorige waarde stond. Nu
  toont de sensor in die tijd de vorige waarde. Het nieuwe attribuut
  `hersteld` staat op `true` zolang dat zo is.
- De bijsturing zelf schrijft na een herstart nog steeds meteen bij de eerste
  controle, zodat een gewijzigde marge of bron direct doorkomt.

## v0.10.6-beta.4 — 2026-11-18

Betaversie voor wie de integratie de max-aanvoertemperatuur laat bijsturen.

- **Marge tussen advies en plafond.** De bijsturing schreef het advies precies
  als maximale aanvoertemperatuur. Dat advies is wat het huis nodig heeft,
  terwijl de warmtepomp al terugregelt vóórdat hij het plafond haalt. Het huis
  kreeg zo structureel te weinig, en een tekort na een setpointverhoging werd
  nooit ingehaald: de warmtepomp bleef op een paar honderd watt hangen. Nu
  komt er een instelbare marge bovenop, standaard 2 °C (0–10). Wie de
  bijsturing al gebruikt, krijgt die marge na de update automatisch; zet hem
  op 0 voor het oude gedrag.
- De marge staat als attribuut `margin_c` op
  `sensor.quatt_warmteanalyse_max_aanvoertemperatuur_instelling` en als regel
  op de dashboardkaart "Aanvoertemperatuur begrenzing".
- README: de bijsturing zet een plafond, geen doel. Alleen het MPC-advies
  haalt een tekort in de kamer in; het stooklijnadvies kijkt alleen naar
  buiten. Voor deze bijsturing is `mpc` dus de betere bron.

## v0.10.6-beta.3 — 2026-11-17

Betaversie tegen de pieken van 40 °C en meer in het MPC-advies.

- **Gladgestreken debiet in de adviezen.** Het aanvoeradvies deelt de
  warmtevraag door het debiet. Na een pompstart loopt dat een paar minuten op
  vanaf ~200 l/h, en met dat momentane getal schoot het advies naar 42–46 °C.
  Nu rekent het advies met het hoogste van het momentane debiet en een
  gemiddelde over ~30 minuten draaien; stilstand telt niet mee. Nagespeeld op
  14 dagen: de pieken verdwijnen (hoogste advies 46,9 → 35,5 °C), de mediane
  afwijking ten opzichte van de werkelijke aanvoer blijft 0,62 K. Geldt voor
  het MPC-advies, de vooruitblik en het stooklijnadvies.
- Staat de pomp stil, dan rekent het advies met het normale debiet van jouw
  installatie in plaats van een vaste 800 l/h. Na een herstart van HA wordt
  dat gemiddelde opnieuw opgebouwd.
- **Capaciteitsplafond op het live MPC-advies.** De warmtevraag wordt begrensd
  op wat de warmtepomp bij de huidige buitentemperatuur kan leveren (de
  vriescurve uit de analyse). Een vangrail voor zware huizen met een groot
  tekort; de vooruitblik is niet begrensd.
- Nieuwe attributen op de MPC-sensor: `flow_effectief_lph`, `capaciteit_w` en
  `advies_begrensd`.
- De inhaalhorizon blijft één uur: een langere horizon voorspelde in het
  naspelen slechter.

## v0.10.6-beta.2 — 2026-11-17

Betaversie waarin je de instellingen van je Quatt CiC zelf kunt invullen.

- **Stookgrens en nominaal vermogen zoals ingesteld, in te vullen in de
  integratie-opties.** De CiC geeft ze niet door en de Quatt-app toont ze
  niet; navragen bij installateur of Quatt-support. Ingevuld wordt het advies
  "verhoog/verlaag van X naar Y" en telt een afwijking mee als aanpassing.
  Leeg laten betekent onbekend, zoals voorheen. Er wordt nooit een waarde
  geschat.
- Zelfde drempels als de Power House-kalibratie: de stookgrens via dezelfde
  regel, het vermogen vanaf 250 W verschil.
- Alleen voor de CiC: bij OpenQuatt wordt de stookgrens uitgelezen en gaat die
  voor.
- Dashboard: de regel "Ingesteld" toont de ingevulde waarde met *(handmatig
  ingevuld)*, of verwijst naar de opties. De samenvattingen hebben een
  ✅-variant voor ingevulde waarden die kloppen.
- Nieuwe bronwaarde `handmatig` in `stookgrens_bron` en
  `nominaal_vermogen_bron`; `nominaal_vermogen_huidig_w` is niet meer altijd
  leeg.

## v0.10.6-beta.1 — 2026-11-16

Betaversie met een fix in de geluidsniveau-compensatie.

- **Geluidsniveau-compensatie gaf vrij spel als de kamer al warm genoeg was.**
  Staat de kamer op of boven het setpoint, dan geeft het MPC-advies bewust geen
  waarde. De compensatie zag dat als een storing en zette het geluidsniveau na
  tien minuten op het maximum, terwijl de warmtepomp nog draaide. Gemeten op een
  echt huis: ~1x per dag bij zacht weer, mediaan 15 minuten, 2,6% van de
  draaiuren. Nu stapt de compensatie dan juist een niveau omlaag, net als bij
  een te warme aanvoer. Op het laagste niveau stuurt hij niets meer naar de CiC.
- De terugval naar het maximum blijft voor echte uitval: ontbrekende metingen,
  geen analysedata, of een MPC-sensor die unavailable is.
- De MPC-sensor heeft een nieuw attribuut `advies_status` (`advies`,
  `geen_vraag` of `geen_invoer`), en de compensatieswitch toont het als
  `mpc_advies_status`.

## v0.10.5 — 2026-11-12

Stabiele afsluiting van v0.10.5-beta.1 t/m beta.13, zonder codewijzigingen
ten opzichte van beta.13. Voor wie geen beta's volgt, alles sinds v0.10.4:

**Nieuw**

- **Tab Rendement & besparing** op het dashboard, met het rendement ten
  opzichte van de eigen norm en de prijsverschuiving. De MPC-tab gaat nu
  alleen over het model en het advies, met een uitlegkaart erbij.
- **Prijsverschuiving per kwartier.** Echte kwartierprijzen van een
  dynamische prijsbron, aan/uit-blokken van minstens 45 minuten, en geen
  heel uur meer op 0 W net onder het minimumvermogen.
- **Grafiek kamertemperatuur zonder en met verschuiven** (2R2C-model), zodat
  je ziet wat de prijsverschuiving met de kamer doet.
- **Advies voor de maximale watertemperatuur**, de instelling die wél in de
  Quatt-app staat. Het stooklijnadvies verschijnt alleen nog bij OpenQuatt
  in Heating Curve-modus.
- **Compressorstarts en draaiuren over 7 dagen per unit**, naast de starts
  van het laatste etmaal.
- **Meerdere Quatt-installaties in één Home Assistant**: elke installatie
  blijft bij haar eigen CiC (PR #2, met dank aan marnixt).

**Verbeterd**

- **Het online warmtemodel (1R1C) kent nu een constante warmtewinst**
  (bewoners, apparaten). Zonder die term zakte de warmtecapaciteit van het
  huis in het stookseizoen weg, waardoor opgeslagen warmte, veilige
  uitlooptijd en MPC-advies met een te snel afkoelend huis rekenden. Een
  bestaand model wordt automatisch uitgebreid; een al weggezakte capaciteit
  herstelt langzaam.
- **Modelvergelijking (2R2C tegen 1R1C)** leert op vijfminutenmetingen, fit
  zes uur vooruit, gebruikt vaste train- en testweken en overbrugt korte
  gaten. De kaart laat tijdens het wachten al de fout van het huidige model
  zien en zegt wanneer de trainingsdata naar verwachting compleet is.
- **De rendementskaart trekt een eerlijke conclusie**: ze toont de echte
  grens van de toets, en zegt bij minder dan 7 vergelijkbare stookdagen dat
  er te weinig dagen zijn.
- **README herschreven** voor nieuwe gebruikers.

**Opgelost**

- **Het dashboard wordt weer vanzelf aangemaakt** op Home Assistant 2025.2
  en later. Een bewust verwijderd dashboard komt niet terug; bij
  herinstallatie wel.
- **Het meetlogboek verliest geen metingen meer bij een herstart.**
- **De COP-bron springt niet meer heen en weer** tussen OpenQuatt en de
  Quatt-cloud als de warmtepomp stilstaat.
- **Geen "onbekende entiteit" meer in de instellingen** als er voor een
  meting geen sensor gevonden is.
- **Een knikpunt van precies 0 °C** werd als "onbekend" getoond.
- **Quatt-advies verwijst niet meer naar de Quatt-app** voor stookgrens en
  vermogen; die staan daar niet in.

## v0.10.5-beta.13 — 2026-11-09

Betaversie die laat zien wat verschuiven met de kamertemperatuur doet.

- **Nieuwe grafiek: kamertemperatuur zonder en met verschuiven.** Berekend met het
  2R2C-model, per kwartier, vanaf de gemeten kamertemperatuur en de uit het
  meetlogboek gereconstrueerde massatemperatuur. De lijnen verschijnen alleen als
  het 2R2C de modelvergelijking heeft gehaald; anders staat er waarom niet.
- **Bewust geen 2R2C-warmtevraag.** Die leunt op wat het model het slechtst kent:
  de stationaire balans en de niet-gemeten massatemperatuur. De verschuiving, de
  teller en de aansturing veranderen niet.
- `komend_etmaal` heeft nu het blok `kamer` en per punt `kamer_vlak_c` en
  `kamer_verschoven_c`.

## v0.10.5-beta.12 — 2026-11-09

Betaversie die de prijsverschuiving per kwartier doorrekent.

- **Geen heel uur meer 0 W net onder het minimum.** Een uur dat net onder het
  minimumvermogen van de warmtepomp uitkwam, viel volledig uit en de warmte
  belandde twee uur later als piek. Op 09-11-2026 stond het uur met een van de
  beste COP's zo op 0 W, en de kamer zakte in het plan 0,49 K in plaats van de
  toegestane 0,30 K. Nu is dat hooguit één kwartier.
- **De verschuiving rekent per kwartier.** Temperatuur, zon en warmtevraag blijven
  uurwaarden. Een dynamische prijsbron houdt zijn echte kwartierprijzen in plaats
  van een uurgemiddelde; bij een bron per uur krijgen de vier kwartieren dezelfde
  prijs. Een gat in de prijzen wordt niet opgevuld.
- **Aan/uit-blokken draaien minstens 45 minuten**, in lijn met de gemeten
  35–43 minuten. Tegen een draaiend uur aan mag een blok korter zijn. Restwarmte
  wordt over meerdere kwartieren verdeeld.
- `komend_etmaal.uren` heeft nu 96 punten, met het nieuwe veld `stap_minuten`. De
  grafiek toont die kwartieren. De lopende teller loopt door, dus dagen van vóór
  en na deze versie staan in hetzelfde totaal.

## v0.10.5-beta.11 — 2026-11-08

Betaversie met een eerlijkere conclusie op de rendementskaart.

- **De conclusie bij het rendementsverschil klopt nu.** De kaart zei dat een
  verschil "buiten de dagruis" lag en "een echt verschil en geen toeval" was.
  Die zin vergeleek met de spreiding van één losse dag, terwijl de toets naar het
  gemiddelde over alle dagen kijkt. De kaart toont nu de echte grens van de toets
  en zegt erbij dat het getal niet vertelt waardoor het verschil komt. De sensor
  heeft daarvoor het nieuwe attribuut `verschil_grens_pct`.
- **"Heeft je aanpassing geholpen?" alleen bij een ingestelde wijzigingsdatum.**
  Zonder datum is de grens gewoon het begin van de laatste 30 stookdagen en heet
  de kaart "Vergelijking met dezelfde periode eerder".
- **Te weinig dagen.** Bij minder dan 7 vergelijkbare stookdagen zegt de kaart nu
  dat er te weinig dagen zijn voor een conclusie.

## v0.10.5-beta.10 — 2026-11-08

Betaversie met één bugfix, een nieuwe dashboardtab en een bijgewerkte README.

- **Knikpunt op precies 0 °C werd als "onbekend" getoond.** De sensor behandelde
  0,0 als ontbrekende waarde. Nu is 0 °C gewoon een geldig knikpunt. Is er echt
  nog geen knikpunt, dan zegt de kaart dat een koude periode nodig is.
- **Nieuwe tab Rendement & besparing.** Het rendement ten opzichte van de eigen
  norm en de prijsverschuiving staan niet meer op de MPC-tab, die nu alleen nog
  over het model en het advies gaat.
- **Uitleg op de MPC-tab.** Een korte kaart legt uit wat advies en fout betekenen
  en waarom een tegel soms geen waarde toont.
- **Thermisch model op het dashboard.** De kaart toont nu ook de constante
  warmtewinst. Wachten op stookuren heet niet meer ten onrechte "buiten fysisch
  bereik"; daarvoor is het attribuut `model_n_updates_min` toegevoegd.
- **Kleine tekstcorrecties op het dashboard.** De koppelstatus van de warmtevraag
  noemt elke stap nog maar één keer, de grafiek heet "Optimale stooklijn", de
  modelvergelijking zegt "elke 24 uur" en de geluidskaart volgt de echte regeling.
- **README herschreven voor nieuwe gebruikers.** Vooraan staat nu wat je ermee
  kunt, en wat er per regelaar kan. Beschrijvingen die niet meer klopten zijn
  gecorrigeerd: het MPC-advies, de geluidsregeling, de prijsverschuiving en de
  vervallen PV-optie. De modellensectie is in het Engels en beschrijft nu ook
  het 2R2C-model en de aanvoertemperatuurregeling.

## v0.10.5-beta.9 — 2026-11-01

Betaversie met één verbetering aan de modelvergelijking op beta.8.

- **De kaart Modelvergelijking zegt nu wanneer de trainingsdata compleet is.**
  Bij bijna genoeg trainingsdata ("99%") leek het alsof een paar stookuren
  zouden volstaan. Maar alleen tijd in een trainingsweek telt mee, en een week
  pas zodra er drie dagen aaneengesloten in zitten. In een testweek groeit de
  trainingsdata helemaal niet, hoe lang de warmtepomp ook draait. De kaart
  meldt nu of de lopende week een test- of trainingsweek is en wanneer de
  trainingsdata naar verwachting compleet is. De sensor heeft daarvoor twee
  nieuwe attributen: `train_compleet_verwacht` en `huidige_week`.

## v0.10.5-beta.8 — 2026-10-30

Betaversie met twee verbeteringen aan de modelvergelijking op beta.7.

- **De modelvergelijking krijgt genoeg ruimte om tot een uitkomst te komen.**
  Het tweetoestandsmodel mocht 60 rekenstappen doen om zich aan de data aan te
  passen. Een proeffit op echte oktoberdata had er 133 nodig. Zodra er genoeg
  trainingsdata is, zou de vergelijking daardoor elke nacht "fit convergeerde
  niet" melden in plaats van een oordeel te geven. Het plafond is nu 200. Dat
  kost op een vol logboek hooguit een paar minuten rekentijd per nacht, buiten
  de rest van Home Assistant om.
- **De kaart Modelvergelijking laat tijdens het wachten al zien hoe het huidige
  model het doet.** Zolang er te weinig trainingsdata is, staan de fout van het
  huidige model (1R1C) en die van "niets doen" er nu al naast elkaar, gemeten
  op dezelfde testweken. Voorheen werd "niets doen" pas na de fit berekend en
  bleef dat veld leeg.

## v0.10.5-beta.7 — 2026-10-28

Betaversie met drie verbeteringen op beta.6.

- **De COP-bron springt niet meer heen en weer als de warmtepomp stilstaat.**
  Een COP bestaat niet zonder draaiende warmtepomp, en OpenQuatt meldt dan
  terecht "onbekend". De integratie zag dat als een kapotte bron en schakelde
  bij elke stop over naar de Quatt-cloud, en bij elke start terug: op de
  ontwikkelinstallatie zo'n 17 keer per dag, met evenveel waarschuwingen in
  het log. De COP blijft nu bij zijn bron en toont in stilstand "onbekend".
  Overstappen gebeurt nog wel als de bron echt wegvalt, of als hij langer dan
  12 uur onbekend blijft. Voor de andere metingen verandert er niets.
- **Geen "onbekende entiteit" meer in de instellingen.** Vond de integratie
  voor een meting geen sensor, dan stond er een voorbeeldnaam die bij jou niet
  bestaat. Dat veld blijft nu leeg. Een eerder opgeslagen naam die niet meer
  bestaat, wordt vervangen door wat de integratie zelf vindt.
- **De constante warmtewinst krijgt zijn startwaarde meteen na een herstart.**
  In beta.6 gebeurde dat pas bij het eerste uurlijkse leermoment, omdat het
  model vaak geladen werd voordat de warmteverliesanalyse klaar was.

## v0.10.5-beta.6 — 2026-10-26

Betaversie met één reparatie aan het online warmtemodel.

- **De warmtecapaciteit van het huis zakt niet meer weg in het stookseizoen.**
  Het online model kende geen constante warmtewinst: bewoners, apparaten en
  wat er verder binnenkomt zonder dat de warmtepomp het levert. Het balanspunt
  ligt doorgaans 3–4 °C onder de kamertemperatuur, dus dat is al gauw een
  kilowatt. Zonder die term moest het model de fout ergens anders kwijt, en
  dat werd de warmtecapaciteit. Op de ontwikkelinstallatie zakte die in tien
  stookdagen van 10.700 naar 7.400 Wh/K. Opgeslagen warmte, veilige
  uitlooptijd en het MPC-advies rekenden daardoor met een huis dat veel
  sneller afkoelt dan het echte. Het model heeft nu een vierde parameter, de
  constante warmtewinst (attribuut `model_constant_gain_w`). Die krijgt één
  keer een startwaarde uit de warmteverliesanalyse (U × (kamerdoel −
  balanspunt)) en leert daarna zelf bij. Een bestaand model wordt
  automatisch uitgebreid en houdt wat het al geleerd had. Een capaciteit die
  al is weggezakt, herstelt wel langzaam: op de ontwikkelinstallatie zo'n
  15% in tien dagen.
- Let op voor het voorjaar: de constante warmtewinst leert ook in uren zonder
  warmtevraag. Wat hij in de zomer leert, moet hij in het najaar weer
  afleren. Bevriezen, zoals bij de capaciteit, maakte het model bij een koude
  start instabiel.

## v0.10.5-beta.5 — 2026-10-18

Betaversie met één aanpassing aan het dashboard.

- **Een verwijderd dashboard blijft weg.** Sinds beta.4 maakt de integratie
  het dashboard weer zelf aan. Zonder deze aanpassing zou een dashboard dat je
  bewust verwijderde bij elke herstart terugkomen. Nu onthoudt de integratie
  dat het dashboard er al eens was. Een leeg dashboard op
  `quatt-warmteanalyse` wordt nog wel gevuld. Verwijder je de hele integratie,
  dan vergeet ze dat weer, zodat een nieuwe installatie het dashboard opnieuw
  aanmaakt. Terughalen zonder herinstallatie kan met de service
  `quatt_stooklijn.update_dashboard`.

## v0.10.5-beta.4 — 2026-10-17

Betaversie met één reparatie.

- **Het dashboard wordt weer vanzelf aangemaakt.** Sinds Home Assistant 2025.2
  kon de integratie het Quatt Warmteanalyse-dashboard niet meer zelf
  aanmaken, en dat ging stil mis: geen dashboard en geen melding in het log.
  Wie toch een dashboard had, had het zelf aangemaakt (of een leeg dashboard
  op het juiste pad gezet); vullen en bijwerken werkte wel. Het aanmaken werkt
  nu weer. Lukt het toch niet, dan verschijnt er een melding onder Reparaties
  met de handmatige weg: een leeg dashboard met URL `quatt-warmteanalyse`,
  dat de integratie daarna zelf vult.

## v0.10.5-beta.3 — 2026-10-15

Betaversie met één reparatie.

- **Het meetlogboek verliest geen metingen meer bij een herstart.** Het werd
  alleen elk uur weggeschreven, niet bij het afsluiten van Home Assistant.
  Elke herstart kostte zo tot een uur aan metingen. Bij een herstart per dag
  lag het logboek in stukken van een dag, en geen stuk haalde de drie dagen
  die de modelvergelijking nodig heeft: op de ontwikkelinstallatie bleef van
  858 uur logboek 166 uur bruikbare trainingsdata over. Het logboek wordt nu
  ook bij afsluiten en bij herladen van de integratie weggeschreven. Wat al
  verloren is, komt niet terug.

## v0.10.5-beta.2 — 2026-10-15

Betaversie. De modelvergelijking (2R2C tegen het huidige model) leert nu op
de vijfminutenmetingen in plaats van op uurgemiddelden.

- **Het tweetoestandsmodel leert op vijf minuten, getoetst wordt nog per uur.**
  Een uurgemiddelde van het vermogen bewaart de energie maar niet wanneer die
  binnenkwam: dertig minuten op 5 kW en een uur op 2,5 kW geven hetzelfde
  getal. Voor de trage bouwmassa maakt dat niets uit, voor de snelle reactie
  van de binnenlucht wel, en die moet dit model juist leren. Dit was al
  vastgesteld voor de knikdetectie; v0.10.3 rekende hier ten onrechte op
  uurgemiddelden. De toetsing blijft per uur, omdat de MPC per uur plant.
- **De fit kijkt zes uur vooruit in plaats van één stap.** De kamersensor
  flakkert ongeveer evenveel als de kamer per vijf minuten opwarmt. Een
  eenstapsfit leest die ruis als snelle dynamiek: op een testhuis kwam de
  snelle tijdconstante op 1,1 uur uit in plaats van 3,6. Over zes uur
  vooruit: 3,5 uur.
- **Train- en testweken liggen vast op de kalender.** Leren en toetsen krijgen
  zo gegarandeerd dezelfde weken, en een week verschuift niet meer naar de
  andere helft als het logboek groeit.
- **Korte gaten in het logboek (tot een half uur) worden overbrugd.** Op vijf
  minuten breekt anders elke herstart van Home Assistant de reeks, en dan
  haalt geen enkel stuk de minimumlengte van drie dagen.
- **De sensor toont de echte trainingsuren** (`train_uren`, `test_uren`,
  `leerstap_minuten`). `benodigde_train_uren` is nu de eis aan die
  trainingsuren (336), niet meer twee keer dat aan logboekuren: gaten en te
  korte stukken tellen niet mee, dus het logboektotaal zei weinig.
- **Dashboard:** de kaart Modelvergelijking zet de trainingsuren tegen de eis,
  en zegt niet langer dat het logboek alleen bij warmtevraag vult.

## v0.10.5-beta.1 — 2026-10-14

- **Meerdere Quatt-installaties in één HA:** elke entry blijft bij haar eigen
  CiC. Detectie, gatenvullers en terugvalnamen lenen geen metingen meer van de
  andere installatie. Een Home Battery- of Quatt Energy-hub telt niet als CiC.
  Bij één CiC verandert er niets (PR #2, met dank aan marnixt).
- **Quatt-advies verwijst niet meer naar de Quatt-app voor stookgrens en
  vermogen.** Die staan daar niet in; het advies noemt nu de installateur of
  Quatt-support. Het stooklijnadvies verschijnt alleen nog bij OpenQuatt
  (Heating Curve-modus), op het raster van zijn `Curve Tsupply`-knoppen: een
  CiC regelt niet op een stooklijn.
- **Nieuw advies voor de maximale watertemperatuur,** de instelling die wél in
  de Quatt-app staat: wat het huis bij -10 °C aan aanvoer nodig heeft. Staat
  hij lager, dan telt dat als aanpassing. Omlaag adviseren doet het niet.
- **Compressorstarts per unit:** naast de starts van het laatste etmaal nu
  ook starts en draaiuren over 7 dagen per unit. Een duo wisselt niet per
  start maar in blokken af, dus een etmaal met alles op één unit is normaal;
  pas de draaiuren over een week zeggen iets over de verdeling.

## v0.10.4 — 2026-10-11

Stabiele afsluiting van v0.10.4-beta.1 t/m beta.8, zonder codewijzigingen
ten opzichte van beta.8. Voor wie geen beta's volgt, de kern:

- **Prijsverschuiving rekent met het huismodel** in plaats van met de Power
  House-formule, buigt af van de reeks zonder verschuiven, draait aan/uit-
  blokken op het minimumvermogen en kiest ook de COP-vergelijking op euro's
  inclusief het warmteverlies van voorverwarmen. Geen uitkomst zonder
  bruikbare weersverwachting of gekalibreerd huismodel.
- **Temperatuur, zon en prijs per uur lopen weer in de pas**: alle reeksen
  beginnen bij het lopende hele uur.
- **Quatt-advies noemt geen geschatte "huidige" instelling meer** voor CiC;
  met OpenQuatt wordt de echte stookgrens uitgelezen.
- **Dashboard:** kaart Prijsverschuiving op het MPC-tabblad, en de
  adviskaarten tonen "Ingesteld" alleen als die waarde echt bekend is.

## v0.10.4-beta.8 — 2026-10-10

- **Temperatuur, zon en prijs per uur weer in de pas.** De weersverwachting
  werd geïndexeerd vanaf het exacte tijdstip in plaats van vanaf het lopende
  hele uur. Na :30 viel het volgende uur daardoor op plek 0, terwijl zon,
  prijs en tijdlabel op het lopende uur bleven. Dan stond "Komend etmaal" een
  uur te vroeg ten opzichte van de vooruitblik, en rekende de simulatie met de
  temperatuur van 18:00 tegen de zon en prijs van 17:00. Nu begint elke reeks
  bij het lopende hele uur, voor de MPC-vooruitblik, de uitlooptijd en de
  prijsverschuiving.

## v0.10.4-beta.7 — 2026-10-09

- **"Alleen naar de uren met de beste COP" kon negatief uitkomen.** Die
  vergelijking koos γ op bespaarde kWh, zonder het extra warmteverlies van
  voorverwarmen. Pas daarna werd hij in euro's geprijsd, mét dat verlies, en
  op 09-10-2026 stond er toen € −0,01. Nu kiest de scan ook voor deze regel
  op euro's, inclusief het verlies. Levert geen enkele γ winst op, dan is de
  uitkomst € 0.

## v0.10.4-beta.6 — 2026-10-09

- **Aan/uit-blokken draaien op het minimum, niet op het dubbele.** Een
  draaiend uur in een reeks onder het minimum leverde alles wat er
  opgespaard was. Bij een vraag van ~2 kW tegen een minimum van 2,3 kW werd
  dat elk tweede uur ~4,5 kW, met een uur uit ertussen. Zo draait de
  warmtepomp niet. Nu draait zo'n uur op precies het minimum en schuift de
  rest door: vaak aan op de laagste stand, af en toe een uur uit.

## v0.10.4-beta.5 — 2026-10-09

- **De prijsverschuiving buigt nu af van de reeks zonder verschuiven, in
  plaats van hem te vervangen.** De verschoven reeks was `∝ (COP/prijs)^γ` en
  keek alleen naar het totaal, niet naar de vorm. Bij een kleine γ werd de
  warmte daardoor vrijwel gelijk over het etmaal uitgesmeerd. Op het dashboard
  stond "Verschoven" als een vlakke lijn naast een golvende "Zonder
  verschuiven", alsof de twee omgedraaid waren. Alleen γ = 0 gaf als
  uitzondering de vlakke reeks terug, dus tussen "uit" en "een beetje aan" zat
  een sprong, en een groot deel van de getoonde winst kwam van dat afvlakken.
  Nu is het `P + γ · P̄ · (1 − r)`, met `r` de kostprijs van een kWh warmte per
  uur ten opzichte van het gemiddelde. γ = 0 is exact de reeks zonder
  verschuiven, en de afwijking groeit lineair met γ. Een uur dat onder nul zou
  komen, wordt op nul geklemd terwijl het totaal gelijk blijft.
- De scan loopt nu tot γ 20 (was 3). Op een zachte dag met weinig
  COP-verschil grijpt een comfortgrens pas bij een hoge γ in. Met de oude rand
  vond de scan daar geen knik.
- **Het totaal begint opnieuw te tellen.** Opgeslagen dagen krijgen een veld
  `methode`. Dagen van de oude rekenwijze vallen bij het laden weg, want ze
  zijn niet opnieuw te berekenen (de weersverwachting van die nacht is niet
  bewaard) en een totaal over twee formules zegt niets.
- **Minimumvermogen van de warmtepomp.** Een warmtepomp moduleert niet tot
  nul. Onder zijn laagste stand levert hij in blokken: op 09-10-2026 draaide
  HP2 35–43 minuten op ~2,2 kW en stond hij daarna ~30 minuten uit. Het
  minimum wordt per buitentemperatuur geleerd uit het eigen meetlogboek. Alleen
  monsters midden in een run tellen, en per bin van 2 K telt het 10e
  percentiel. Naar de kou toe mag het minimum niet stijgen, zodat een koude
  week op vollast het niet opblaast. Zolang er te weinig runs zijn, gebruikt
  niets het. Het minimum telt op drie plekken:
  - **Prijsverschuiving:** elk uur van het plan is uit of draait op minstens
    het minimum. Binnen een reeks uren eronder draait pas het uur waarin de
    opgespaarde vraag het minimum haalt. Zo schuift warmte hooguit één blok op.
    Een eerdere opzet met één blok op de goedkoopste plek liet het huis op een
    testdag van 03:00 tot 10:00 zonder warmte. Nieuwe attributen:
    `minimumvermogen`, `uren_onder_minimum`, en `min_w` per uur. De grafiek
    toont het minimum als lijn.
  - **Vooruitblik:** een kolom "Aan" met het deel van het uur dat de
    warmtepomp draait (vraag ÷ minimum), plus het attribuut `aan_pct` per uur.
    De MPC-sensor toont de geleerde curve als `minimumvermogen`.
  - **Uitlooptijd:** het attribuut `recovery_on_min_minutes` geeft hoe lang
    het duurt om van de comfortvloer terug te komen op het setpoint met de
    warmtepomp op zijn minimum. Ligt het minimum nauwelijks boven het
    warmteverlies, dan lukt dat niet binnen 12 uur, en dat zegt het dashboard
    dan ook.
- Dashboard: "Alleen naar de warme middag (COP)" heet nu "Alleen naar de uren
  met de beste COP". Afhankelijk van de COP-curve kan dat ook de avond vóór de
  koude piek zijn. Onder de tabel staat nu wat γ betekent.

## v0.10.4-beta.4 — 2026-09-27

- **De prijsverschuiving telde warmte die nooit geleverd wordt.** De reeks
  "zonder verschuiven" was de Power House-formule `UA × (T0 − T_buiten)` per
  uur. Die is bedoeld voor de firmware, die er zelf de kamerfout en de
  zonnewinst vanaf haalt. Als bedrag klopte hij niet: op de
  ontwikkelinstallatie rekende hij 9 kWh warmte voor een septemberetmaal
  waarin het huismodel 0 W nodig had. De warmtepomp had die hele maand ook
  niets geleverd, want de kamer stond boven het setpoint en de zon maakte de
  koude nachten goed. Zo'n dag telde als stookdag mee in het totaal. De reeks
  komt nu uit het RC-huismodel, met zon, kamertemperatuur, setpoint en
  thermische massa. Is dat model nog niet gekalibreerd, dan is er geen uitkomst
  (reden "huismodel nog niet gekalibreerd"). De sensor valt dan niet terug op
  de formule. `sensor.…_warmtevraag` zelf is niet veranderd.
- **Dashboard, grafiek Komend etmaal:** de reeksen in watt stonden in de
  tooltip en de legenda als "EUR", omdat de kaart de eenheid van de sensor
  overnam. De prijsas begint nu bij nul met drie decimalen. Een verschil van
  0,2 ct tussen normaal en dal zag er eerst uit als een sprong over de hele
  hoogte. De regel "Komend etmaal" noemt nu ook de stroomkosten zonder
  verschuiven en het prijsverschil in het venster.

## v0.10.4-beta.3 — 2026-09-27

- **Het Quatt-advies noemt geen verzonnen "huidige" instelling meer.** De
  huidige stookgrens en het huidige nominaal vermogen werden geschat met een
  rechte lijn door de daggemiddelden van een smalle band koude dagen, die ver
  doorgetrokken werd. Dat is geen uitgelezen instelling. Een gebruiker kreeg
  "verhoog stookgrens van 13 naar 16" terwijl Quatt bevestigde dat hij al op
  16 stond. Voor Quatt CiC toont het advies nu alleen de aanbevolen waarden
  (stookgrens = gemeten balanspunt, vermogen bij -10°C uit het warmteverlies),
  om te vergelijken in de Quatt-app.
- Met OpenQuatt wordt de echte stookgrens (`Maximum heating outdoor
  temperature`) uitgelezen en alleen een verschil daarmee telt als
  aanpassing. Dezelfde regel als de Power House-kalibratie, afgerond op 0,5 °C,
  zodat de twee kaarten het niet oneens kunnen zijn.
- State van `quatt_advies_parameters`: nieuw zijn "Geen afwijking gevonden"
  (OpenQuatt, stookgrens goed) en "Aanbevolen instellingen beschikbaar" (niets
  uit te lezen). Nieuwe attributen `stookgrens_bron` en
  `nominaal_vermogen_bron`; `nominaal_vermogen_huidig_w` blijft maar is altijd
  leeg; `nominaal_vermogen_betrouwbaar` is vervallen.
- **Dashboard:** de kaarten Quatt advies, Advies samenvatting, Stookgrens en
  Nominaal vermogen tonen "Ingesteld" alleen als die waarde echt bekend is, en
  anders "niet uit te lezen" naast de aanbevolen waarde.

## v0.10.4-beta.2 — 2026-09-27

- **De prijsverschuiving rekent niet meer op een verzonnen dag.** Voor uren
  zonder weersverwachting valt de vooruitblik terug op de huidige
  buitentemperatuur. Direct na een herlaad gold dat voor alle 24 uur, en
  rekende de sensor met een vlakke 359 W. Een herstart vlak voor de
  nachtmeting had zo'n dag ook in het totaal laten tellen. Nu geldt: minder dan
  driekwart van het venster met echte verwachting, dan geen uitkomst, met als
  reden "weersverwachting nog niet geladen".
- Mislukt de nachtmeting, bijvoorbeeld omdat analyse of verwachting na een
  herstart nog ontbreken, dan probeert de sensor het tot vier keer opnieuw,
  met een kwartier ertussen. Lukt het dan nog niet, dan valt de dag weg in
  plaats van op verzonnen invoer te tellen.
- De voorvertoning rekent opnieuw zodra de weersverwachting binnenkomt, in
  plaats van tot het volgende uur te wachten.

## v0.10.4-beta.1 — 2026-09-27

- De voorvertoning van `prijsverschuiving` ververst nu ook zodra er nieuwe
  analysedata binnenkomt. Na een herstart of herlaad rekende hij vóór de
  analyse klaar was, en bleef hij een uur "geen warmteverliescoëfficiënt"
  melden. De nachtelijke telling had er geen last van.
- **Dashboard: kaart Prijsverschuiving op het MPC-tabblad**, onder de
  Vooruitblik. Hij toont het totaal, de vergelijking met alleen
  COP-verschuiving, de laatste stookdag, en een grafiek van het komende etmaal
  met de warmtevraag zonder en met verschuiven naast de stroomprijs. Alleen
  zichtbaar als er een tarief is ingesteld.
- `komend_etmaal.uren` heeft per uur een tijdstempel, zodat het dashboard er
  een tijdas van kan maken.

## v0.10.3 — 2026-09-27

- **Nieuwe schaduwmeting: wat had verschuiven naar goedkope uren opgeleverd?**
  Stel in de opties een tarief in, vast normaal/dal of dynamisch via een
  prijssensor, en de sensor `prijsverschuiving` verschijnt. Elke nacht rekent
  hij het komende etmaal door: dezelfde warmte, verdeeld naar de uren met de
  meeste warmte per euro, en telt de voorspelde besparing op. Ter vergelijking
  loopt een pure COP-verschuiving mee, tegen dezelfde tarieven. Er wordt niets
  aangestuurd.
- De herverdeling rekent daarvoor nu optioneel met een prijs per uur: het
  gewicht wordt `(COP / prijs)^γ`. Zonder prijs of met een vlakke prijs is de
  uitkomst exact als voorheen. Voorverwarmen kost warmte, en dat extra verlies
  gaat van de besparing af. Een kouder huis telt niet als winst. De
  driftbegrenzing kent nu ook een grens naar boven.
- `scan_gamma` kan begrensde punten laten meetellen. Voor de dagmeting is dat
  nodig: op een dag met een scherpe temperatuursprong grijpt de begrenzing al
  bij de kleinste γ in, en zonder deze optie noteerde de meting nul, terwijl
  een begrensde verschuiving wel iets had opgeleverd.

## v0.10.2-beta.2 — 2026-09-11

Betaversie, bovenop beta.1. Die voegde een tweetoestandsmodel toe dat uit staat
tot het zich bewijst. Deze maakt zichtbaar hóé het zich houdt.

- **Het dashboard laat nu zien of het nieuwe huismodel al beter voorspelt.**
  Elke nacht worden drie modellen op dezelfde weggehouden meetweken gescoord:
  het tweetoestandsmodel, het model dat nu draait, en de kale aanname dat de
  binnentemperatuur niet verandert. Die laatste hoort erbij — op korte termijn
  is hij verrassend sterk, en een model dat er niet overheen komt voegt niets
  toe. Op het MPC-tabblad staat de uitkomst als tabel, met het oordeel erbij.
  Tot die tijd zegt de kaart hoeveel meetdata er is en hoeveel er nodig is.
  Er verandert niets aan de regeling: het tweetoestandsmodel blijft uit en het
  draaiende model wordt alleen uitgelezen.
- **De drempels die dat oordeel bewaken stonden in metingen, niet in tijd.**
  Ze heetten wel uren, maar telden monsters. Zolang alles op uurdata draaide
  kwam dat op hetzelfde neer; op de vijfminutenmetingen die sinds beta.1
  vastgelegd worden betekende dezelfde drempel ineens twaalf keer minder.
  De eis van twee weken trainingsdata was daar 28 uur geworden, en de
  splitsing die koude en zachte weken over beide helften moet verdelen viel
  terug op een halve dag — waarmee het model beoordeeld zou worden op weer dat
  te veel lijkt op dat waarop het geleerd heeft. De drempels staan nu in uren
  en worden omgerekend.
- Het meegeleverde dashboard staat twee keer in de repo: één kopie die de
  integratie uitlevert en één voor wie hem met de hand installeert. Ze waren
  gelijk, maar niets hield dat zo — één ervan aanpassen ziet er van beide
  kanten compleet uit. Nu bewaakt.

De vergelijking rekent bewust op uurgemiddelden en niet op de
vijfminutenmetingen: het huidige model leert op uurbasis, en het op een
fijnere stap beoordelen zou het afrekenen op iets wat het in bedrijf nooit
doet. Voor de vijfminutendata is een volgende modelstap het doel.

## v0.10.2-beta.1 — 2026-09-08

Betaversie. Draait om één meetfout in het lerende huismodel, plus voorbereiding
op een nauwkeuriger model.

- **De warmtebuffer en de veilige uitlooptijd stonden bijna een factor twee te
  optimistisch.** Het model leert de warmtecapaciteit van je huis, maar dat kan
  alleen als er warmte in gaat. In de zomer is dat niet zo, en dan liep die
  waarde weg zonder dat iets het tegenhield. Gemeten op de ontwikkelinstallatie:
  27.933 Wh/K terwijl een fit op winterdata 15.900 geeft. Gevolg: het model
  dacht 31 uur te kunnen teren bij 5 °C buiten waar het er 18 zijn, en meldde
  118 kWh buffer in plaats van 67. De capaciteit wordt nu bevroren zolang er
  geen warmtevraag is — waarde én onzekerheid, want anders zet die opgeblazen
  onzekerheid hem bij de eerste stookdag alsnog ergens anders neer. De
  zonnewinst blijft wél doorleren; de zomer is daar juist de beste periode voor.
- **Een nieuwe installatie meldde "model gekalibreerd" terwijl dat niet zo was.**
  Werd de integratie in de zomer in gebruik genomen, dan haalde hij na twee
  dagen de drempel voor "geconvergeerd" terwijl de warmtecapaciteit nog op de
  fabriekswaarde stond. De buffer- en uitlooptijdsensoren draaiden dan op een
  verzonnen getal alsof het gemeten was. Er wordt nu per modelparameter
  bijgehouden of die werkelijk iets geleerd heeft. Bestaande installaties merken
  hier niets van en blijven gewoon gekalibreerd.
- **De integratie legt vanaf nu elke vijf minuten een meting vast**, negentig
  dagen in een ringbuffer van ongeveer een megabyte. Je ziet er niets van; het
  is grondstof. Home Assistant gooit zijn eigen vijfminutenstatistieken na tien
  dagen weg, en op uurgemiddelden is de snelle reactietijd van een huis — de
  paar uur waarin de binnenlucht op verwarming reageert — niet te bepalen.
  Zonder dit logboek is een winter aan meetgegevens elk voorjaar weer weg.
- **Een tweetoestandsmodel van het huis is toegevoegd, maar staat nog uit.** Het
  huidige model heeft één warmtecapaciteit en dus één reactietijd; een huis
  heeft er minstens twee die ver uit elkaar liggen. Op winterdata voorspelt het
  nieuwe model de binnentemperatuur twaalf uur vooruit met 0,32 °C afwijking
  tegen 0,50 °C voor het huidige. Het kan pas aan zodra het meetlogboek een
  stookseizoen bevat, en het neemt alleen over als het op weggehouden data
  aantoonbaar beter blijkt.

Verder: het meetlogboek liep vast na een klokcorrectie, en overschreef zichzelf
na een leesfout. Allebei verholpen voordat er data in zat.

## v0.10.1 — 2026-09-08

Stabiele release die de beta-serie van 0.10.1 afsluit. Bevat alles uit
v0.10.1-beta.1 t/m beta.3, plus twee dashboardfixes.

- **De drie analysegrafieken ververste 33 keer per seconde.** Het thermisch
  profiel, COP vs buitentemperatuur en de stooklijnvergelijking hadden hun
  verversinterval als `00:30:00` staan. Die notatie kent apexcharts-card niet:
  zonder eenheidletters leest hij de getallen als milliseconden en komt uit op
  30 ms in plaats van een half uur. Gevolg: de grafiek tekende zichzelf continu
  opnieuw, een tooltip verdween binnen een oogwenk en bij het laden bleef er
  "Loading..." staan. Nu `30min`.
- **De gasdatapunten in het thermisch profiel waren onzichtbaar.** De lijst met
  markergroottes had één waarde te veel, waardoor alles een plek opschoof: de
  gasmetingen kregen grootte 0 (en hebben geen lijn, dus je zag niets) en de
  gastrendlijn kreeg juist stippen.

## v0.10.1-beta.3 — 2026-09-06

Pre-release. Deze ronde gaat niet over nieuwe functies maar over aannames: de
MPC-laag en de geluidsfunctie waren op één installatie geschreven en pas later
uitgeleverd. Vijf daarvan zijn losgemaakt.

- **Het kamerdoel komt nu van de thermostaat.** Het advies rekende op een vaste
  20 °C. Het is lineair in het verschil met de binnentemperatuur, dus wie op
  21,5 °C stookt kreeg elk uur van de dag een advies dat er 1,5 K naast zat.
  De setpoint-sensor werd al gedetecteerd, alleen nooit gebruikt. Levert je
  thermostaat er geen, dan is de terugval nu instelbaar in plaats van vast.
- **Geen zon bekend is niet hetzelfde als geen zon.** Was Open-Meteo
  onbereikbaar, dan ging er een nul het huismodel in alsof het donker was. De
  zonnewinst belandt dan in de restfout en het geleerde warmteverlies zakt weg,
  terwijl het model zich gewoon "geconvergeerd" blijft noemen. Zo'n uur wordt nu
  overgeslagen — het leervenster is ruim 500 uur, dus dat kost vrijwel niets.
  De opgehaalde reeks krijgt bovendien een houdbaarheidsdatum, zodat die van
  gisteren niet met de klok van vandaag gelezen wordt.
- **De weersverwachting hield vast aan de Nederlandse tijdzone.** Buiten die
  zone schoof de hele zonnereeks een tot twee uur op. De tijdzone komt nu uit je
  Home Assistant-instellingen, en de reeks wordt op tijdstempel gelezen in plaats
  van op uurnummer — dat laatste brak sowieso op de twee dagen per jaar dat een
  dag 23 of 25 uur telt.
- **De geluidsniveau-compensatie werkte niet op oudere installaties.** Ze schreef
  naar twee vaste entiteitsnamen die alleen ná de Quatt-devicemigratie bestaan.
  Op alles daarvóór deed de functie stilzwijgend niets. Nu worden ze opgezocht,
  in beide naamgevingen.
- **De aanvoertemperatuur-begrenzing las de CiC-knop onder een vaste naam.**
  Zelfde probleem: op oudere installaties bleven die rij en die grafieklijn leeg.
  De integratie zoekt de knop nu zelf op.

Verder:

- Entiteitsnamen zijn vertaalbaar geworden: 43 namen in Nederlands, Engels, Duits
  en Frans, waar eerder een mengeling van hardgecodeerd Nederlands en Engels
  stond. Bestaande entity-ID's veranderen niet.
- Het meegeleverde dashboard verwees naar een helper uit een privé-opstelling.
  Die tekst is algemeen gemaakt.
- De PV-sensor is uit de configuratie verdwenen. Het huismodel rekent met
  zoninstraling in W/m² van Open-Meteo, niet met paneelopbrengst; wat er nog aan
  hing was een ongelezen attribuut en een listener die de vooruitblik bij elke
  tik van je omvormer opnieuw liet berekenen.
- Drie configuratievelden toonden hun interne sleutelnaam in plaats van een
  omschrijving. Alle velden hebben nu een label.

## v0.10.1-beta.2 — 2026-09-05

Pre-release, bovenop beta.1. Nieuw: hoeveel warmte er op dit moment in het huis
zit, en hoe die zich over de vooruitblik ontwikkelt.

- Sensor "Opgeslagen Warmte" (kWh): E = C × (T_binnen − comfortgrens), met de
  geleerde warmtecapaciteit van het huis. Dezelfde comfortgrens als de
  uitlooptijd-sensor, want het is dezelfde vraag in een andere eenheid — die
  zegt hoe lang je kunt teren, deze hoeveel er te teren valt. Nadrukkelijk geen
  warmte die je eruit kunt halen en elders in kunt stoppen: het is wat het huis
  moet verliezen voordat het naar de comfortgrens zakt. Onder die grens wordt
  het getal negatief; dat blijft staan, want een tekort is informatie.
- De vooruitblik draagt de buffer nu per uur, gerekend op de vóórspelde
  binnentemperatuur van dát uur. Het dashboard heeft er een kolom Buffer bij en
  een tegel naast Veilige uitlooptijd.
- Bewust geen device_class energy op de nieuwe sensor: dat hoort bij een
  meterstand die oploopt en zou hem het energiedashboard in trekken. Dit is een
  voorraad op dit moment, geen verbruik.

Beperking: draait het RC-model nog in de terugvalmodus (batch-stooklijn, vóór
convergentie), dan heeft de vooruitblik geen binnentemperatuurvoorspelling en
blijft de Buffer-kolom leeg.

## v0.10.1-beta.1 — 2026-09-05

Pre-release. Twee poorten rond het aanvoeradvies, gevonden bij het nalopen van
de voorspelkwaliteit over het afgelopen seizoen. Beide fouten zijn onzichtbaar
zolang de installatie stookt, en beide vervuilen de langetermijnstatistiek —
waar ze niet meer uit te halen zijn.

- De foutsensoren poortten alleen op debiet. Buiten het stookseizoen circuleert
  de pomp met 0 W productie, terwijl de adviessensor op een nacht onder het
  balanspunt wél een getal geeft; het verschil daartussen werd als voorspelfout
  weggeschreven. Op deze installatie trok dat de maandgemiddelden van juni t/m
  september naar −4 tot −14 °C, terwijl er sinds half mei geen stookdag meer
  was geweest. Er is nu een tweede voorwaarde: er moet ook warmte het huis in
  gaan (≥ 200 W, dezelfde grens die de gasketel-sensor en de stookdag-telling
  al hanteren).
- De live adviessensor had als enige geen boven- en ondergrens; de MPC-tak en
  de stooklijn-breekpunten clampen allang op 20–55 °C. Eén onzinnige
  retourtemperatuur — zoals tijdens het bronwissel-venster bij een herstart —
  schreef daardoor een advies van tientallen graden onder nul weg, met een
  "fout" van −69,8 °C als gevolg. Dezelfde clamp staat er nu ook.

Wat dit niet doet: de al vervuilde statistiek opschonen. Die buckets blijven
staan tot ze handmatig uit de recorder worden gehaald.

## v0.10.0 — 2026-09-03

Functioneel gelijk aan v0.9.15; wat hier bij komt is opruimwerk. Bewust geen
1.0: v0.9.0 legde vast dat dat nummer gereserveerd blijft voor het
daadwerkelijk aansturen van OpenQuatt met de MPC-regelaar, en daar voldoet
deze release niet aan. De integratie adviseert; beide schrijfpaden
(ch_max_water, geluidsniveau) staan nog standaard uit.

- De geluidsniveau-sensor hing aan een vaste entity-ID van de
  compensatie-switch. Hernoemde je die switch, of draaide je een tweede
  config-entry, dan bleef de sensor stilzwijgend leeg. Switch en sensor
  praten nu via een dispatcher-signaal per config-entry, met de laatste
  waarde in hass.data zodat de opzetvolgorde van de platforms niet uitmaakt.
- Het MPC-advies werd in de compensatielogica op dezelfde manier via een
  vaste entity-ID gelezen; dat loopt nu via de entity registry op unique_id.
- Deze CHANGELOG toegevoegd.

## v0.9.15 — 2026-08-31

Dashboard: twee kaarten die niets konden zeggen

- Grafiek "Rendement per stookdag" verwijderd. De reeks als plaatje voegde
  niets toe aan het getal erboven. De volledige dagreeks blijft als
  stookdagen-attribuut gepubliceerd — hij kost de recorder niets — voor wie
  er zelf een grafiek op wil zetten.
- "Aanvoertemperatuur — Advies vs Werkelijk" hing buiten het stookseizoen
  permanent in een laadspinner. mini-graph-card haalt per entity de historie
  op en blijft wachten als een reeks er geen heeft; onder 30 L/h staan het
  stooklijn- en het MPC-advies bewust op unknown, dus die data kwam nooit.
  De grafiek zit nu in een conditional en wordt vervangen door één regel die
  het actuele debiet noemt en zegt waarom er niets te vergelijken valt.
  De twee condities zijn elkaars exacte tegenhanger, unavailable inbegrepen,
  zodat er tijdens een herstart geen gat valt.

## v0.9.14 — 2026-08-31

Rendement: de maat bruikbaar maken voor waar hij voor bedoeld is

- Norm bevroren: de beoordeelde stookdagen zitten niet meer in hun eigen
  referentie. Zonder dit schoof een echte verbetering de mediaan van haar
  eigen temperatuurbin mee omhoog en las ze na een seizoen weer als 1,00.
- Bins per seizoenshelft. Op 226 echte stookdagen scheelde de norm bij
  9-15 graden 12 tot 21% tussen najaar en voorjaar; die bias zat eerder
  volledig in het getal en werd met drie alinea's disclaimer weggeschreven.
- Nieuwe optie: wijzigingsdatum. Bevriest de norm op alles ervoor en toetst
  alle dagen erna daaraan, met een tweesteekproefstoets op de gemeten
  dagspreiding en een minimum van 7 stookdagen.
- Alleen dagen uit dezelfde periode van het jaar doen mee aan dat oordeel.
  Februari tegen mei meet de seizoensstaart en niet je aanpassing.
- Losse dag en 7-daags gemiddelde uit kaart en attributen: een getal tonen
  met "dit betekent niets" eronder is netto negatief.

Herverdeling verwijderd

- De kaart kon alleen melden dat er niets werd aangestuurd, en de gamma-knop
  deed op elke stand hetzelfde. Sensor, optie en kaart weg; de rekenkern in
  analysis/demand_shift.py blijft staan voor als het ooit echt gaat sturen.
- Vervallen entity wordt bij het laden uit het register opgeruimd.

Vooruitblik van 6 naar 12 uur

- simulate_6h klemde de horizon hard op 6, ook bij een langere forecast.
  Heet nu simulate_forward en volgt de aangeleverde arrays.
- MPC_FORECAST_HOURS gelijkgetrokken met COAST_MAX_HOURS, zodat de
  vooruitblik en de uitlooptijd naast elkaar te leggen zijn.
- Attribuut forecast_6h heet nu forecast, met forecast_uren ernaast, en
  gaat niet langer bij elke state-write de recorder in.

## v0.9.13 — 2026-08-30

De gamma-scan uit v0.9.12 sloeg op hol buiten het stookseizoen. Bij een
buitentemperatuur boven het nulpunt is de warmtevraag nul, levert elke gamma
exact nul op, en wint bij gelijke opbrengst de laagste — dus verfijnde hij rond
0,5 en kwam er een tabel van veertien nullen uit. De kaart viel daarbij terug op
de verkeerde verklaring: dat geen enkele gamma iets oplevert zonder dat het
firmwareplafond of de comfortgrens ingrijpt, terwijl er niets begrensd was.

scan_gamma() doet nu eerst een nulmeting en geeft een lege scan terug als er geen
vraag in het venster zit. De kaart zegt dan wat er aan de hand is: geen
warmtevraag, dus niets te verschuiven. De andere melding blijft staan voor het
geval waar hij wél hoort.

Geen enkele test ving dit, want die draaien allemaal op een winterdag. Er staan
er nu twee bij: de zomer-uitstap zelf, en de tegenproef dat een dag met vraag nog
steeds een scan oplevert — zodat die uitstap niet stilletjes alles uitschakelt.

Gevonden op de live data direct na het installeren van v0.9.12.

## v0.9.12 — 2026-08-30

Gamma was tot nu toe een knop zonder schaalverdeling: je zette hem op een getal
en wachtte een maand om te zien of het iets deed. scan_gamma() rekent het hele
bereik door — grof aan de uiteinden, in stappen van 0,1 rond het optimum — en
zet per waarde de besparing, de kamerdrift en de begrenzingen naast elkaar.

Een punt telt alleen als kandidaat wanneer noch het firmwareplafond noch de
driftlimiter ingrijpt. Daarboven is de berekende besparing geen voorspelling
meer maar een uitkomst van de begrenzing. Het advies is vervolgens niet de
hoogste opbrengst maar de laagste gamma die daar nog bij in de buurt komt:
gamma kost comfort, en een half procentpunt is die extra drift niet waard.

De herverdelingskaart toont dat als tabel, met de grove stappen plus de
adviesregel. De laatste kolom blijft leeg zolang er niets aan de hand is en
noemt anders de reden.

Verder in deze release:

- De compressorstarts-sensor schreef zijn opslag weg bij elke state-change van
  de bron. Met een bron die de modulatie meldt zijn dat tien tot twintig
  identieke schrijfacties per beurt. Nu alleen nog als een beurt opent of sluit.
- De grafiek "Verhouding tegen buitentemperatuur" toonde epoch-milliseconden op
  de x-as en één punt. apexcharts-card houdt hoe dan ook een datetime-as aan;
  temperatuur wordt nu als pseudo-tijdstip gecodeerd, zoals de andere
  spreidingsgrafieken in dit dashboard al deden.
- De forecast wordt nog één keer per update opgebouwd in plaats van bij elke
  aanroep. Zonder dat zou de scan hem vijftien keer per state-write bouwen.
- De rendementskaart legt nu uit dat de norm je eigen verleden is en geen
  fabrieksopgave, wat je met het getal doet, en waarom voorjaarsdagen onder 1
  uitkomen zonder dat er iets mis is. De zin "de norm bindt op
  buitentemperatuur, niet op seizoen" is vervangen door een voorbeeld.

## v0.9.11 — 2026-08-29

De kaart "Verhouding tegen buitentemperatuur" viel uit met een Configuration
error. Op series-niveau stond type: scatter, en apexcharts-card 2.2.3 kent daar
alleen line, column en area. Hersteld naar het patroon van v0.2.38: type: line
met stroke_width nul, punten zonder lijn, scatter via de chart-opties.

Dit ging nu voor de derde keer mis — v0.2.37 draaide een eerdere poging terug,
v0.2.38 zette het patroon neer en 9dde328 zette er alsnog weer scatter in. De
bestaande tests konden het niet zien: een kaart die apexcharts weigert is nog
steeds geldige YAML. Er staat nu een test op die elk series-type in het
uitgeleverde dashboard toetst.

## v0.9.10 — 2026-08-29

Compressorstarts telde hp2 niet betrouwbaar mee. De rol stond niet in de
SourceRegistry, waardoor hp2 buiten de state-change listener viel en alleen op de
vijf-minutentick binnenkwam: looptijden te kort, starts te laat gestempeld en
korte beurten volledig gemist.

Beurtgrenzen komen nu van de last_changed van de bron in plaats van de eigen
klok, zodat een late melding de beurt niet meer inkort. Databronnen telt een rol
zonder kandidaten niet langer als gat.

- Compressorstarts: hp2 ook echt bewaken, en beurten op de meettijd stempelen

## v0.9.9 — 2026-08-29

Dashboard: leeg dashboard wordt gevuld in plaats van opnieuw aangemaakt, wat
anders bij een halve aanmaak voor altijd zou blijven mislukken (3ad09f2).

Rendement: het venster achter de verhouding heet nu wat het is — de laatste 30
stookdagen, met datumbereik en een melding buiten het stookseizoen. Twee
grafieken erbij die tonen wat een enkel getal niet kan: de reeks per stookdag
over de tijd en de verhouding tegen buitentemperatuur. De seizoensbeperking van
de maat staat nu expliciet op de kaart en in de README (9dde328).

Tests: 578 groen.

- Rendement: het venster eerlijk benoemen en de reeks tonen
- Leeg dashboard opnieuw vullen in plaats van opnieuw aanmaken

## v0.9.8 — 2026-08-29

Compressorstarts tellen — kortcyclen zichtbaar maken.

Op verzoek van een gebruiker: laat zien hoe vaak de Quatt (her)start. Veel starts
terwijl het buiten niet warm is, wijst op een te hoge stooklijn. Dat klopt, en
het was een gat: een warmtepomp die niet lager kan moduleren dan haar minimum
heeft maar één manier om minder warmte te leveren, namelijk uit- en weer
aanslaan. Een te hoge stooklijn is daardoor niet zichtbaar als een hoge
aanvoertemperatuur maar als veel korte draaibeurten.

Zie b9208d2 voor de opzet en b5c9660 voor de correctie op het duo-gedrag.

Tests: 568 groen.

- Compressorstarts: beide warmtepompen tellen, niet alleen hp1
- Compressorstarts tellen — kortcyclen zichtbaar maken

## v0.9.7 — 2026-08-29

De reparatiemelding gaf maar één uitweg: overschrijven.

Een melding met is_fixable opent meteen de flow, en die toonde een
bevestigingsformulier met een leeg schema. Daarmee is Submit de enige knop, en
Submit vervangt het dashboard. Wie zijn eigen versie wilde houden kon alleen het
dialoog wegklikken — en dan bleef het issue staan en kwam het bij de volgende
herstart gewoon terug. "Nee" was daarmee geen antwoord maar uitstel, precies het
tegenovergestelde van wat v0.9.4 beloofde.

Nu een menu met twee echte uitkomsten:

* het nieuwe dashboard overnemen, met de waarschuwing dat eigen aanpassingen
  verloren gaan;
* het eigen dashboard houden en er niet meer naar gevraagd worden.

Beide ronden de flow af met async_create_entry, want alleen dan ruimt HA het
issue op; async_abort laat het staan.

Afwijzen wordt onthouden op de vingerafdruk van de meegeleverde versie, niet als
losse vlag. Komt er later een nieuwere versie, dan is dat een nieuw aanbod en
wordt het opnieuw gevraagd — anders zet één klik het dashboard voorgoed stil.
Schrijven we het dashboard later alsnog, dan vervalt de afwijzing: wat er dan
staat komt weer van ons.

Tests: 526 groen (+8), waaronder de vraag die dit aan het licht bracht — komt de
melding na afwijzen terug? Beide bewakingen geverifieerd door het oude gedrag
terug te zetten en te controleren dat de juiste test omvalt.

## v0.9.6 — 2026-08-29

Manifest-sleutelvolgorde herstellen.

v0.9.5 loste de ontbrekende lovelace-afhankelijkheid op maar viel op het
volgende hassfest-punt: sleutels horen domain, name, daarna alfabetisch te
staan. De rest van het manifest stond al goed; after_dependencies erbij zetten
op de plek waar het logisch leek — naast dependencies — brak precies dat.

Nu op de alfabetische plek, meteen na name.

De test uit v0.9.5 controleerde alleen of de afhankelijkheden gedeclareerd
waren, niet hoe. Daar is de volgordecontrole aan toegevoegd, zodat de hele
manifest-validatie van hassfest lokaal gedekt is in plaats van per fout één
release. Geverifieerd door het manifest terug te zetten naar de v0.9.5-staat en
te controleren dat de juiste test omvalt.

Tests: 518 groen (+1). Geen gedragswijziging.

## v0.9.5 — 2026-08-29

Hassfest repareren: lovelace als after_dependency.

v0.9.4 viel om in CI. dashboard.py importeert ConfigNotFound uit
homeassistant.components.lovelace, en daarmee werd de afhankelijkheid op
lovelace voor het eerst zichtbaar voor de statische controle. Tot dan toe raakte
de code lovelace alleen aan via de string hass.data["lovelace"], en dat ziet
hassfest niet.

after_dependencies en niet dependencies: zonder lovelace draait de integratie
prima, er wordt dan alleen geen dashboard aangemaakt. Als harde dependency zou
de integratie helemaal niet meer laden op zo'n installatie.

Puur een manifest-kwestie; er verandert niets aan het gedrag. v0.9.4 draait, hij
faalt alleen de validatie.

Daarnaast een test die dit voortaan lokaal vangt. Hassfest draait pas in CI — na
de push, na de tag — en dat is te laat om het nog netjes op te lossen. De test
loopt alle .py-bestanden langs op imports uit homeassistant.components en eist
dat elke component in dependencies of after_dependencies staat. Platforms die we
zelf leveren tellen niet mee: daarvoor is het bestaan van sensor.py het bewijs,
niet een regel in het manifest. Geverifieerd door het manifest terug te zetten
naar de v0.9.4-staat en te controleren dat beide tests omvallen.

Tests: 517 groen (+2).

## v0.9.4 — 2026-08-29

Het meegeleverde dashboard blijft nu meegroeien.

Tot nu toe maakte de integratie het dashboard één keer aan en raakte het daarna
nooit meer aan: async_setup_dashboard begon met `if _DASHBOARD_URL in dashboards:
return`. Dat was veilig — niemands handwerk ging verloren — maar het betekende
ook dat elke dashboardverbetering alleen nieuwe gebruikers bereikte. Wie de
integratie al draaide bleef zitten met de versie van zijn eerste installatie,
zonder melding en zonder zichtbaar verschil. De v0.9.3-wijzigingen aan de
forecast-tabel en de kamerdrift kwamen bij niemand aan.

Altijd overschrijven kan niet: het is een gewoon opslag-dashboard, dus eigen
kaarten staan in hetzelfde bestand. De oplossing is weten of er iets te
overschrijven valt. Bij elke schrijfactie bewaren we nu een vingerafdruk van wat
we wegschreven; bij de volgende start vergelijken we die met wat er staat.

* gelijk  -> onaangeraakt, dus stil bijwerken;
* anders  -> aangepast, dus afblijven en het vragen via een reparatiemelding.

Bestaande installaties hebben nog geen vingerafdruk. Die vallen bewust in de
tweede categorie: onbekende herkomst telt als aangepast. Zou dat andersom staan,
dan overschrijft één update in één klap alle bestaande dashboards. Wie toevallig
al de meegeleverde versie draait, krijgt de herkomst gratis vastgelegd zonder dat
er iets geschreven wordt — dat is de route waarlangs bestaande installaties uit
het onbekend-gat klimmen.

De reparatiemelding waarschuwt expliciet dat bevestigen eigen aanpassingen kost;
negeren houdt het dashboard zoals het is. Daarnaast is er een service
quatt_stooklijn.update_dashboard voor wie er zelf om vraagt.

Verder rechtgezet: hass.data["lovelace"] was vroeger een dict en is later een
dataclass geworden. De oude code deed alleen getattr en deed op de dict-vorm dus
stilletjes niets. Beide vormen worden nu ondersteund.

De README beschreef nog de handmatige import; dat klopte al niet meer.

Tests: 515 groen (+20). De beslislogica staat los van Home Assistant en is
rechtstreeks getest; beide kritieke bewakingen zijn geverifieerd door ze
opzettelijk te breken en te controleren dat de juiste tests omvallen.

## v0.9.3 — 2026-08-28

Weersverwachting: herpogingen na het opstarten.

De eerste ophaalpoging valt in async_added_to_hass, en op dat moment is de
weather-integratie er soms nog niet. De fout werd op debug-niveau weggeslikt,
dus onzichtbaar, en de forecast bleef tot de volgende uurlijkse tik leeg. De
MPC-tabel toonde dan een uur lang voor elk uur dezelfde huidige buitentemperatuur
(condition: current), en de herverdeling kan op een vlakke reeks per definitie
niets vinden.

Nu drie herpogingen op 30 s, 2 min en 5 min, en een warning zodra het daarna nog
steeds niet lukt — met de naam van de weather-entity erbij. Herstelt hij later
alsnog, dan volgt een info-melding.

Daarnaast liet een mislukte poging self._forecast = [] achter, waardoor een
tijdelijke storing een goede verwachting weggooide. De vorige verwachting blijft
nu staan.

Geen aanvoeradvies zonder warmtevraag.

De MPC-sensor klemt zijn advies op MPC_SUPPLY_TEMP_MIN (20 graden). Bij nul
warmtevraag kwam daar de retourtemperatuur uit, die vervolgens naar 20 werd
opgetild — een advies van 20 graden terwijl er niets te adviseren viel, en
zichtbaar naast een stooklijnadvies van 17,2. Beide adviessensoren geven nu
niets terug als de warmtevraag nul is, net zoals de foutsensoren zwijgen bij
stilstand. ChMaxWater slaat een ontbrekende bronwaarde al netjes over.

Twee tests legden het oude gedrag vast en zijn omgeschreven naar het nieuwe
contract, met een extra test op de grens: netto vraag net boven nul geeft nog
wel een advies.

Dashboard: buitentemperatuur in de 6-uurs forecast op één decimaal (was
16.2700004577637), en de voorspelde kamerdrift toont een streepje in plaats van
None wanneer er niet verschoven wordt.

Tests: 495 groen.

## v0.9.2 — 2026-08-28

Fix: warmtevraag_verschoven bleef unknown.

De schaduwsensor riep self._mpc.model aan; de property heet thermal_model.
Elke state-write gaf een AttributeError, dus de sensor kwam nooit verder dan
unknown. Ook de type-annotatie wees naar een niet-bestaande klassenaam.

De tests in 0.9.1 vingen dit niet. Ze controleerden de broncode als tekst
(assert "async_generate_entity_id" in src) en zo'n check ziet een verkeerde
attribuutnaam per definitie nooit. Er staan nu drie tests bij die de property
daadwerkelijk uitvoeren op een stub-object; teruggezet naar de foute naam vallen
er twee om.

Dashboard: kaart "Rendement & herverdeling" op de MPC-tab. Toont de
weerneutrale rendementsmaat met haar 7- en 30-daags gemiddelde en het aantal
stookdagen waaruit de norm is gebouwd, plus de verwachte besparing van de
herverdeling, het venster, de voorspelde kamerdrift en het aantal uren boven het
firmwareplafond. Waarschuwt apart wanneer de driftbegrenzing ingrijpt of wanneer
de verdeling boven Rated maximum house power uitkomt.

Bij gamma=0 legt de kaart uit dat de herverdeling uit staat en dat er niets mee
wordt aangestuurd.

Tests: 494 groen.

## v0.9.1 — 2026-08-28

Twee meetsensoren richting 1.0 — beide read-only, niets wordt aangestuurd.

sensor.quatt_warmteanalyse_cop_prestatie
  Rendement genormaliseerd op buitentemperatuur. De kale dag-COP volgt vooral
  het weer (op deze installatie 1,85 bij -5 graden en 4,55 bij +13) en is
  daarmee onbruikbaar om een regelwijziging aan te toetsen. Deze sensor deelt
  de gemeten dag-COP door wat de installatie bij die temperatuur normaal
  presteerde. Referentiecurve is een gebinde mediaan, geen regressie: de curve
  knikt af boven 13 graden en een kapotte dag mag de norm niet verschuiven.
  State is het 30-daags gemiddelde; met ~12 procent dagruis zou een losse dag
  een trend suggereren die er niet is.

sensor.quatt_warmteanalyse_warmtevraag_verschoven
  Schaduwsensor: dezelfde warmtevraag, herverdeeld naar de uren met de beste
  COP. Nergens aan gekoppeld. Harde voorwaarde is energie-neutraliteit; alleen
  uren met werkelijke vraag doen mee, anders zou er gestookt worden boven de
  eigen stookgrens. De weging gebruikt uitsluitend buitentemperatuur-forecast
  en COP-curve — zon en kamerfout blijven bij de firmware, meewegen zou
  dubbeltellen.

  Comfort wordt op drie lagen bewaakt: energie-neutraliteit, een driftschatting
  uit de geleerde thermische massa die de verschuiving evenredig terugschaalt
  bij meer dan 0,3 K, en de comfortterm van de firmware zelf.

Nieuwe optie demand_shift_gamma (0-3, standaard 0). Bij 0 is de verschoven
reeks per definitie identiek aan de gewone.

DEMAND_SHIFT_HOURS = 24 staat bewust los van MPC_FORECAST_HOURS. De winst hangt
aan de dagzwaai binnen het venster — gemeten 0,09 procent bij 6 uur tegen 6,65
bij 24 — maar MPC_FORECAST_HOURS verhogen zou de displayforecast meevergroten
en het attribuut viervoudigen in de recorder.

Gemeten op 20 januari 2026: bij gamma=1 een besparing van 1,17 procent en een
drift van 0,16 K. Een eerdere schatting van 38 procent was fout; dat was het
COP-verschil tussen twee temperaturen, niet wat een energie-neutrale
herverdeling oplevert.

Tests: 491 groen (was 439). De normalisatie en het nul-uren-masker zijn
geverifieerd door ze te slopen en te zien welke tests omvallen.

## v0.9.0 — 2026-08-28

Minor bump in plaats van patch: substantiele nieuwe functionaliteit sinds
0.8.0, zonder breaking changes.

Breaking-change analyse over v0.8.0..HEAD:
- Config entry VERSION blijft 1, geen migratie nodig.
- Opslag-schema's ongewijzigd: insights_cache v1, thermal_model v2 sinds
  v0.4.1. Geen dataverlies bij upgrade.
- Geen enkele unique_id verwijderd of hernoemd; vijf toegevoegd
  (coast_time_min, heat_demand, power_house_calibration, source_overview,
  source_<rol>). De diff bevat uitsluitend toevoegingen.
- Geen CONF_*-key verwijderd, dus opgeslagen configuratie blijft geldig.
  De verwijderde DEFAULT_*_ENTITY-constanten waren interne fallbacks die
  nooit in een config entry stonden.
- Geen services verwijderd, manifest ongewijgd op requirements en
  dependencies, HACS-minimum nog HA 2024.1.0.
- Geen deprecation-waarschuwingen uit deze integratie op HA 2026.8.3.

Een gedragswijziging om te vermelden: sinds v0.8.22 worden de config-velden
indoor_temp_entity, boiler_heat_entity en power_input_entity daadwerkelijk
opgevolgd. Die konden eerder worden ingevuld terwijl de bronregistratie ze
negeerde. Een blijven staande dode instelling maakt niets stuk -
TestBestaandeConfiguraties legt vast dat niet-bestaande en unavailable
entiteiten worden overgeslagen.

1.0 blijft gereserveerd voor het daadwerkelijk aansturen van OpenQuatt met
de MPC-regelaar. Tot dan adviseert de integratie; de twee schrijfpaden
(ch_max_water, geluidsniveau) staan standaard uit.

## v0.8.24 — 2026-08-28

Documentatie: README herzien voor nieuwe gebruikers.

Feitelijke fouten gecorrigeerd:
- "Adapting the dashboard to your setup" beschreef drie tabellen met
  entity-IDs die je zou moeten nalopen en een find-and-replace. Het
  dashboard verwijst inmiddels uitsluitend naar de quatt_warmteanalyse-
  spiegels plus number.cic_max_water_temperature; er valt niets te
  vervangen. Sectie teruggebracht tot de twee werkelijke uitzonderingen.
- sensor.quatt_warmteanalyse_quatt_advies bestaat niet (_parameters).
- Twee verwijzingen naar een "Shadow Validatie"-tab die er niet is.
- OpenQuatt-links wezen naar een lege org-pagina en naar een repo die
  niet bestaat; beide nu OpenQuatt/OpenQuatt.
- "four data sources" terwijl de tabel eronder er vijf noemt.
- Knie-store en insights-cache stonden op 3 jaar retentie; beide zijn
  KNEE_YEARS_TO_KEEP = 100, effectief nooit gepurged.
- Vijfde dashboardtab heet Systeem, niet Geluid.

Structuur omgedraaid. Installatie stond op regel 231, achter tweehonderd
regels diepe referentie over MPC-interne werking en Power House-
feedforward. Nu: Terminology, Features, Requirements, Installation,
Configuration, Data sources, First run, Usage, Sensors, Services, daarna
pas de verdieping. Alle achttien bestaande secties behouden.

Twee nieuwe secties:
- Terminology — de Nederlandse vaktermen (stooklijn, stookgrens,
  knikpunt, nominaal vermogen) die de hele README gebruikt maar nergens
  uitlegde.
- First run — wat wanneer beschikbaar komt, en expliciet dat 'unknown'
  op de foutsensoren bij stilstand en een lege bronnentabel vlak na een
  herstart geen fouten zijn.

Screenshots van de Overzicht- en MPC-tab toegevoegd; het dashboard was
tot nu toe alleen in tekst beschreven.

Vertaling van quatt_cloud_enabled aangescherpt: de knop is vooral zinvol
met een tweede lokale bron, omdat je anders per rol één kandidaat
overhoudt zonder terugval.

## v0.8.23 — 2026-08-28

Quatt cloud-API optioneel maken.

- Nieuwe optie quatt_cloud_enabled (standaard aan, bestaande installaties
  merken niets). Uit betekent geen API-aanroepen, niet geen cache: het
  recente venster wordt op dezelfde manier als het historische venster
  cache-only gelezen, zodat de opgebouwde insights-cache (retentie 100
  jaar) gewoon blijft meedoen aan de analyse.
- De recorder-tak neemt nieuwe dagen over. Die leest long-term statistics
  (statistics_during_period, period="day"), niet ruwe states, en is dus
  niet onderhevig aan purge_keep_days. Hij berekent alle kolommen zelf,
  averageCOP incluis, uit de energietotalen.
- De knie-oogst raakt de cloud nergens: die loopt via de kandidatenlijsten
  en de recorder, en de backfill werkt met de cloud uit door op de
  bestaande cache.

Dashboard: de Databronnen-kaart meldt wanneer de cloud uit staat, met de
omvang en einddatum van de cache, plus een aparte regel zodra die meer dan
een dag achterloopt (een dag achterstand is normaal, vandaag is nog niet
compleet).

Tests: 439 groen. test_cloud_toggle bewaakt dat "cloud uit" wel de API
overslaat maar het cache-venster niet, want dat laatste zou de historie
alsnog weggooien. Daarnaast vier upgradetests bij test_sources voor het
gedrag van 0.8.22 op bestaande configuraties: een blijven staande, dode
instelling mag geen meting stukmaken.

## v0.8.22 — 2026-08-27

Bronkeuze per meting instelbaar.

- Drie ontbrekende config-sleutels toegevoegd: control_setpoint_entity,
  room_setpoint_entity en cop_entity. Die rollen waren principieel niet
  te kiezen, dus won de detectievolgorde (Quatt vóór OpenQuatt) altijd.
- ROLE_CONF_KEYS als enige koppeltabel rol -> config-sleutel. De kopie in
  SourceRegistry._configured_for kende maar 5 van de 11 rollen, waardoor
  het optiescherm indoor_temp, boiler_heat en power_input wel aanbood maar
  de bronregistratie ze negeerde.
- Optiescherm stelt de actieve bron voor in plaats van de Quatt-detectie.
  Staat de Quatt-sensor op 'unknown', dan is de registratie al doorgeschoven
  naar OpenQuatt; het formulier suggereerde dan een dode entity.
- power_input en boiler_heat lopen mee via de coordinator, zodat de
  historische analyse de ingestelde bron gebruikt in plaats van altijd de
  Quatt-sensor.

Dashboard: Databronnen-tabel toonde alle 11 rijen op een regel. De YAML
folded scalar (>) vouwt losse regelovergangen tot spaties, en de for-loop
miste de blanco regels die de andere tabellen wel hebben. Ook de blockquote
eronder liep mis ("leveren > niets").

Tests: 431 groen. Nieuwe volledigheidsguard faalt zodra een rol geen
config-sleutel heeft of het optiescherm hem niet aanbiedt.

## v0.8.21 — 2026-08-25

Stookgrens wordt geadviseerd zodra de meting er iets over te zeggen heeft

De kalibratiesensor liet T0 bewust met rust: boven de stookgrens wordt niet
gestookt, dus de regressie heeft daar geen data en het nulpunt is
extrapolatie. Dat bezwaar klopt nog steeds, maar het zegt alleen dat we het
nulpunt niet nauwkeurig kénnen — niet dat elke waarde even goed is.

Wat er wél uit de meting volgt is wat een verkeerd nulpunt kost. De
feedforward vraagt dan overal UA·(T_balans − T0) watt te weinig, elke
stookdag opnieuw. Bij deze woning was dat 189 W bij een stookgrens van 16,0,
en dat is niet aan de meetdagen boven de stookgrens af te lezen maar aan de
systematische afwijking van de dagen eronder. Zolang de sensor "model is
gekalibreerd" meldde terwijl die 189 W erin zat, was de melding misleidend.

De afwijking wordt nu gepubliceerd als stookgrens_afwijking_w, en zodra hij
groter is dan wat één knopstap kan corrigeren wordt het gemeten balanspunt
geadviseerd. Tc en Pr worden dan tegen dat nieuwe nulpunt gerekend, want
anders levert het advies een drietal op dat onderling niet klopt.

De drempel is wat het geheel bruikbaar maakt in plaats van drammerig: binnen
één stap zwijgt het advies, dus het duwt T0 één keer naar de meting en houdt
daar op. Wiskundig is dit hetzelfde als het balanspunt adviseren; het
verschil zit in wanneer er iets gezegd wordt, en in dat de afwijking
meegepubliceerd wordt zodat de extrapolatie zelf te wegen is.

Zes tests legden het oude gedrag vast en zijn herschreven naar de nieuwe
bedoeling. Eén ervan verdient aandacht: dat Tc en Pr de T0 van de regelaar
volgen geldt nu alleen binnen de band waarin niet geadviseerd wordt —
daarbuiten horen ze juist bij het geadviseerde nulpunt, en daar is een eigen
test voor bijgekomen.

## v0.8.20 — 2026-08-25

Testdekking voor de warmtevraag, met installaties zonder OpenQuatt of Quatt

De coverage wees uit dat de klasse zelf grotendeels ongetest was: het
testharnas bouwt de sensor met __new__ en overschrijft de bron, dus
async_added_to_hass draaide nooit. Daarmee had de hartslag uit v0.8.19 —
de fix voor de subtielste fout van deze ronde — geen enkele test. De
CoordinatorEntity-stub kreeg een lege async_added_to_hass zodat een entity
zijn eigen registratie kan draaien, en de hartslag is nu vastgelegd op
zowel zijn bestaan als zijn interval ten opzichte van de leeftijdsgrens.

Twee configuraties die makkelijk buiten beeld vallen zijn nu expliciet
gedekt in de interlock. Een kale CiC zonder OpenQuatt: daar is deze
schrijfroute de enige aansturing die de integratie heeft, dus onterecht
terugtreden legt haar stil zonder dat er iets voor in de plaats komt. En
OpenQuatt zonder de Quatt-integratie, waar geen enkele sensor.heatpump_*
bestaat — inclusief het omschakelmoment waarop de koppeling wél gaat lopen.

Verder vastgepind dat de sensor zijn buitentemperatuur op rol opvraagt in
plaats van op naam. Dat is precies wat hem voor beide installaties laat
werken, en een hardgecodeerde entity-ID zou het voor de helft van de
gebruikers stil breken.

Randgevallen erbij: een warmteverliesgetal van nul, een ontbrekend
balanspunt zonder regelaar, een niet-numerieke buitentemperatuur, en de
attributen vóór de eerste analyse — die leest het dashboard namelijk ook.

heat_demand.py staat op 100%, discovery.py op 99%, en de warmtevraag-sensor
heeft geen ongedekte regels meer.

## v0.8.19 — 2026-08-25

Vijf bevindingen uit de code review op v0.8.18

**Een vreemde externe vraag markeerde onze koppeling als actief.** `active`
volgde de firmware zodra die iets zei, ook als de keten aan onze kant niet af
was. Maar `demand source = external` zegt dát er een externe vraag stuurt,
niet van wie. Stond de bronhelper nog op een testwaarde, dan trad de
ch_max_water-route terug terwijl onze vraag helemaal niet aankwam, en meldde
het dashboard een koppeling die de statustekst er direct naast ontkende.
Beide kanten moeten nu kloppen: de keten compleet, en de firmware die niet
tegenspreekt.

**De versheidscontrole kon niet afgaan.** De sensor herrekende alleen op een
state-change van de buitentemperatuur, en de coordinator ververst enkel op
verzoek — dus juist een bevroren bron gaf geen enkele trigger. De controle
was inert in precies het scenario waarvoor ze bestond. Er is nu een hartslag
van vijf minuten, ruim onder de grens van dertig.

**De interlock keek niet of er wel een vraag was.** Zonder analysedata, of met
een te oude bronmeting, publiceert de sensor niets. Terugtreden legde dan
beide routes tegelijk stil. De waarde telt nu mee.

Verder: `native_value` liep buiten de detectiecache om en scande het hele
entity-register opnieuw, wat de optimalisatie tien regels lager ongedaan
maakte — er is nu één kortstondig geheugen dat beide uitleespaden deelt. En
de melding over een bevroren bron kwam drie keer per state-write in het log,
nu één keer per keer dat het gebeurt.

De eerste bevinding legde ook een gat in de tests bloot: er stond wel een
test voor een vreemde externe vraag, maar die toetste alles behalve `active`.

## v0.8.18 — 2026-08-25

Warmtevraag rekent vanaf de stookgrens van de regelaar

De sensor gebruikte het gemeten balanspunt (16,66) terwijl de regelaar op
16,0 staat. power_house.py betoogt al uitgebreid dat de regressie het
balanspunt niet kan zien — boven de stookgrens wordt niet gestookt, dus die
dagen vallen uit de fit, en de warmste waarneming ligt anderhalve graad
onder het nulpunt dat de fit eruit haalt. De kalibratiesensor neemt de
stookgrens daarom al over; deze sensor deed dat niet, en dan publiceert
dezelfde integratie twee huismodellen over hetzelfde huis.

Het verschil is niet alleen cosmetisch. In het bandje tussen beide nulpunten
vroeg de sensor tot 188 W terwijl het firmware-model daar 0 staat: als
externe vraag zou dat de installatie boven haar eigen stookgrens laten
stoken. Zonder regelaar blijft de meting het nulpunt, want dan is er geen
ander.

Koppelstatus is bevestigd in plaats van voorspeld

Dat de koppeling actief is werd afgeleid uit drie voorwaarden aan de
HA-kant. De firmware publiceert het antwoord zelf via Power House – demand
source, en die krijgt nu het laatste woord. Zo komt de stille faalmodus in
beeld waar alle drie de schakels goed staan terwijl de firmware de waarde
alsnog verwerpt en op haar eigen model draait. Kent de firmware die sensor
niet, dan blijft de voorspelling gelden — geen uitsluitsel is iets anders
dan een ontkenning. P_house is bewust niet gebruikt: die toont altijd de
gemodelleerde waarde, ook terwijl een externe vraag stuurt.

Bevroren buitentemperatuur wordt opgemerkt

Het bestaande vervalgedrag dekt alleen het geval dat onze sensor wegvalt.
Een bronsensor die blijft hangen levert nog steeds een geldig getal, dus de
proxy blijft valid en de firmware ziet geen reden om terug te vallen. De
grens ligt op 30 minuten: over 24 uur meet deze installatie een mediaan gat
van 60 s, p90 300 s en een grootste gat van 950 s, dus een strakke drempel
zou de vraag routinematig intrekken en de firmware telkens naar haar
terugvalmodel duwen. Te ruim kost hoogstens een paar honderd watt afwijking
die de comfortterm wegregelt.

## v0.8.17 — 2026-08-25

Koppelinstructie alleen tonen waar er iets te koppelen valt

De warmtevraag-kaart drong bij elke niet-actieve koppeling aan op het
omzetten van een OpenQuatt-keuzeknop. Voor een installatie met alleen een
CiC is dat een aansporing om iets te doen wat niet kan: de knop bestaat
daar niet, en de kaart zei er in dezelfde adem bij dat OpenQuatt niet
gevonden was.

De sensor draagt nu de gevonden keuzeknop als attribuut, en het dashboard
hangt de instructie daaraan op in plaats van aan de statustekst — een
mensleesbare string is geen conditie om logica op te bouwen. Zonder
OpenQuatt blijft de warmtevraag gewoon staan; die is ook los van een
regelaar een zinvolle meting.

Bijvangst: het warmteverliesgetal stond met veertien decimalen in de
attributen, terwijl het balanspunt ernaast al afgerond was.

## v0.8.16 — 2026-08-25

Warmtevraag als koppelvlak naar OpenQuatt's Power House

Sinds OpenQuatt#503 accepteert Power House een externe warmtevraag. Die
vervangt uitsluitend de feedforward P_house; de comfortterm, de clamp op
Rated maximum house power, de slew-limiter en de waterbegrenzer blijven
firmware. Precies de taakverdeling die deze integratie kan invullen: het
huismodel komt hier uit een jaar meetdata, de regeling blijft waar de
veiligheid zit.

sensor.quatt_warmteanalyse_warmtevraag publiceert UA × max(0, T_balans −
T_buiten) in W. De integratie schrijft niets — de gebruiker wijst de
bestaande OpenQuatt-bronhelper hiernaar, en het leegmaken van dat ene veld
is de noodrem. De sensor volgt de buitentemperatuur en niet alleen de
analysecyclus, anders zou de regelaar een uur op een verouderde vraag lopen.

Er wordt bewust niets van de waarde afgetrokken. De firmware trekt Kp·e al
af; zelf compenseren telt dubbel. Datzelfde geldt voor zonnewinst: zon warmt
de kamer, en dat ziet de firmware via diezelfde comfortterm.

async_heat_demand_link() controleert de drie schakels van de keten en meldt
per schakel wat er ontbreekt. Dat is nodig omdat een kapotte koppeling van
buiten onzichtbaar is: OpenQuatt valt stil en correct terug op zijn eigen
huismodel, dus het huis blijft gewoon warm — alleen niet op onze meting.
De keuzeknop wordt via de ESPHome-node op naam gezocht, want die entiteiten
krijgen het gebied als prefix in hun entity-ID.

De ch_max_water-route sluit dit uit en slaat zijn tick over zolang de
koppeling loopt. In Power House is het waterplafond een veiligheidsbegrenzer
(derate naar 0,25 binnen 3 K, trip bij +5 K), geen stuurknop: er alsnog een
aanvoeradvies naartoe schrijven knijpt de vraag die we net zelf stelden — met
een plafond dat, anders dan de vraag, niet vanzelf vervalt.

Dashboard: de Advies-view toont de vraag met de koppelstatus, en waarschuwt
als de vraag boven Pr uitkomt — daar kapt de firmware hem stilletjes af.

## v0.8.15 — 2026-08-22

Gasketel-sensor werd alsnog uit het register verwijderd

v0.8.14 haalde de sound_level_enabled-gate uit het binary_sensor-platform,
maar er is een tweede mechanisme: _async_cleanup_sound_level_entities draait
ná async_forward_entry_setups en verwijdert entiteiten uit het entiteit-
register op unique-ID-suffix zodra de geluidscompensatie uit staat. Het
suffix _gas_boiler_active stond in die lijst, dus de sensor werd aangemaakt
en meteen weer weggegooid — stil, want de opruiming logt op INFO.

Het suffix is uit de lijst gehaald. De regressietest leidt de unique-ID af
uit de entiteit zelf en toetst hem tegen de echte opruimlijst, zodat het
verband tussen die twee niet opnieuw kan wegvallen.

## v0.8.14 — 2026-08-22

Opt-in features verbergen zich nu op het dashboard

De geluidsniveaucompensatie en de aanvoertemperatuur-bijsturing zijn opt-in.
Stonden ze uit, dan bestonden hun entiteiten niet en toonde de Geluid-view
alleen nog foutmeldingen: de vermogensgrafiek en de history-graph braken op
sensor.quatt_warmteanalyse_geluidsniveau, de begrenzingskaart vulde alleen
n/b. De secties hangen nu aan een visibility-conditie — HA behandelt een
niet-bestaande entity als 'unavailable', dus ze verdwijnen vanzelf en komen
terug zodra de optie aan gaat. De view heet daarom Systeem in plaats van
Geluid, en de vermogensgrafiek is ontdaan van de geluidsserie zodat hij
altijd werkt.

Bijvangst: bij Databronnen en Aanvoertemperatuur begrenzing stond
grid_options op sectie- in plaats van kaartniveau, waardoor die twee nooit
hun volle breedte kregen.

Gasketel-sensor losgekoppeld van de geluidscompensatie

binary_sensor.quatt_warmteanalyse_gasketel_actief hing achter
sound_level_enabled omdat de compensatie zijn eerste afnemer was. Of de
gasketel bijspringt is een eigenschap van de installatie; wie de compensatie
uitzette raakte die meting ook kwijt. De entity-ID wordt nu vastgepind: voor
iedereen met de compensatie uit is dit een nieuwe entity, en HA zou de ID
anders uit het gebied van het device afleiden.

## v0.8.13 — 2026-08-22

Entity-ID van de kalibratiesensor vastpinnen

HA leidt de entity-ID van een nieuwe entity af uit het gebied van het device,
waardoor de sensor als sensor.bijkeuken_quatt_warmteanalyse_... werd
geregistreerd en de dashboardkaart hem niet kon vinden. De spiegelsensoren
pinnen hun ID hier al voor; die stap ontbrak bij de nieuwe sensor.

Bestaande installaties houden de oude ID — het entiteitregister hernoemt niet
vanzelf. Die moet handmatig hernoemd worden.

## v0.8.12 — 2026-08-22

Hotfix: twee AttributeErrors na de v0.8.11-reload

- OnlineRCModel.from_dict gebruikt cls.__new__ en slaat __init__ over, maar
  het nieuwe _u_anchored-veld werd daar niet gezet. Het teruglezen van het
  opgeslagen thermisch model faalde daardoor met AttributeError en begon
  opnieuw, waarmee de opgebouwde RLS-historie verloren ging.
- async_resolve_entity liep stuk op een ingestelde kandidatenlijst
  ('list' object has no attribute 'strip'). De buitentemperatuur wordt als
  lijst geconfigureerd, de rest als string. Dit pad wordt alleen als terugval
  geraakt wanneer de bronregistratie nog leeg is — dus precies tijdens een
  herstart of reload, waardoor sensoren niet konden worden toegevoegd en alle
  elf bronrollen op onopgelost bleven staan.

Beide met regressietests afgedekt.

## v0.8.11 — 2026-08-22

OpenQuatt-koppeling: kalibratie in plaats van sturen

- Power House-kalibratiesensor: leidt Tc en Pr af uit het gemeten huismodel
  en de gemeten capaciteitscurve. Tc is het snijpunt van vraag en capaciteit,
  niet de koudste dag; T0 wordt overgenomen van de regelaar omdat de regressie
  boven de stookgrens geen data heeft (warmste waarneming 15,2 °C, nulpunt
  extrapoleert naar 16,7 °C).
- Breakpoint-raster voor OpenQuatt losgetrokken van het advies-raster: de
  firmware staat op -20/-10/0/5/10/15, positioneel overzetten schoof de curve.
- Schrijfroute voor instelknoppen kiest OpenQuatt boven Quatt, omgekeerd aan
  de metingen: de CiC-compatibiliteitslaag bevestigt schrijfacties en negeert
  ze, dus naar de CiC schrijven is een stille no-op. Bestemming wordt elke
  tick opnieuw bepaald en staat in target_entity.
- RC-model: U wordt vastgehouden op de seizoensregressie zolang er te weinig
  warmte-input is om hem te identificeren. Zonder dat zakte de online U in de
  zomer naar 187 W/K terwijl de meting 285 W/K zegt, doordat U/C en g/C bij
  Q_hp ~ 0 inwisselbaar worden. C en g blijven wel leren.
- MPC toont nu de zonnefactor die het actieve model echt toepast; dat was de
  hardgecodeerde 8,0 terwijl de online berekening met de geleerde g rekende.

## v0.8.10 — 2026-08-16

De bronlaag bediende tot nu toe alleen het dashboard. De integratie zelf
resolvede nog rechtstreeks, en die weg kiest op bestaan in plaats van op
beschikbaarheid: een Quatt-sensor die er nog staat maar 'unknown'
teruggeeft won het van een OpenQuatt-sensor die de meting wel levert.
Zichtbaar geworden doordat het RC-model bleef klagen over een ontbrekende
kamertemperatuur terwijl OpenQuatt die gewoon publiceerde.

- sources: async_source_entity() als enige ingang voor de rest van de
  integratie. Valt terug op de losse resolver zolang de registry er nog
  niet is, of als geen enkele kandidaat een waarde geeft.
- sensor/switch/binary_sensor: alle veertien leesplekken omgezet. De
  entity-ID wordt nu per aanroep opgezocht in plaats van bij het
  opstarten vastgelegd.
- sensor: QuattAdviceErrorSensor kreeg zijn entity-ID's als
  constructor-argument mee, één keer bepaald bij setup. Die zoekt ze nu
  zelf op.
- sensor: candidate_entities() — state-change listeners volgen alle
  kandidaten in plaats van alleen de actieve bron. Anders komt er na een
  wegval per definitie geen state-change meer binnen van de opvolger.

Het schrijfpad (ch_max_water) blijft bewust op async_resolve_entity:
daar is één expliciete, stabiele doelentiteit juist gewenst.

## v0.8.9 — 2026-08-16

Repareert de entity-ID's van de spiegelsensoren uit v0.8.8.

Home Assistant bouwt de entity-id van een nieuwe entity op uit de area
van het device. Staat dat device in een area, dan werd het
sensor.bijkeuken_quatt_warmteanalyse_aanvoertemperatuur en wees geen
enkele dashboardverwijzing meer ergens naartoe. De codebase waarschuwde
hier al voor bij QuattCoastTimeSensor; die les was niet toegepast op de
nieuwe sensoren.

- sources: elke MirrorSpec heeft nu een vastgelegde slug; die is het
  publieke contract waar dashboards aan hangen.
- sensor: spiegels en overzichtssensor pinnen hun entity-id met
  async_generate_entity_id, net als QuattCoastTimeSensor al deed.
- __init__: eenmalige migratie die al aangemaakte entiteiten met een
  area-prefix terugzet op hun vaste id. Matcht op unique_id en draait
  vóór het laden van de platforms — daarna pakt HA de bestaande
  registry-id en negeert de vastgepinde waarde.
- sources: classify_source kijkt in het entity-register in plaats van in
  de rol-detectiekaarten. Die bevatten per rol één gekozen entity, dus
  een Quatt-sensor die nét niet won — sensor.thermostat_temperature_outside
  verliest van hp1 — werd ten onrechte als "overig" getoond.
- tests: bewaken dat de slugs uniek en stabiel zijn en dat het dashboard
  geen ruwe meetsensoren meer aanspreekt.

## v0.8.8 — 2026-08-16

Zichtbaar maken welke integratie welke meting levert, en het dashboard
daaraan hangen in plaats van aan vaste entity-ID's.

- sources: nieuwe bronlaag. Per meting wordt continu bepaald welke
  kandidaat een bruikbare waarde levert; de gekozen bron staat in de
  attributen in plaats van dat je hem moet afleiden.
- sensor: elf spiegelsensoren met een stabiel entity-ID, één per meting.
  Het dashboard hangt daaraan en merkt niets van een bronwissel.
- sensor: overzichtssensor "Databronnen" met de volledige kaart van
  meting naar integratie en entiteit, plus welke metingen geen bron
  hebben.
- discovery: rollen erbij voor thermostaat-setpoint, kamer-setpoint en
  COP — die eerste ontbrak, waardoor "Thermostaat vraagt" op het
  dashboard leeg bleef.
- dashboard: alle metingen omgehangen naar de spiegels, plus een nieuwe
  Databronnen-kaart. number.cic_max_water_temperature blijft direct
  aangesproken: dat is een instelknop, geen meting.

Bewust geen debounce op de spiegelwaarde. Bij het schrijfpad is wachten
juist goed, maar een spiegel hoort niet leeg te staan terwijl er een
werkende bron is. Elke spiegel volgt bovendien alle kandidaten in plaats
van alleen de actieve — anders komt een bron die herstelt nooit binnen.

## v0.8.7 — 2026-08-16

Historische analyse kan nu over een bronwissel heen kijken.

- discovery: OpenQuatt (ESPHome) als tweede provider naast de Quatt-
  integratie. De node wordt herkend aan "OpenQuatt Version" en rollen
  worden op ESPHome-naam gematcht, niet op entity-ID — HA nummert
  botsende namen door (curve_tsupply_10degc vs _10degc_2), waardoor
  -10 °C en +10 °C anders stilletjes verwisseld kunnen raken.
- discovery: async_resolve_candidates() levert alle bruikbare entities
  voor een rol in voorkeursvolgorde. Quatt blijft vóór OpenQuatt staan,
  zodat bestaande installaties dezelfde primaire bron houden.
- stooklijn: states_to_minute_series() en coalesce_series(), beide puur
  en los testbaar. De eerste bron blijft leidend; latere vullen alleen
  de minuten die de eerste laat vallen.
- stooklijn: async_fetch_live_history() accepteert kandidatenlijsten
  voor zowel temperatuur als vermogen; een losse string blijft werken.
- coordinator: bouwt die lijsten en zet per bron het aantal geleverde
  minuten plus het onderlinge verschil in data_stats.

Aanleiding: sensor.heatpump_flowmeter_temperature valt weg zodra de
Quatt-cloud hem niet meer voedt, terwijl OpenQuatt dezelfde meting
lokaal blijft opnemen. Eén entity leverde dan een halve reeks.

## v0.8.6 — 2026-08-04

De Quatt-integratie heeft bij haar v2->v3 migratie het generieke
'Heatpump'-device vervangen door losse devices (CIC, Flowmeter,
Heatpump 1, Boiler, Thermostat). HA hernoemt bestaande entity-IDs
niet, dus er lopen twee naamgevingen naast elkaar in het veld:

  vóór migratie : sensor.heatpump_flowmeter_temperature
  ná migratie   : sensor.flowmeter_temperature

Alle hardcoded entity-IDs werkten daardoor maar voor een deel van de
gebruikers, en vier ervan waren niet eens instelbaar.

Nieuw: discovery.py zoekt entiteiten op via de unique_id van de
Quatt-integratie (<hub>:<device>:<sensor_key>). Die sleutel is stabiel
bij hernoemen. Resolutie: ingesteld -> auto-detectie -> terugvalnaam.
Een ingestelde entity die niet bestaat valt door naar auto-detectie,
zodat verkeerd opgezette installaties zichzelf repareren.

Voorheen onbereikbaar, nu instelbaar én zelfoplossend:
- aanvoertemperatuur (sensor.py, switch.py)
- gasketel-warmtevermogen (switch.py, binary_sensor.py)
- recorder-statistieken power_input/boiler_heat (analysis/quatt.py)
- chMaxWater legacy-fallback (ch_max_water.py)

Ook omgezet: drie gedupliceerde _outdoor_entity-properties en twee
paar debiet/retour-properties in sensor.py.

Config flow: alle entity-velden zijn nu EntitySelector met
domeinfilter, voorgevuld met auto-detectie. Typen kan niet meer, dus
een niet-bestaande naam komt er niet meer in.

Bugfix: async_step_options sloeg alleen de geluidsinstellingen op.
Debiet, retourtemperatuur, zon, weer en kamertemperatuur werden
getoond en ingevuld, maar bij opslaan weggegooid.

Tests: conftest kon config_flow.py niet importeren (ConfigFlow-stub
accepteerde geen domain=), waardoor flow-tests nagebouwde logica
testten in plaats van de echte code. Stub gerepareerd plus een fake
entity-register. 214 tests groen (was 169).

const.py bevat geen DEFAULT_*_ENTITY meer; terugvalnamen staan alleen
in discovery.FALLBACK_ENTITIES. Dode RECORDER_COP_ENTITY verwijderd.

## v0.8.5 — 2026-07-19

Dashboard-setpoint-tile toont nu de echte sensor.heatpump_thermostat_control_setpoint
wanneer die bestaat, en valt via een visibility-conditie automatisch terug op
sensor.quatt_warmteanalyse_aanbevolen_aanvoertemperatuur wanneer de Quatt-integratie
die sensor niet aanmaakt (geen thermostaat op de OpenTherm-ingang). Voorkomt de
"unknown entity"-melding bij gebruikers zonder die sensor.

README: control_setpoint verplaatst van de "consistent across all systems"-tabel
naar de "may differ / may be missing"-sectie met uitleg over de fallback.

## v0.8.4 — 2026-07-19

- coordinator: nieuwe analysis_status "no_data" wanneer een run wel
  voltooit maar geen bruikbare output oplevert (geen knik/stooklijn/
  warmteverlies/COP), i.p.v. misleidend "completed"; log op info-niveau
- sensor: translation_key + neutraal timer-sand-icoon voor no_data
- translations (nl/en/de/fr/strings): state-vertalingen voor
  analysis_status; no_data toont als "Voltooid — nog geen stookdata"
- tests/conftest: translation_key toegevoegd aan SensorEntityDescription-stub

- Koel-voorbereiding stap 1: modus-labeling + heating-only filters gecentraliseerd
- Verwijder HACS validate GitHub Action

## v0.8.3 — 2026-06-15

- hard code sensor name to exclude room

## v0.8.2 — 2026-06-15

Tweerichtings-integratie met het energy-os project (prijsgestuurd thermisch
uitlopen met comfort-bewaking):

- thermal_model.py: simulate_coast_time() — vrije afkoel-simulatie (WP uit) die
  voorspelt hoe lang het huis op zijn thermische massa kan uitlopen tot de
  comfort-vloer. Voert de Open-Meteo zon-forecast mee, dus voorspelde zon
  verlengt de uitlooptijd.
- sensor.py: nieuwe QuattCoastTimeSensor (sensor.quatt_warmteanalyse_veilige_uitlooptijd);
  deelt RC-model + forecast met de MPC-sensor via build_forecast_arrays() en een
  thermal_model property. Unavailable tot het RC-model geconvergeerd is.
- const.py/config_flow.py: comfort-vloer-optie (default 19C) + optionele
  EOS throttle-entity.
- stooklijn.py: apply_throttle_mask() sluit door energy-os geknepen minuten
  (cap < 20) uit van knee/heat_loss/COP-fits; coordinator rapporteert het aantal
  uitgesloten minuten in data_stats.
- dashboard: MPC-tab toont veilige uitlooptijd (tegel + uitleg-kaart) met
  graceful fallback-tekst als de sensor nog niet beschikbaar is.
- tests: +12 (coast-time simulatie + throttle-masking).

## v0.8.1 — 2026-05-17

- Nieuwe kolom 'Aanvoer (geen zon)' in forecast-tabel: toont benodigde
  aanvoertemperatuur zonder zonnewinst, naast de kolom mét zonnewinst
- Zowel online RC-model (simulate_6h) als batch-fallback berekenen nu
  supply_temp_no_solar
- Verwijderd: '☀️ Zonnewinst verlaagt de warmtevraag.' melding (onjuist
  's avonds door residuele Open-Meteo straling)

## v0.8.0 — 2026-05-17

- Geluid-tab: dubbelgrafiek samengevoegd; MPC advies toegevoegd aan begrenzing-grafiek
- Verwijder overbodige 'Aanvoertemp. advies vs werkelijk'-grafiek (stond ook al in MPC-tab)
- chMaxWater hernoemd naar 'Aanvoertemperatuur begrenzing' / 'Ingestelde limiet'
- Dead band labels verwijderd uit afwijkingsgrafiek
- Vertaalbestanden (en/de/fr) aangevuld met ontbrekende sound_level en ch_max_water sleutels

## v0.7.9 — 2026-05-17

Twee tabellen in één > scalar vereisen een dubbele lege regel als
paragraafbreuk; opgelost door alles in één tabel te zetten.
Actieve bron gemarkeerd met ◀ in plaats van een aparte header.

## v0.7.8 — 2026-05-17

Voeg leesbare labels toe aan strings.json en nl.json voor alle vijf
ch_max_water config-velden (ontbraken volledig, HA toonde ruwe sleutels):
- ch_max_water_enabled  → Aanvoertemperatuur bijsturing inschakelen
- ch_max_water_entity   → Quatt max. aanvoertemperatuur entiteit
- ch_max_water_source   → Stuuradvies bron (stooklijn of MPC)
- ch_max_water_hysteresis → Minimale wijziging voor schrijfactie (°C)
- ch_max_water_interval → Schrijfinterval (minuten)

## v0.7.7 — 2026-05-17

- Revert: automatische MPC→stooklijn fallback verwijderd; de gebruiker
  kiest bewust een bron in de config flow en die wordt gerespecteerd
- Dashboard: toont MPC- en stooklijn-advies naast elkaar; de geconfigureerde
  bron is vetgedrukt zodat duidelijk is waarop gestuurd wordt

## v0.7.6 — 2026-05-17

- chMaxWater: automatische fallback van MPC naar stooklijn als MPC-sensor
  niet beschikbaar is (unknown/unavailable)
- active_source bijgehouden en beschikbaar als sensor-attribuut
- Dashboard toont nu beide adviezen (MPC + stooklijn), actieve bron,
  en "(fallback)" melding als stooklijn ingesprongen is voor MPC

## v0.7.5 — 2026-05-17

- sensor.quatt_warmteanalyse_max_aanvoertemperatuur_instelling krijgt
  attribuut interval_minutes (het geconfigureerde schrijfinterval)
- Dashboard toont nu het werkelijke interval i.p.v. hardcoded "30 min"

## v0.7.4 — 2026-05-17

- Verwijder stroke.dashArray en curve:stepline uit apex_config (veroorzaakten
  configuration error in apexcharts-card 2.2.3)
- Fix markdown tabel: lege regels tussen elke rij zodat > scalar newlines
  bewaart (zonder lege regels vouwt YAML alles samen naar één regel)
- Voeg uitleg toe voor nieuwe gebruikers wat de bijsturing doet

## v0.7.3 — 2026-05-17

stroke_dasharray is geen geldige series-property in apexcharts-card 2.x;
vervangen door apex_config.stroke.dashArray array op chart-niveau.

## v0.7.2 — 2026-05-16

- Nieuw grafiek in Geluid-tabblad: thermostaat setpoint vs chMaxWater
  limiet vs werkelijke aanvoer vs stooklijn advies (48u)
- Nieuwe statuskaart: huidige waarden + netto temperatuurverlaging

## v0.7.1 — 2026-05-16

- DEFAULT_CH_MAX_WATER_ENTITY bijgewerkt naar number.cic_max_water_temperature
  (Quatt 2.0 heeft de heatpump_ prefix verwijderd)
- Auto-detectie fallback: als geconfigureerde entity niet beschikbaar is,
  wordt automatisch de legacy naam (number.heatpump_cic_max_water_temperature)
  geprobeerd met een waarschuwing om de instelling aan te passen
- _clamp() en _write() ontvangen nu de resolved entity_id vanuit _async_tick

## v0.7.0b1 — 2026-05-16

- Nieuwe feature: periodieke bijsturing van chMaxWaterTemperatuur op basis van
  de huis-eigen stooklijn of het MPC-model. Instelbaar interval (default 30 min),
  hysteresis (default 1°C) en bronkeuze (stooklijn/mpc). Opt-in via opties.
- Compatibiliteit met Quatt integratie ≥2.0: get_insights → get_cic_insights
  met automatische fallback voor oudere installaties (≤1.0.2).
- Diagnostische sensor voor laatste geschreven max aanvoertemp + tijdstip.
- Test-stub uitgebreid met homeassistant.const (EntityCategory).

## v0.6.4 — 2026-05-08

De stookgrens en nominaal vermogen in de advieskaart gebruikten de minuut-regressie
(slope_api), die systematisch een te vlakke helling geeft doordat Quatt bij milde
temperaturen meer levert dan de huisvraag (door de stooklijn-instelling). Validatie
op echte data toonde aan dat geen enkele cutoff-variant dit corrigeert.

Switched naar slope_api_daily (daggemiddelde Quatt output), die over volledige dagen
middelt inclusief OFF-uren en daardoor convergeert naar de werkelijk geconfigureerde
stookgrens (~16°C i.p.v. ~44°C).

- _stooklijn_reliable: gebruikt balance_temp_api_daily + slope_api_daily
- _calc_vermogen: extrapolatie via slope_api_daily/intercept_api_daily
- _count_changes: vergelijkt balance_temp_api_daily vs optimaal
- Dashboard: label "Quatt stooklijn (gemeten)" → "Quatt stooklijn (daggemiddeld)"
- Tests bijgewerkt naar daily-velden

## v0.6.3 — 2026-04-22

Tweede criterium toegevoegd aan _stooklijn_reliable(): als |slope_api|
< 80% van |slope_optimal| (huis-warmteverlies) wordt de regressie als
onbetrouwbaar gemarkeerd, ongeacht het evenwichtspunt. Dit pakt de case
waarbij binning het evenwichtspunt net onder 20°C brengt maar de helling
nog steeds te vlak is door overheersende lente-data (~216 vs 284 W/°C).
De foutmelding beschrijft nu ook de reden (evenwichtspunt té hoog vs
helling te vlak).

## v0.6.2 — 2026-04-22

- switch.py: geluidsniveau-slider reset bij dag/nacht-overgang altijd
  beide selects (actief én inactief); periode-overgang detectie via
  _last_is_night zodat inactieve slider direct op max_dag/nacht-max
  wordt gezet zonder te wachten op MPC-actie
- stooklijn.py: warm-kant regressie binned per 1°C voor slope_api;
  voorheen overspoelden duizenden voorjaar-minuutpunten de tientallen
  KneeDataStore-winterpunten (1000:50 ratio), waardoor de helling
  instortte en balance_temp_api op >20°C uitkwam
- sensor.py: nominaal_vermogen_huidig telt niet mee als advies-afwijking
  en wordt als onbetrouwbaar gemarkeerd wanneer balance_temp_api >20°C;
  nieuw attribuut nominaal_vermogen_betrouwbaar
- dashboard: huidig vermogen doorgestreept weergegeven als onbetrouwbaar,
  duidelijke melding over ontbrekende koude meetdata

## v0.6.1 — 2026-04-18

- Knikpunt kan nu strikt alleen omlaag: freeze-clamp verplaatst naar
  calculate_stooklijn() zodat ook de warm-side regressie-split de frozen
  waarde gebruikt (was: alleen gerapporteerde waarde werd gecorrigeerd)
- KneeDataStore retentie verhoogd van 3 naar 100 jaar (data nooit weggooien)
- Nachtvenster geluidsbegrenzing nu instelbaar via config flow
  (standaard: 23:00–07:00, HA lokale tijd)

- docs: README bijgewerkt voor v0.6.0

## v0.6.0 — 2026-04-07

- Alleen een versieophoging.

## v0.5.15 — 2026-04-07

Voeg grid.padding.right toe aan grafieken zonder rechter y-as zodat de
x-assen van alle vier de 48-uurs grafieken op één lijn staan.

## v0.5.14 — 2026-04-06

- Fix: dag/nacht-select schrijft nu alleen naar de actieve periode;
  inactieve select wordt teruggezet naar geconfigureerd maximum zodat
  overgang schoon verloopt (dag-select stond 's ochtends op building87)
- Fix: geluidsniveausensor spiegelt nu current_level van de switch
  (periode-bewust) i.p.v. altijd de dag-select
- Fix: dashboardmelding toont nu het werkelijke effective_max i.p.v.
  hardcoded 'normal'
- Nieuw: reset vindt pas plaats na 10 minuten HP-inactiviteit (was
  direct bij eerste inactieve cyclus)
- Tests: 13 nieuwe tests voor switch-compensatielogica toegevoegd

## v0.5.13 — 2026-04-06

- MPC_SUPPLY_TEMP_COOL_MIN = 15.0°C toegevoegd als ondergrens voor koeling
- Early return 'geen warmtevraag → None' verwijderd uit QuattMpcSensor.native_value
- Sensor blijft nu numeriek (≥15°C) ook als er geen verwarmingsbehoefte is,
  waardoor de geluidsniveau-watchdog niet meer onterecht reset

## v0.5.12 — 2026-04-04

- Alleen een versieophoging.

## v0.5.11 — 2026-04-04

- Compensatie leest nachtvenster live uit Quatt-sensoren (sensor.cic_sound_night_time_*)
  i.p.v. hardcoded 23:00-07:00 (bij Mark: 19:00-07:00)
- Interne level geclampt bij dag/nacht-overgang — geen drift meer
- Reset naar effectief max voor huidige periode i.p.v. altijd 'normal'
- Step-up begrensd op dag/nacht-max (geen nutteloze stappen voorbij nacht-plafond)
- Nieuw dashboard-tabblad 'Geluid' met 5 grafieken (48u) voor analyse stookgedrag

- fix: verwijder dubbele geluidsniveau history-graph (24 uur)
- fix: verwijder retour uit aanvoertemp grafiek (flowmeter al aanwezig)
- fix: verwijder ongeldige span.end: now uit apexcharts-card grafieken
- feat: sound level compensatie dag/nacht-bewust + geluid-view dashboard
- feat: add sound level compensation with day/night max settings
- feat: add sound level compensation with day/night max settings

## v0.5.10 — 2026-04-01

- Aanvoertemp in forecast gebruikt nu max(t_return, t_indoor) zodat
  stilstaand koud water bij uitgeschakelde HP geen onrealistische 20°C geeft
- Forecast-temperaturen worden nu op tijdstip gematcht (hours-from-now)
  i.p.v. blind de eerste 6 entries te pakken; voorkomt dat nachttemperaturen
  overdag getoond worden wanneer de weather entity pas later begint

- Fix forecast: aanvoertemp corrigeren bij HP uit + temperaturen time-aligned ophalen

## v0.5.9 — 2026-04-01

Verwijder RestoreEntity — de opgeslagen 'off'-staat overschreef de nieuwe
standaard, waardoor de switch na elke herstart op Uit bleef staan.

## v0.5.8 — 2026-04-01

- Sensor en binary sensor stonden fout geregistreerd als switch.* entiteiten
- QuattSoundLevelSensor verplaatst naar sensor.py (sensor.quatt_warmteanalyse_geluidsniveau)
- QuattGasActiveSensor verplaatst naar nieuw binary_sensor.py (binary_sensor.quatt_warmteanalyse_gasketel_actief)
- Switch start voortaan automatisch aan wanneer sound_level_enabled is ingeschakeld

## v0.5.7 — 2026-04-01

- Nieuwe sensor: huidig geluidsniveau (building87/silent/library/normal)
- Nieuwe binary sensor: gasketel actief (>200 W)
- Beide worden door HA Recorder bijgehouden en zijn grafeerbaar
- Dashboard: history-graph kaart toegevoegd op MPC-tabblad
- Testconftest: stubs toegevoegd voor binary_sensor en restore_state

## v0.5.6 — 2026-03-31

Bij herladen van de integratie (bijv. na een update) probeerde de
cleanup code een startup-listener te annuleren die al afgevuurd was.
HA logde dan: "Unable to remove unknown job listener". De fix: de
listener registreert nu wanneer hij afgevuurd is, zodat cancel()
alleen aangeroepen wordt als het event nog niet plaatsgevonden heeft.

## v0.5.5 — 2026-03-31

De OTGW kamertemperatuur-override is volledig vervangen door directe
aansturing van select.cic_day_max_sound_level en
select.cic_night_max_sound_level. Het geluidsniveau bepaalt het maximale
compressorvermogen van de warmtepomp.

Logica (elke 5 min):
- Gas actief (boiler_heat_power > 200 W): één stap omhoog zodat de
  warmtepomp meer kan leveren en de gasketel minder hoeft bij te springen
- Aanvoertemp te hoog t.o.v. MPC-advies: één stap omlaag
- Aanvoertemp te laag t.o.v. MPC-advies: één stap omhoog
- Reset naar 'normal' bij uitschakelen of HP inactief

Niveauvolgorde: building87 → silent → library → normal

Bestaande gebruikers met OTGW geconfigureerd krijgen geen foutmeldingen:
de oude config key (otgw_enabled) wordt genegeerd, de nieuwe schakelaar
(sound_level_enabled) staat standaard uit.

## v0.5.4 — 2026-03-31

Alle sensor- en switch-properties lazen configuratiewaarden alleen uit
entry.data, waardoor wijzigingen via de opties-flow (opgeslagen in
entry.options) werden genegeerd en altijd de standaardwaarden werden
gebruikt. Fix: elke property mergt nu entry.data en entry.options,
conform het bestaande patroon in _indoor_temp_entity.

Tevens hardcoded strings "flow_entity" en "indoor_temp_entity" in
switch.py vervangen door de juiste constanten CONF_FLOW_ENTITY en
CONF_INDOOR_TEMP_ENTITY.

## v0.5.3 — 2026-03-26

Bij opstarten zijn sensorstates nog niet beschikbaar; dit is verwacht
gedrag. Warning → debug zodat het logboek schoon blijft.

## v0.5.2 — 2026-03-26

async_migrate_func is geen constructor-argument in deze HA-versie.
Gebruik _MigratingStore subclass met _async_migrate_func override.

## v0.5.1 — 2026-03-26

Voeg migratiefunctie toe aan ThermalModelStore zodat HA de storage-versie
correct kan ophogen (v1→v2). Zonder deze functie crashte de MPC-sensor bij
het opstarten met NotImplementedError.

## v0.5.0 — 2026-03-26

Het thermisch model (1R1C + RLS) gebruikte de PV-opbrengst (W) als
zonnewinst-input. Dit veroorzaakte collineariteit met buitentemperatuur
waardoor g_solar naar onzinnige waarden (>2.0) convergeerde.

Nu wordt Open-Meteo shortwave radiation (W/m²) gebruikt:
- g_solar = effectief raamoppervlak × SHGC (typisch 2-10 W/(W/m²))
- Geen afhankelijkheid meer van PV-sensor voor het RC-model
- Forecast solar code sterk vereenvoudigd (geen radiation_factor kalibratie)
- Model reset: storage version 1→2 (oude PV-schaal data onbruikbaar)

Overige wijzigingen:
- g_solar bounds: 0-1 → 0-20 W/(W/m²)
- Default g_solar: 0.30 → 5.0 W/(W/m²)
- Dashboard: bounds gecorrigeerd naar werkelijke code-waarden

## v0.4.11 — 2026-03-25

- Breakpoints tellen niet meer mee in aantal aanbevelingen — ze zijn
  informatief, niet vergelijkbaar met de huidige Quatt instelling
- "Instellingen optimaal" verschijnt nu als stookgrens en vermogen kloppen
- Verouderd foutbericht vervangen: "Vul de Quatt stooklijn in" →
  "Wacht tot de Quatt stooklijn is geschat uit recorder data"

## v0.4.10 — 2026-03-25

De vier invoervelden (stooklijn punt 1/2 temp+vermogen) zijn verwijderd.
De gemeten Quatt stooklijn (recorder-gebaseerd) vervangt de handmatige
instelling in de advies-sensor en batch forecast.

- config_flow: stooklijn-invoervelden verwijderd uit setup en opties
- coordinator: _calc_stooklijn_from_points en actual_stooklijn_* velden weg
- sensor: actual_stooklijn sensor verwijderd; vermogen-advies gebruikt
  nu slope_api/intercept_api; batch forecast fallback ook
- dashboard: "Geconfigureerde instelling" lijn verwijderd uit grafiek
- translations: velden verwijderd uit en/nl/de/fr

## v0.4.9 — 2026-03-25

Advies-sensor gebruikte balance_temp_api_daily (daggemiddelde schatting)
als referentie voor de huidige Quatt-instelling. Nu wordt balance_temp_api
gebruikt: het nulpunt van de recorder-gebaseerde stooklijn (minuutdata),
wat preciezer weergeeft wat de warmtepomp feitelijk doet.

- StooklijnResult: balance_temp_api veld toegevoegd (= -intercept/slope)
- Advies-sensor: stookgrens_huidig gebruikt nu balance_temp_api
- Dashboard: labels verhelderd naar "Quatt stooklijn (gemeten)" vs
  "Huis optimaal (lineair)"

## v0.4.8 — 2026-03-25

Het knikpunt (warmtepomp capaciteitslimiet) kan fysisch alleen naar
kouder verschuiven naarmate er meer koude-winterdata beschikbaar komt.
In het voorjaar veroorzaakte milde lente-data (3-8°C) een valse elbow
in de grid-search waardoor het knikpunt steeg van -1.8°C naar 3.5°C.

- KneeDataStore slaat nu best_knee_temp op (koudste ooit gezien)
- Coordinator bevriest het knikpunt als nieuwe detectie > best + 0.5°C
- Persistentie over HA-restarts via HA .storage JSON

## v0.4.7 — 2026-03-24

Bugfix: batch forecast toonde altijd 55°C (het maximum) als aanvoertemp
doordat warmtevraag in W direct als temperatuur werd gebruikt. Nu correct:
T_return + Q_net / (1.16 × flow), zelfde formule als de stooklijn advies sensor.

Dashboard: 6-uurs forecast tabel bouwt nu rijen op via Jinja2 namespace
string zodat er geen lege regels tussen tabelrijen staan. Headers en data
zijn nu correct uitgelijnd in de markdown tabel.

## v0.4.6 — 2026-03-24

Thermisch model card onderscheidt nu drie staten: (1) nog aan het leren
< 48 updates, (2) genoeg data maar parameters buiten fysisch bereik —
toont welke parameters out-of-range zijn en wat het verwachte bereik is,
(3) geconvergeerd — toont geleerde waarden.

## v0.4.5 — 2026-03-24

_params_sane() vergeleek numpy floats waardoor model_converged een
numpy.bool_ was in plaats van Python bool. Dit veroorzaakte 'State is
not JSON serializable' errors in de recorder en WebSocket API.

## v0.4.4 — 2026-03-24

- sensor.py + thermal_model.py: hp_needed omgezet van numpy.bool naar
  Python bool; voorkomt 'State is not JSON serializable' in recorder
- dashboard.yaml: solar_gain_w check verplaatst binnen Jinja2 namespace
  om 'UndefinedError: h is undefined' na for-loop te voorkomen

## v0.4.3 — 2026-03-24

Voegt q_hp_needed_w en hp_needed toe aan de batch forecast output,
zodat de 6-uurs forecast card ook werkt wanneer het RC model nog
niet geconvergeerd is (< 48 updates).

## v0.4.2 — 2026-03-22

- Fix RC model 0/48: prime bij startup + diagnostische logging

## v0.4.1 — 2026-03-22

MPC sensor leert nu automatisch de thermische eigenschappen van het huis:
- Warmteverliescoëfficiënt (U), thermische massa (C), zonnewinst-factor (g)
- RLS (Recursive Least Squares) update elk uur, convergeert in ~2 dagen
- Forward simulatie 6-uurs forecast met geleerde parameters
- Fallback naar batch warmteverliesmodel als model nog niet geconvergeerd
- Persistentie via HA .storage (overleeft herstarts)
- Dashboard MPC tab uitgebreid met thermisch model info en forecast tabel
- 26 nieuwe tests (RLS convergentie, RC model, simulate_6h)

- Verwijder ongebruikte CONF_QUATT_END_DATE import uit coordinator en config_flow

## v0.4.0 — 2026-03-22

- Alleen een versieophoging.

## v0.3.22 — 2026-03-22

4 tabs (Overzicht, Analyse, Advies, MPC) met gauge, tile cards,
apexcharts scatter plots en MPC fout-grafiek met nul-referentielijn.
Responsive layout: 2 kolommen desktop, 1 kolom mobiel.

- Nieuw dashboard: sections view met 4 tabs (Overzicht, Analyse, Advies, MPC)

## v0.3.21 — 2026-03-21

Options flow sloeg waarden op in entry.options maar las alleen uit
entry.data, waardoor ingevulde stooklijn-waarden (en alle andere
options) verloren gingen na opslaan. Nu worden data en options gemerged
en wordt de integratie herladen bij wijzigingen.

## v0.3.20 — 2026-03-21

- Alle config flow velden hebben nu duidelijke labels in 4 talen (nl/en/de/fr)
- Solar sensor beschrijving benadrukt dat elke sensor die Watt rapporteert
  gebruikt kan worden (SolarEdge, Enphase, Huawei, SMA, template)
- OTGW en MPC velden krijgen begrijpelijke labels in plaats van technische keys

## v0.3.19 — 2026-03-21

- MPC en stooklijn fout-sensoren geven None terug als flow < 30 L/h (HP uit),
  voorkomt misleidende oplopende foutwaarden bij stilstaand water
- Dashboard: advies samenvatting kaart toegevoegd op Quatt Advies tab die
  concreet opsomt welke aanpassingen aanbevolen worden

## v0.3.18 — 2026-03-21

- Dashboard referenties aangepast naar correcte entity_id (quatt_advies_parameters)
  voor compatibiliteit met bestaande installaties
- Stooklijn Optimaal vs Huidig chart gebruikt nu timestamp-truc zodat
  ApexCharts correct rendert (was: loading door directe temp waarden)
- Sensor naam terugzet naar "Quatt Advies Parameters" voor stabiele entity_id

## v0.3.17 — 2026-03-21

- Quatt Advies sensor hernoemd naar "Quatt Advies" (was "Quatt Advies Parameters")
  zodat entity_id overeenkomt met dashboard referenties
- Dashboard uitgebreid met Quatt Advies tab, OpenQuatt overzicht, en OTGW status

## v0.3.16 — 2026-03-21

Nieuwe features:
- Quatt advies sensor: toont welke parameters aan Quatt doorgeven (stookgrens, vermogen, stooklijn breakpoints)
- OTGW compensatie switch: actieve bijsturing via kamertemp-override (opt-in)
- OpenQuatt readiness: output sensoren met optimale stooklijn breakpoints en balanspunt
- README: voorspellingsmodellen sectie (lineair vs MPC vs XGBoost)

Code kwaliteit:
- analysis/utils.py: gedeelde robust_linear_fit(), calc_r2(), calc_heat_demand()
- helpers.py: gedeelde get_float_state(), get_device_info(), get_effective_flow()
- 30+ duplicaties verwijderd uit sensor.py, switch.py, text.py, heat_loss.py, stooklijn.py

## v0.3.15 — 2026-03-21

Nieuwe functie extract_knee_points_from_hourly() extraheert koude-uur-
punten uit df_hourly (Quatt API cache, tot 3 jaar). De coordinator vult
de KneeDataStore nu permanent bij met historische koude periodes die nooit
in het recorder-venster vielen (bijv. de vorst van dec 2025/jan 2026).
Hierdoor hoeft de knikpuntdetectie niet meer elke run opnieuw te leunen
op df_hourly als tijdelijke bron — de data zit na de eerste run permanent
in de store. De on-the-fly toevoeging van df_hourly in calculate_stooklijn
is verwijderd ten gunste van deze structurele oplossing.

## v0.3.14 — 2026-03-21

KneeDataStore bevat alleen koude dagen die binnen het 30-daagse recorder-
venster vielen tijdens vorige analyseruns. Koude periodes van voor de
installatie (bijv. dec 2025/jan 2026 tot -5.4°C) ontbraken daardoor.
Nu worden ook koude-uurpunten uit df_hourly (API-cache, 293 dagen) toegevoegd
aan de knikdetectie-dataset, zodat historische koude periodes alsnog
bijdragen aan het bepalen van het correcte knikpunt.

## v0.3.13 — 2026-03-21

Recorder-data voor knikpuntdetectie beperkt tot temp < 10°C (was: alle
temperaturen). Milde-weerpunten (>10°C) beinvloedden de grid-search zodat
het knikpunt in de lente naar +2.5°C schoof terwijl het fysiek rond -1.5°C
ligt. Beide datasets (recorder + KneeDataStore) zijn nu consistent gefilterd
op koude-weerpunten. Milde recorder-punten blijven beschikbaar voor de
helling-regressie (step 1b).

## v0.3.12 — 2026-03-21

- QuattInsightsCache retentie verhoogd van 1 naar 3 jaar (gelijkgesteld aan
  KneeDataStore) zodat uurdata van eerdere winters beschikbaar blijft voor
  de max-envelop analyse (Step 2)
- Dashboard databeschikbaarheidstabel: recorder-rij toont nu "Knikpunt &
  helling (actueel)" en knie-datastore "Knikpunt & helling (historisch)"
  zodat duidelijk is dat beide samen de knikpuntdetectie voeden en een
  dalend recorder-getal geen verslechtering betekent

## v0.3.11 — 2026-03-20

De forecast gebruikt nu de best beschikbare stooklijn als baseline:
1. Eerst de geanalyseerde optimale stooklijn (slope_optimal/intercept_optimal)
   — gecalibreerd op echte meetdata, meest nauwkeurig voor alle gebruikers
2. Fallback: de Quatt-app instelling (actual_stooklijn)
   — voor systemen waar de analyse nog niet gedraaid heeft

Dit maakt de MPC forecast betrouwbaar voor alle gebruikers, ook als de
Quatt API-config niet beschikbaar is of nog niet opgehaald is.

## v0.3.10 — 2026-03-20

Voorheen gebruikte de 6-uurs MPC forecast de huidige retourtemperatuur
(T_retour) als startpunt. Wanneer de warmtepomp uit staat is T_retour ~12°C,
waardoor alle forecast-uren op de minimumvloer (20°C) bleven hangen.

Nieuw: forecast berekent de aanvoertemperatuur direct uit de gecalibreerde
stooklijn (T_aanvoer = slope × T_buiten + intercept) en trekt de solar
correctie hiervan af. Dit geeft realistische voorspellingen ongeacht of de
warmtepomp op dit moment aan of uit staat.

## v0.3.9 — 2026-03-19

- MPC_SUPPLY_TEMP_MIN verlaagd van 25°C naar 20°C zodat advies bij mild weer
  niet onterecht wordt afgekapt (was oorzaak van constante 25°C output)
- Forecast-berekening in extra_state_attributes gebruikt nu ook nominaal debiet
  (800 L/h) als fallback wanneer HP uit staat, zodat forecast_6h waarden toont

## v0.3.8 — 2026-03-17

- Nominaal debiet (800 L/h) als fallback wanneer HP niet draait
- Dashboard layout verbeterd: entiteitgrid 5-kolomsindeling, markdown cards naast elkaar
- Shadow Validatie tab herschikt: Aanvoertemperatuur volledig breed, Fout + Buitentemp naast elkaar
- Fout-grafiek autoschaalt nu (vaste -5/+5 schaal verwijderd)

## v0.3.7 — 2026-03-16

- MPC shadow sensor volledig gedocumenteerd: werking, shadow mode, solar correctie
- Uitleg toegevoegd over vereiste weersvoorspeller (weather.home via Met.no)
- Sectie toegevoegd over aanpassen dashboard voor andere setups

## v0.3.6 — 2026-03-16

- Einddatum verwijderd: analyse loopt nu altijd tot date.today()
- Einddatum entity en config-flow veld verwijderd
- Dashboard: duplicate aanvoertemperatuur-grafieken verwijderd (staan al op Shadow Validatie tab)
- Dashboard: MPC en Aanbevolen Aanvoer entity cards verwijderd uit hoofdpagina
- README: sectie toegevoegd over aanpassen van dashboard voor andere setups

## v0.3.5 — 2026-03-16

- Twee nieuwe sensoren: stooklijn fout en MPC fout aanvoertemperatuur
  (advies − werkelijke aanvoer in °C, state_class measurement)
- Nieuw dashboard tabblad "Shadow Validatie" met fout-grafieken over 7 dagen
- DEFAULT_SUPPLY_TEMP_ENTITY toegevoegd aan const.py

## v0.3.4 — 2026-03-15

- MPC sensor haalt shortwave_radiation forecast op van Open-Meteo (gratis,
  geen API key, gebruikt lat/lon uit HA config) — geen handmatige configuratie nodig
- Dynamische kalibratie: radiation_factor berekend uit live solaredge ×
  SOLAR_TO_HEAT_FACTOR / shortwave_radiation[nu], zodat warmtewinst
  automatisch gekalibreerd is op het werkelijke huis
- Forecast uur 0: altijd live solaredge meting (meest nauwkeurig)
- Forecast uur 1–5: Open-Meteo shortwave_radiation × gecalibreerde factor;
  fallback naar condition-fractie als data ontbreekt
- Attributen per forecast-uur uitgebreid met condition, shortwave_wm2,
  radiation_factor en radiation_source voor transparantie
- CONDITION_SOLAR_FRACTION constante behouden als fallback proxy

- feat: MPC sensor toegevoegd aan dashboard

## v0.3.3 — 2026-03-15

- Nieuwe sensor: MPC Aanbevolen Aanvoertemperatuur (shadow mode)
  Berekent aanvoertemp op basis van heat loss coefficient + zonnewinst
  correction. Schrijft niks naar OTGW — puur voor validatie naast de
  bestaande stooklijn.
- Weersverwachting: hourly forecast via weather.get_forecasts, attribuut
  forecast_6h toont 6 uur vooruit met warmtevraag + aanvoertemp per uur.
- Zonnewinst: Q_zon = solaredge_ac_power × SOLAR_TO_HEAT_FACTOR (0.30),
  met fallback-commentaar naar toekomstige RC-regressie (solar_gain.py).
- Configureerbaar: solar_entity, weather_entity, indoor_temp_entity
  toegevoegd aan config flow opties-stap (met defaults en uitleg).
- 10 nieuwe tests voor _calc_mpc_supply_temp berekeningslogica.

## v0.3.2 — 2026-03-10

- Dagelijkse Quatt stooklijn regressie filtert nu ook de bovenkant af:
  dagen waarop de warmtevraag onder het minimale modulatievermogen (~2kW)
  valt worden uitgesloten. Op die dagen draait Quatt op minimumfrequentie
  en levert meer warmte dan gevraagd, waardoor de x-intercept eerder
  overschat werd.
- Regressie wordt nu berekend ná de optimale stooklijn (Step 3) zodat de
  bovengrens dynamisch bepaald kan worden op basis van het huis-warmteprofiel.
- Dashboard: stooklijn-advies werkt nu ook zonder handmatige Quatt-instelling;
  de geschatte stooklijn (slope/intercept) wordt gebruikt voor het concrete
  advies inclusief verspild vermogen in Watt.
- Dashboard: sensor-referentie gecorrigeerd (quatt_stooklijn_slope →
  quatt_warmteanalyse_slope).

## v0.3.1 — 2026-03-09

- dashboard.yaml gesynchroniseerd met dashboards/ (was achtergebleven):
  markers, stroke_width, lineaire regressie COP trendlijn, rows 5→6
- Entity grid columns: 3 (compromis desktop/mobiel)
Versienummering opgehoogd van 0.2.x naar 0.3.x.
- sensor.py: QuattSupplyTempSensor now returns None when flow_lph < MIN_FLOW_LPH (30 l/h)
  instead of <= 0, preventing extreme temperature spikes when the pump briefly
  reports near-zero flow during shutdown/startup transitions
- const.py: add MIN_FLOW_LPH = 30 constant
- dashboard.yaml: entity grid columns 4 → 2 for readable mobile layout

- fix: entity grid columns 2→3 (desktop/mobile compromis)
- fix: sync dashboards/quatt_stooklijn_dashboard.yaml — entity grid columns 4→2
- docs: voeg mini-graph-card toe aan README requirements

## v0.3.0 — 2026-03-08

- Alleen een versieophoging.

## v0.2.41 — 2026-03-09

- sensor.py: QuattSupplyTempSensor now returns None when flow_lph < MIN_FLOW_LPH (30 l/h)
  instead of <= 0, preventing extreme temperature spikes when the pump briefly
  reports near-zero flow during shutdown/startup transitions
- const.py: add MIN_FLOW_LPH = 30 constant
- dashboard.yaml: entity grid columns 4 → 2 for readable mobile layout

- docs: voeg mini-graph-card toe aan README requirements

## v0.2.40 — 2026-03-08

Vervang de "verbind alle punten" aanpak in de COP trendlijn door een
echte lineaire regressie berekend in de data_generator. De trendlijn
toont nu een rechte lijn door de scatter-wolk in plaats van een
zigzag die alle punten verbindt.

## v0.2.39 — 2026-03-08

apex_config.markers.size toegevoegd aan grafiek 1 (warmteprofiel) en grafiek 4
(COP): scatter-series krijgen size 4, lijn-series size 0. Zonder expliciete
marker-config toont ApexCharts standaard geen punten bij stroke_width: 0.

## v0.2.38 — 2026-03-08

chart_type: scatter verwijderd (ondersteunt geen type: line per series).
Scatter-series krijgen type: line + stroke_width: 0 (alleen punten),
lijn-series krijgen stroke_width: 2 (echte lijnen). Gebaseerd op v0.2.7 aanpak.

## v0.2.37 — 2026-03-08

chart_type: scatter hersteld op beide apexcharts-cards; type: scatter van
scatter-series verwijderd (niet ondersteund in versie 2.2.3).

## v0.2.36 — 2026-03-08

chart_type: scatter verwijderd van beide apexcharts-cards; scatter-series
krijgen nu expliciet type: scatter. Hierdoor renderen lijn-series (optimale
stooklijn, HP capaciteit, COP trendlijn) nu als echte lijnen i.p.v. losse punten.

## v0.2.35 — 2026-03-08

- Alleen een versieophoging.

## v0.2.34 — 2026-03-08

- Sectie 1: entity grid (12 cards, columns: full) + markdown/grafiek cards
- Sectie 2: alleen de 4 grafieken (thermisch profiel, aanvoertemp 14d, comfort, COP)
- Data Wissen knop verwijderd uit entity grid
- Databeschikbaarheid tabel: content: > met lege regels per rij (correct rendering)
- Stooklijn aanpassen / Warmtevraag / Wat betekenen in sectie 1

## v0.2.33 — 2026-03-08

- Twee losse entity grids (Grid 1: 6 kaarten, Grid 2: 7 kaarten) samengevoegd
  tot één type:grid met columns:4 en 13 kaarten in 4 rijen i.p.v. 5
- Analyseresultaten (COP, warmteverlies, knikpunt, etc.) eerst, daarna
  admin-kaarten (startdatum, einddatum, status, knoppen)

## v0.2.32 — 2026-03-08

- Fix Databeschikbaarheid markdown tabel: content: > → | zodat tabelrijen
  niet worden samengevoegd tot één lange regel
- Fix lege ruimte in sectie 1: kolommen verdubbeld (8→16, 16→32) zodat
  "Stooklijn aanpassen?" + history-graph de volledige rij vullen

## v0.2.31 — 2026-03-08

- Voeg "Databeschikbaarheid" card toe aan source dashboard (daggemiddeldes, uurwaarden, minuutwaarden, API-cache, knie-datastore)
- Fix kolombreedte "Wat betekenen" van 33→24 en "Warmtevraag" van 15→12
- Sync scatter filter grafiek 1: p.temp < Math.min(balanceTemp, 19)

## v0.2.30 — 2026-03-08

- dashboard: filter dagelijkse warmtevraag scatter op p.temp < Math.min(balanceTemp, 19) om randpunten bij ~20°C uit te sluiten

## v0.2.29 — 2026-03-07

- tooltip.x.formatter toegevoegd aan Grafiek 1 en 4: hover toont temperatuur (°C) i.p.v. datum
- Null terminator toegevoegd aan Optimale stooklijn, Quatt stooklijn (geschat),
  Geconfigureerde instelling en Gas trendlijn: voorkomt hover-marker artefacten
  buiten het bereik van de lijn-series

## v0.2.28 — 2026-03-07

Zelfde fix als v0.2.27 voor HP capaciteit: null-terminator toegevoegd
aan het einde van de COP trendlijn data_generator. Voorkomt dat
apexcharts de laatste COP-waarde (~5.4) toont als hover-marker op
t=20°C bij de rechterrand van grafiek 4.

## v0.2.27 — 2026-03-07

Grafiek 1 (Huis thermisch profiel):
- HP capaciteit (vorst): null-terminator toegevoegd aan einde data_generator
  zodat apexcharts geen hover-marker toont op t=20°C met y=6931W
- Dagelijkse warmtevraag: balanceTemp gecapt op 20 (Math.min) als veiligheid
  tegen opgeblazen balance_temp door outliers

Grafiek 4 (COP vs Buitentemperatuur):
- Dagelijkse COP + COP trendlijn: filter p.temp < 20 toegevoegd
  (was helemaal geen temperatuurfilter aanwezig)

Achtergrond: scatter_data bevat geen outliers (max 14.8°C, startdatum
2025-07-01 sluit test-runs al uit). De hover-dots bij t=20°C kwamen
van apexcharts die de laatste seriewaarde toont als marker op de
cursorpositie; de null-terminator voorkomt dit voor HP capaciteit.

## v0.2.26 — 2026-03-07

- maxT voor lijn-series verlaagd van 20 naar 19 zodat lijn-eindpunten
  niet meer als losse dot op de x-as rechterrand (20°C) verschijnen
- Geconfigureerde instelling loop ook afgekapt op 19°C
- Scatter filter gewijzigd van <= naar < balanceTemp

## v0.2.25 — 2026-03-07

- Scatter data in Grafiek 1 (warmtevraag + gas) gefilterd op balance_temp/balance_point
  zodat warme-dag uitschieters boven de balanstemperatuur niet worden getoond
- Fallback van 20°C als balance_temp nog niet beschikbaar is
- pyyaml en voluptuous toegevoegd aan requirements_test.txt (CI fix)

## v0.2.24 — 2026-03-07

In apexcharts-card v2.2.3 is entity in data_generator een array van
historische states, niet het huidige entity object. entity.attributes
is dus undefined -> TypeError -> fallback op timestamps als x-as.
Fix: gebruik hass.states['entity_id'].attributes overal.

Ook: quatt_stooklijn_slope entity gecorrigeerd naar werkelijke naam
sensor.quatt_warmteanalyse_quatt_warmteanalyse_slope.

## v0.2.23 — 2026-03-07

type: scatter is niet geldig op series-niveau in apexcharts-card v2.2.3.
Verwijderd — scatter series erven chart_type: scatter van de kaart.

## v0.2.22 — 2026-03-07

plotly-graph fn: ondersteunt geen vrije x-as (forceert tijdstempels).
Beide scatter grafieken vervangen door apexcharts-card met data_generator,
wat wel custom x-waarden (buitentemperatuur) ondersteunt.

## v0.2.21 — 2026-03-07

meta is undefined in plotly-graph fn: zonder meta: config, waardoor
meta.attributes een TypeError gooide en de grafieken timestamps toonden.
Vervang door hass.states['entity_id'].attributes. Zet hours_to_show: 0
om onnodige history fetches te vermijden.

## v0.2.20 — 2026-03-07

Use getattr() instead of .get() when accessing the LovelaceData dataclass
from hass.data["lovelace"] — modern HA uses a dataclass, not a plain dict.

## v0.2.19 — 2026-03-07

- Dashboard entity IDs gemigreerd van quatt_stooklijn_* naar quatt_warmteanalyse_*
- Automatische entity migratie bij upgrade (geen handmatige actie nodig)
- Dashboard wordt automatisch aangemaakt bij eerste installatie via lovelace API
- dashboard.yaml gebundeld in integratiepakket
- verify_ha_setup.py: HA-sensor validatiescript toegevoegd

- Dashboard: voeg xaxis.type: linear toe aan Plotly scatter grafieken
- Dashboard: grafiek 2 en 3 naar mini-graph-card (eenvoudiger en stabiel)
- Dashboard: grafiek 1 en 4 naar custom:plotly-graph (scatter via fn/meta)
- Dashboard: fix y-as decimalen via labels.formatter in alle 4 grafieken
- Dashboard: gebruik Date.now() mapping voor scatter grafieken (grafiek 1 en 4)

## v0.2.18 — 2026-03-06

- Fix: TypeError len(None) in geschatte COP sensor bij lege cop_scatter_data

## v0.2.17 — 2026-03-06

- Alleen een versieophoging.

## v0.2.16 — 2026-03-06

- Voeg geschatte actuele COP sensor toe en slope-ratio analyse

## v0.2.15 — 2026-03-06

- Fix stooklijn grafieken: gebruik dagelijkse regressie en verwijder misleidende lijn

## v0.2.14 — 2026-03-06

Voegt balance_temp_api_daily toe: regressie op dagelijkse totalHeatPerHour
voor temp >= knikpunt, vergelijkbaar met de oorspronkelijke notebook.
Geeft een realistischere balanstemperatuur (~18°C) dan de minuut-gebaseerde
slope_api (~26°C). Gebruikt als fallback in het stooklijn-advies dashboard.

- Dashboard: aanvoer/setpoint samen met metrics in 3-koloms grid
- Dashboard: verwijder onbetrouwbare slope_api fallback in stooklijn-advies
- Dashboard: zet stooklijn-advies naast aanvoertemperatuur-grafiek
- Dashboard: gebruik geschatte stooklijn als fallback voor stooklijn-advies

## v0.2.13 — 2026-03-06

- Dashboard: vervang dubbele tabel door concreet stooklijn-advies met effect-uitleg
- Dashboard: fix stooklijn-aanbeveling gebruikt nu heat loss regressie ipv slope_api
- Dashboard: voeg werkelijke aanvoertemperatuur (flowmeter) toe aan history graph

## v0.2.12 — 2026-03-06

- Dashboard: verplaats 'Stooklijn aanpassen?' card naar boven de grafieken
- Fix: stroke_dasharray verplaatst naar apex_config.stroke.dashArray

## v0.2.11 — 2026-03-06

- cache.py: QuattInsightsCache.async_cleanup() aangeroepen in async_load()
  zodat de insights-cache niet onbeperkt groeit (was nooit aangeroepen)
- sensor.py: knee_temperature toegevoegd als attribuut aan
  freezing_performance_slope sensor
- dashboard grafiek 3: blauwe capaciteitslijn stopt nu bij kniepunt i.p.v.
  +5°C (extrapolatie buiten datumbereik); rode lijn aangepast van
  instantane slope_api naar slope_optimal (regressie door dagpunten);
  gele Quatt stooklijn (geschat) toegevoegd als vierde serie
- dashboard grafiek 2: paarse stippellijn 'Aanbevolen instelling' toegevoegd
  (zelfde helling als geschatte stooklijn, balans op huisbalanstemperatuur)
- dashboard: markdown-kaart 'Stooklijn aanpassen?' met concrete config-punten
  en automatische check op basis van verschil in balanstemperatuur

- Test: vastleg dat zomerdagen niet in warmteverlies-scatter verschijnen

## v0.2.10 — 2026-03-06

Fix: warmteverlies-scatter toonde zomerdagen (0 W bij hoge temperaturen)
omdat scatter_data werd gebouwd vanuit alle geldige datapunten (plot_data).
Nu wordt heating_data gebruikt, consistent met de regressie (MIN_HEATING_WATTS).

## v0.2.9 — 2026-03-06

- Fix: stooklijn (geschat) stortte in bij mild weer doordat de 30-daagse
  recorder-window geen koude data meer bevatte. Koude punten uit de
  KneeDataStore worden nu ook gebruikt als anker voor de warm-side regressie.
- Fix: outlier-removal (2-pass z-score) toegevoegd aan stap 1b, net zoals
  stap 3; voorkomt scheve regressie door sporadische defrost-bleed-through.
- Fix: gas.py gebruikte hardcoded UTC voor datum-parsing; nu wordt de
  geconfigureerde HA-tijdzone gebruikt.

## v0.2.8 — 2026-03-02

Wijzigingen sinds v0.2.7:
- Constanten geconsolideerd: stooklijn.py en heat_loss.py importeren nu
  MIN_POWER_FILTER, BIN_SIZE, KEEP_THRESHOLD, DAYS_HISTORY, MIN_HEATING_WATTS
  en OUTLIER_STD_THRESHOLD vanuit const.py; lokale duplicaten verwijderd
- DAYS_HISTORY gecorrigeerd van 10 naar 30 in const.py
- Eerste-run bescherming: lege cache begrenst API-aanroepen tot API_FETCH_DAYS
  om honderden aanroepen bij eerste installatie te voorkomen
- Dubbele _calc_stooklijn_from_points()-aanroep in coordinator.py opgelost
- Twee-staps uitbijterverwijdering toegevoegd aan optimale stooklijn regressie
  (stap 3 in stooklijn.py, consistent met heat_loss.py)
- Merkiconen toegevoegd voor HA 2026.3 brands proxy API
- Luisteraar race-conditie bij herladen na opstart opgelost

- Refactor: consolideer constanten en verbeter robuustheid
- Add brand icons for HA 2026.3 brands proxy API
- Fix scatter_data: toon alle geldige punten ipv alleen regressie-inliers
- Fix test collection door homeassistant.helpers.event stub toe te voegen
- Fix listener race condition bij reload na startup

## v0.2.7 — 2026-02-22

- Verwijder outliers uit warmteverlies regressie
- Fix dashboard: correct entity_id voor aanvoertemperatuur sensor

## v0.2.6 — 2026-02-22

Voeg live sensor toe die continu de aanbevolen aanvoertemperatuur
berekent op basis van actuele buitentemperatuur, debiet en retourtemp.
Formule: T_aanvoer = T_retour + warmtevraag / (1.16 × debiet_lph)

- Nieuwe sensor: quatt_stooklijn_recommended_supply_temp
- Configureerbare debiet- en retourtemperatuur-entiteiten
- Dashboard: aanbevolen vs Quatt setpoint (entity cards + history graph)

## v0.2.5 — 2026-02-22

Voegt een rolling 3-jaar datastore toe (quatt_stooklijn_knee_data) die
gefilterde uurgemiddelden van recorder-data per dag opslaat. Bij elke
analyse worden historische koude-weerpunten samengevoegd met het huidige
30-dagenvenster, waardoor knikpuntdetectie ook bij milde periodes
voldoende koude-data heeft. Opslag: ~18 KB/jaar, max ~54 KB na 3 jaar.

- cache.py: nieuwe KneeDataStore klasse met async load/save/cleanup
- stooklijn.py: extract_knee_points_from_recorder() helper + df_knee_history
  parameter in calculate_stooklijn()
- coordinator.py: store laden, nieuwe dagen opslaan, history doorgeven
- README.md: hybrid data approach, knee detection en troubleshooting bijgewerkt

## v0.2.4 — 2026-02-21

scipy wordt niet meer gebruikt na vervanging van curve_fit door grid search.

- Verbeter knikpuntdetectie: grid search + recorder als primaire bron
- Add credits to Rickvdt in README
- Add GitHub Actions and fix test stubs

## v0.2.3 — 2026-02-19

- Add Dutch, German, and French translations
- Fix codeowners to @Appesteijn

## v0.2.2 — 2026-02-17

- Fix heat loss trendlines using actual regression values
- Update README with stooklijn estimation from recorder data

## v0.2.1 — 2026-02-17

- Increase recorder history for stooklijn estimation from 10 to 30 days

## v0.2.0 — 2026-02-17

- Use HA recorder minute-level data for Quatt stooklijn estimation
- Reduce chart x-axis range from -10..25°C to -10..20°C

## v0.1.0 — 2026-02-17

- Cap stooklijn lines at their zero-crossing temperature
- Limit stooklijn lines to scatter data temperature range
- Update README with hybrid data approach and auto-startup
- Filter scatter data to heating days only (>= 200W)
- Fix FutureWarning: use float for totalBoilerGas default
- Use cached hourly data beyond the 30-day API window
- Calculate COP from energy totals instead of recorder COP sensor
- Filter out non-heating days from COP and stooklijn calculations
- Use recorder statistics for historical data, API for recent 30 days
- Auto-run analysis on HA startup to populate dashboards
- Add intelligent caching and improved knee detection
- Add COP interpolation and electricity consumption to temperature table
- Format last analysis date as yyyy-mm-dd
- Add icon to README

## v0.0.6 — 2026-02-15

- Add integration icon (256px and 512px @2x)
- Fix gas heat loss by fetching temperature from recorder
- Rename to Quatt Warmteanalyse, add test suite, fix concat warning

## v0.0.5 — 2026-02-14

Eerste release als Home Assistant custom integration (HACS).
