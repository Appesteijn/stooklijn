"""Constants for the Quatt Stooklijn integration."""

from datetime import timedelta

DOMAIN = "quatt_stooklijn"

# Dispatcher-signaal waarmee de geluidsniveau-switch zijn actieve niveau
# doorgeeft aan de spiegelsensor. Format-argument: entry_id.
SIGNAL_SOUND_LEVEL = f"{DOMAIN}_sound_level_{{}}"

# Config keys
CONF_QUATT_START_DATE = "quatt_start_date"
CONF_QUATT_END_DATE = "quatt_end_date"
CONF_TEMP_ENTITIES = "temp_entities"
CONF_POWER_ENTITY = "power_entity"
CONF_GAS_ENABLED = "gas_enabled"
CONF_GAS_ENTITY = "gas_entity"
CONF_GAS_START_DATE = "gas_start_date"
CONF_GAS_END_DATE = "gas_end_date"
CONF_GAS_CALORIFIC_VALUE = "gas_calorific_value"
CONF_BOILER_EFFICIENCY = "boiler_efficiency"
CONF_HOT_WATER_TEMP_THRESHOLD = "hot_water_temp_threshold"

# Default values
DEFAULT_GAS_CALORIFIC_VALUE = 9.77  # kWh/m³ (Dutch gas)
DEFAULT_BOILER_EFFICIENCY = 0.90  # 90%
DEFAULT_HOT_WATER_TEMP_THRESHOLD = 18.0  # °C

# Supply temperature sensor config
CONF_FLOW_ENTITY = "flow_entity"
CONF_RETURN_TEMP_ENTITY = "return_temp_entity"
CONF_SUPPLY_TEMP_ENTITY = "supply_temp_entity"

# NB: hier staan bewust géén standaard entity-IDs meer. De Quatt-integratie
# gebruikt per installatie een andere naamgeving (zie de v2→v3 device-migratie,
# uitgelegd in discovery.py), dus een vaste default werkt maar voor een deel van
# de gebruikers. De entity-ID wordt bepaald door discovery.async_resolve_entity();
# terugvalnamen staan in discovery.FALLBACK_ENTITIES — één bron van waarheid.
MIN_FLOW_LPH = 30   # l/h — below this the pump is not actively circulating
# l/h — terugval als de pomp stilstaat, voor de theoretische aanvoertemperatuur.
#
# 800 is geen aanname over dit huis: een standaard Quatt-installatie draait daar
# altijd op. Alleen met OpenQuatt is het debiet zelf instelbaar, en dan wijkt de
# werkelijke waarde af — maar die wordt gewoon gemeten zodra de pomp loopt, en
# deze constante geldt uitsluitend voor de momenten dat hij stilstaat.
NOMINAL_FLOW_LPH = 800
# Tijdconstante van het gladgestreken debiet waarmee de aanvoeradviezen rekenen.
# Bij het opstarten loopt het debiet een paar minuten op vanaf ~200 l/h; de
# adviezen delen de warmtevraag door het debiet, dus rekenen met dat momentane
# getal gaf pieken tot 46 °C. Nagespeeld op 14 dagen (nov 2026): elke
# debietcorrectie haalt die pieken weg zonder dat de nauwkeurigheid verandert.
FLOW_SMOOTHING_TAU_MIN = 30.0
# Opstarten na stilstand (FlowSmoother.warming_up). Na een start komt eerst het
# water terug dat in de leidingen stilstond, en dan rekent retour + vraag /
# (1,16 · debiet) een aanvoer die de pomp binnen een kwartier al voorbij is.
# Tweakers 06-12-2026 (Duo, radiatoren): vier keer schreef de max-water-bijsturing
# vlak na een start 25–30 °C, tegen 34–38 °C de rondes ervoor en erna; om 23:36
# (retour 17,7, advies 22,6) stopte de pomp na één monster weer. De retour trok
# daar in 60–90 minuten bij. Zo lang rekent het advies met het hoogste van de
# retour en het afgiftemodel.
STARTUP_WARMUP_MIN = 90.0
# Retour vasthouden rond een ontdooiing (ReturnHold). Bij het ontdooien haalt de
# warmtepomp warmte uit het water; dat koude water komt een paar minuten later
# als retour terug, en het advies (retour + vraag / (1,16 · debiet)) zakte even
# hard mee, terwijl het huis niets anders nodig had. Gemeten op het testhuis
# (duo, OpenQuatt, 17–24 nov 2026, 128 ontdooiingen): de retour bereikt zijn
# dieptepunt ~3 min na het einde van de ontdooiing, 2,4 K onder de waarde
# ervoor (mediaan).
#
# Herkend aan het thermisch vermogen: onder deze grens draait de warmtepomp
# omgekeerd. Op het testhuis ving −1000 W alle 128 ontdooiingen en gaf het geen
# enkele valse melding; −500 W gaf er twee, −100 W dertig (stilstand en
# opstarten). Daarnaast tellen de ontdooivlaggen van Quatt en OpenQuatt.
DEFROST_POWER_W = -1000.0
# De vastgehouden retour is de hoogste van zoveel minuten vóór de ontdooiing:
# het vermogen gaat pas onder de grens als de retour al begint te zakken.
DEFROST_LOOKBACK_MIN = 10.0
# Losgelaten zodra de retour weer zo dicht bij de vastgehouden waarde zit, of
# zoveel minuten na de laatste ontdooiing, of na de absolute grens. Die laatste
# voor een duo dat om beurten ontdooit: dan herstelt de retour soms een uur
# lang niet helemaal, en een waarde van een uur oud zegt niets meer.
DEFROST_RECOVERED_K = 0.2
# Herstel telt pas zoveel minuten na de ontdooiing: zo lang duurt het voor het
# afgekoelde water als retour terugkomt (testhuis: dieptepunt ~3 min na het einde).
DEFROST_TRANSIT_MIN = 5.0
DEFROST_HOLD_AFTER_MIN = 30.0
DEFROST_HOLD_MAX_MIN = 90.0
# W — hieronder levert de installatie geen warmte aan het huis. Debiet alleen is
# geen bewijs van stoken: buiten het seizoen circuleert de pomp zonder productie,
# en een advies daartegen afzetten levert een fout die nergens over gaat.
# Zelfde grens als _GAS_THRESHOLD_W en MIN_HEATING_WATTS.
MIN_HEAT_OUTPUT_W = 200

# Recorder statistics sensors (derived from Quatt integration)
CONF_POWER_INPUT_ENTITY = "power_input_entity"
CONF_BOILER_HEAT_ENTITY = "boiler_heat_entity"

# Energietellers (kWh) voor een warmtepomp zonder vermogenssensor. Alleen voor de
# analyse, en alleen waar geen vermogen gemeten is; zie analysis/energy_counter.py.
CONF_HEAT_ENERGY_ENTITY = "heat_energy_entity"
CONF_ELECTRIC_ENERGY_ENTITY = "electric_energy_entity"

# De overige gespiegelde metingen. Elke rol uit sources.MIRROR_SPECS hoort een
# eigen sleutel te hebben: zonder sleutel kan de gebruiker de bron niet kiezen
# en wint de detectievolgorde (Quatt vóór OpenQuatt) altijd stilzwijgend.
# sources.ROLE_CONF_KEYS legt die koppeling vast en wordt in de tests bewaakt.
CONF_CONTROL_SETPOINT_ENTITY = "control_setpoint_entity"
CONF_ROOM_SETPOINT_ENTITY = "room_setpoint_entity"
CONF_COP_ENTITY = "cop_entity"
CONF_COMPRESSOR_ENTITY = "compressor_entity"
CONF_COMPRESSOR_2_ENTITY = "compressor_2_entity"

# How many days of detailed hourly data to fetch from Quatt API
API_FETCH_DAYS = 30

# Of de Quatt cloud-API überhaupt bevraagd wordt.
#
# Uit betekent níet dat de opgebouwde historie verdwijnt: de insights-cache
# blijft gelezen worden (retentie is 100 jaar, zie cache.py) en levert de oude
# dagen gewoon aan. Alleen nieuwe dagen en uren komen dan uit de recorder in plaats van
# uit de cloud — die tak berekent dezelfde kolommen zelf, COP incluis.
# Standaard aan, zodat bestaande installaties niets merken.
CONF_QUATT_CLOUD_ENABLED = "quatt_cloud_enabled"
DEFAULT_QUATT_CLOUD_ENABLED = True

# Analysis parameters
MIN_POWER_FILTER = 2500  # W - minimum power to consider heat pump active
OUTLIER_STD_THRESHOLD = 2.5  # Z-score threshold for outlier removal
BIN_SIZE = 0.5  # °C - temperature bin width
KEEP_THRESHOLD = 0.90  # Keep values >= 90% of max in each bin
DAYS_HISTORY = 30  # Days of live history for stooklijn analysis
# Eenheden waarin de langetermijnstatistiek wordt opgevraagd. Met ``units=None``
# komt een waarde binnen in de eenheid waarin HA hem ooit opsloeg, en een
# temperatuursensor die in °F is aangemaakt (Hue, GitHub #3) blijft dan °F.
# Alleen temperatuur: vermogen en gas rekenen elk met hun eigen omrekening.
# Recorderstatistieken in de eenheden waarin de integratie rekent: een
# vermogenssensor in kW komt zo als W binnen (stap 1 generieke warmtepomp).
STATS_UNITS = {"temperature": "°C", "power": "W"}

MIN_HEATING_WATTS = 200  # Minimum W/h to count as a heating day
MIN_MODULATION_WATTS = 2000  # W - minimum Quatt output at lowest compressor step (30Hz, v1.5)
# Instelbaar voor een andere warmtepomp dan een Quatt (stap 1 generiek).
CONF_MIN_MODULATION = "min_modulation_w"
MIN_MODULATION_MIN = 200
MIN_MODULATION_MAX = 10000

# Service names
SERVICE_RUN_ANALYSIS = "run_analysis"
SERVICE_CLEAR_DATA = "clear_data"
SERVICE_UPDATE_DASHBOARD = "update_dashboard"

# Gemarkeerde wijzigingsdatum voor de rendementsmaat (YYYY-MM-DD, leeg = uit).
#
# Zonder markering schuift de grens tussen norm en beoordeling mee met het
# venster: de laatste 30 stookdagen dragen de norm niet. Dat houdt de maat
# eerlijk, maar het beantwoordt niet de vraag "heeft die ene aanpassing van
# 3 februari geholpen". Zet hier die datum, en de norm wordt bevroren op alles
# ervóór terwijl alle dagen erna eraan getoetst worden.
CONF_PERFORMANCE_BASELINE_DATE = "performance_baseline_date"

# Herpogingen voor de weersverwachting direct na het opstarten (seconden).
#
# De eerste poging valt in async_added_to_hass, en op dat moment is de
# weather-integratie er soms nog niet. Zonder herpoging blijft de forecast dan
# tot de volgende uurlijkse tik leeg, en draait de MPC-tabel een uur lang op de
# huidige buitentemperatuur voor elk uur — zichtbaar als 'condition: current'.
FORECAST_RETRY_DELAYS = (30, 120, 300)

# MPC / shadow-mode forecast sensor
#
# Er stond hier ook een ``CONF_SOLAR_ENTITY`` voor een PV-sensor. Die is
# vervallen: de zonneterm van het RC-model komt uit de shortwave_radiation van
# Open-Meteo (W/m², een fysische maat), niet uit paneelopbrengst. Wat er nog aan
# hing was een ongebruikte lokale variabele, een attribuut dat niemand las, en
# een state-listener die de hele twaalfuurstabel opnieuw liet renderen bij elke
# tik van een omvormer. De configsleutel mag in bestaande entries blijven staan;
# hij wordt genegeerd.
CONF_WEATHER_ENTITY = "weather_entity"

# Kamertemperatuur: voor de kamercorrectie van het advies en de huismodellen.
# Bij voorkeur de thermostaat (het setpoint hoort daarbij), en nooit een sensor
# waar de zon op valt: die meet zichzelf. Tot 27-11-2026 stond hier het
# omgekeerde ("dicht bij een groot zuidraam"); gemeten op het testhuis gaf zon
# op de thermostaat pieken tot 2,3 K en een te grote geleerde zonnewinst.
CONF_INDOOR_TEMP_ENTITY = "indoor_temp_entity"
# Extra temperatuursensoren in de kamer van de thermostaat. Ze begrenzen de
# thermostaat alleen naar beneden (zon op de thermostaat), zie
# KAMERSENSOREN_PLAN.md en analysis/room_reference.py.
CONF_INDOOR_TEMP_REFERENCES = "indoor_temp_reference_entities"
ROOM_REFERENCE_STORAGE_KEY = f"{DOMAIN}.room_reference"

DEFAULT_WEATHER_ENTITY = "weather.home"


# Kamerdoel waar het MPC-advies op rekent.
#
# De thermostaat weet dit zelf — ``ROLE_ROOM_SETPOINT`` wordt al gedetecteerd en
# gespiegeld — dus die is de bron. Deze constante is uitsluitend de terugval voor
# installaties waar die sensor er niet is: een thermostaat die niet via OpenTherm
# aan de CiC hangt levert hem niet, en bij een herstart van de bron staat hij
# tijdelijk op ``unavailable``.
#
# Stond tot v0.10.1 als kale 20.0 in drie berekeningen plus de default van
# ``simulate_forward``. Dat is precies de waarde van dit huis, en daarmee een
# stelselmatige fout voor iedereen die anders stookt: wie op 21,5 °C zit kreeg
# een advies dat 1,5 K te weinig vroeg, elk uur van de dag.
#
# Instelbaar via ``CONF_ROOM_SETPOINT_FALLBACK``. Een vaste terugval zou dezelfde
# aanname zijn, alleen een laag dieper: precies de gebruiker zónder
# OpenTherm-thermostaat — die de sensor dus nooit krijgt — zou er permanent aan
# vastzitten. Deze constante is daarmee alleen nog de waarde waarop het veld
# begint, niet de waarde waar iemand mee moet leven.
CONF_ROOM_SETPOINT_FALLBACK = "room_setpoint_fallback"

# Stookgrens en nominaal vermogen zoals de installateur ze in de CiC zette. De
# CiC geeft ze niet door aan HA en de Quatt-app toont ze niet, dus alleen de
# gebruiker kan ze invullen (navragen bij installateur of Quatt-support). Leeg =
# onbekend. Bij OpenQuatt wordt de stookgrens zelf uitgelezen en gaat die voor.
CONF_CIC_ZERO_POWER_TEMP = "cic_zero_power_temp"   # °C
CONF_CIC_RATED_POWER = "cic_rated_power"           # W bij -10 °C
CIC_ZERO_POWER_TEMP_MIN = 5.0
CIC_ZERO_POWER_TEMP_MAX = 25.0
CIC_RATED_POWER_MIN = 1000
CIC_RATED_POWER_MAX = 30000
DEFAULT_ROOM_SETPOINT = 20.0  # °C

# Geldigheidsband voor een gelezen setpoint. Gelijk aan het bereik dat de
# OpenTherm-specificatie voor een kamersetpoint toestaat, dus een echte
# handmatige boost valt er nog binnen; wat erbuiten valt is een meetfout of een
# sensor die iets anders publiceert dan een kamerdoel, en daar mag het advies
# niet op gaan rekenen.
ROOM_SETPOINT_MIN = 5.0   # °C
ROOM_SETPOINT_MAX = 30.0  # °C

# Veiligheidsgrenzen aanvoertemperatuur MPC-sensor
MPC_SUPPLY_TEMP_MIN = 20.0       # °C — warmtepompen werken niet effectief onder 20°C aanvoer
MPC_SUPPLY_TEMP_COOL_MIN = 15.0  # °C — ondergrens voor koeling (LTV convectoren ~15°C)
MPC_SUPPLY_TEMP_MAX = 55.0       # °C

# Hoe hard het aanvoeradvies een kamertekort inhaalt, als veelvoud van het
# warmteverlies: P_inhaal = MPC_CATCHUP_FACTOR · U · (setpoint − kamer).
#
# Tot v0.10.6 stond hier impliciet C · tekort: het 1R1C wilde een tekort binnen
# één uur inhalen. Bij een huis met C ≈ 10.600 Wh/K is dat ~3 kW voor 0,3 K
# tekort, en bij een zware vloer een veelvoud — het advies schoot dan meerdere
# graden omhoog voor een tekort dat geen haast heeft. Uitgedrukt in U valt C
# eruit, en daarmee ook de parameter die het online model het slechtst kent.
#
# Waarom 10: nagerekend op 10 dagen stookdata (8–18 nov 2026, radiatoren) tegen
# de werkelijke aanvoer. N=10 gaf de kleinste afwijking (gem. −0,03 K, MAE 0,31)
# en was gelijk over nacht, avond en zonuren; N=5 lag 0,16 K te laag, N=20
# 0,26 K te hoog. Een tekort van 0,3 K vraagt zo 3·U extra, bij dat huis ~850 W.
# Nog niet getoetst op een zware vloer.
MPC_CATCHUP_FACTOR = 10.0

# Correctie op het balanspunt tegen een blijvend tekort (BalanceBias). De
# inhaalterm kijkt alleen naar het tekort van nu, en laat dan een vaste
# afwijking staan als het warmteverlies te laag geschat is: elk tekort vraagt
# 10·U per K, dus een schatting die 830 W te laag zit houdt de kamer 0,38 K onder
# het setpoint (Tweakers 24-11-2026: vijf uur lang 19,62 bij 20,0 °C, U 218,7).
# Deze term telt het tekort op, zoals het I-deel van een PI-regelaar.
#
# Traag, zodat de inhaalterm eerst zijn werk doet: met de integratietijd van
# 48 uur is de regelkring ook bij een zware vloer (C ≈ 30 kWh/K, U ≈ 220) nog
# kritisch gedempt (ζ ≈ 1,0; met 24 uur 0,7). Hij leert alleen als het advies
# ook echt stuurt (max-water op deze bron): anders komt de afwijking niet van
# het advies, en zou hij tot de grens doorlopen.
BALANCE_BIAS_TI_HOURS = 48.0
BALANCE_BIAS_MAX_K = 3.0
#: Na een setpointwissel eerst zoveel uur niet leren: dat tekort is het inhalen
#: van een nachtverlaging, en dat is werk voor de inhaalterm.
BALANCE_BIAS_SETTLE_HOURS = 3.0
#: Een groter tekort is geen kleine vaste afwijking maar een opwarmtraject.
BALANCE_BIAS_MAX_DEFICIT_K = 1.0
#: Zoveel kelvin tekort mag de inhaalterm altijd inhalen, wat de vriescurve
#: ook zegt; de capaciteitsgrens kapt alleen wat daarboven komt (zie
#: ``cap_demand``). Bewust gelijk aan ``BALANCE_BIAS_MAX_DEFICIT_K``: zolang
#: de correctie mag leren, is het advies nooit begrensd.
CAPACITY_FREE_CATCHUP_K = BALANCE_BIAS_MAX_DEFICIT_K
#: Een gat in de tikken (herstart) telt niet als tijd.
BALANCE_BIAS_MAX_GAP_S = 900.0

# Hoe lang de begintoestand van het 2R2C (kamer + gereconstrueerde massa) voor
# de vooruitblik bewaard blijft. Het logboek krijgt elke vijf minuten een
# monster, en de massa beweegt in die tijd nauwelijks; de attributen worden
# intussen bij elke statuswijziging opnieuw opgebouwd.
MPC_2R2C_START_TTL_S = 300

# Waarom de MPC-sensor wel of geen advies geeft, als attribuut naast de waarde.
# "Geen waarde" betekent twee dingen die je niet hetzelfde wilt behandelen: het
# huis heeft geen warmte nodig (het advies blijft bewust leeg, een ondergrens
# van 20 °C zou de foutsensoren vervuilen) of er ontbreekt invoer. Alleen de
# sensor zelf weet welke van de twee het is.
MPC_ADVICE_STATUS_ATTR = "advies_status"
MPC_ADVICE_OK = "advies"
MPC_ADVICE_NO_DEMAND = "geen_vraag"
MPC_ADVICE_NO_INPUT = "geen_invoer"

# Hoeveel forecast-uren de MPC-sensor vooruit simuleert en publiceert.
#
# Twaalf uur, gelijkgetrokken met COAST_MAX_HOURS: de uitlooptijd en deze
# voorspelling gaan over hetzelfde huis en hetzelfde RC-model, en met een
# verschillende horizon zijn ze niet naast elkaar te leggen.
#
# Verder vooruit kán — de weer-entity levert ruim honderd uur en Open-Meteo
# achtenveertig — maar daarboven wordt de temperatuurvoorspelling zelf de
# beperkende factor, en de tabel op het dashboard onleesbaar.
MPC_FORECAST_HOURS = 12

# Open-Meteo URL template — lat/lon én tijdzone komen uit de HA-config.
#
# De tijdzone stond hier tot v0.10.1 vast op Europe/Amsterdam. Lat/lon waren wél
# dynamisch, dus de straling klopte, maar de uren waarin ze werd uitgedrukt niet:
# Open-Meteo levert de reeks vanaf 00:00 in de gevraagde zone, en die werd
# uitgelezen met de klok van de gebruiker. Voor iedereen buiten die zone schoof de
# hele zonnereeks een of twee uur op — in het leersignaal én in de vooruitblik.
OPEN_METEO_FORECAST_URL = (
    "https://api.open-meteo.com/v1/forecast"
    "?latitude={lat}&longitude={lon}"
    "&hourly=shortwave_radiation,cloud_cover,wind_speed_10m"
    "&wind_speed_unit=ms&forecast_days=2&timezone={tz}"
)

# Hoe oud de opgehaalde stralingsreeks mag zijn voordat hij niet meer meetelt.
#
# De reeks wordt elk uur ververst en beslaat 48 uur, dus een gemiste ophaalronde
# is onschadelijk: de uren van vandaag staan er nog gewoon in. Wat níét onschadelijk
# is, is een reeks van gisteren die met de klok van vandaag wordt uitgelezen — dan
# staat er een getal, het ziet er geldig uit, en het hoort bij een andere dag.
#
# Drie uur is drie gemiste rondes. Ruim genoeg om een hikje in het netwerk te
# overleven, kort genoeg om nooit over een dagovergang heen te reiken.
SOLAR_FORECAST_MAX_AGE_SECONDS = 3 * 3600

# Standaard omrekeningsfactor shortwave_radiation (W/m²) → warmtewinst (W).
# Wordt dynamisch gekalibreerd als solaredge_ac_power beschikbaar is.
# Formule: Q_zon = shortwave_radiation × factor
# Typische waarde ≈ effectief raamoppervlak (m²) × transmissie × absorptie (~8–12 m² netto)
SOLAR_RADIATION_DEFAULT_FACTOR = 8.0  # W per W/m²

# ---------------------------------------------------------------------------
# Brug naar externe sturing: thermisch uitlopen + datahygiëne
# ---------------------------------------------------------------------------
# Comfort-vloer: laagste acceptabele binnentemperatuur. De coast-time sensor
# berekent hoe lang het huis (met WP uit) op zijn thermische massa kan uitlopen
# vóór de binnentemp deze grens raakt — gegeven de buitentemp- én zon-forecast.
CONF_COMFORT_FLOOR_TEMP = "comfort_floor_temp"
DEFAULT_COMFORT_FLOOR_TEMP = 19.0  # °C

# Zon zoals de ramen hem zien (ZONNEWARMTE_PLAN.md, 20-11-2026).
#
# Optionele zonnesensor: het vermogen van een PV-installatie. Gemeten zon,
# omgerekend naar het vlak van de ramen, bleek de beste zoninvoer voor het
# 2R2C (14–20 % minder fout op 12 uur vooruit). Bewust een nieuwe sleutel: de
# vervallen ``CONF_SOLAR_ENTITY`` kan in oude entries nog iets anders bevatten.
CONF_PV_POWER_ENTITY = "pv_power_entity"
#: Optioneel: een eigen buitensensor voor de luchtvochtigheid (%), voor de
#: ontdooiteller. Leeg = het attribuut ``humidity`` van de weer-entity.
CONF_OUTDOOR_HUMIDITY_ENTITY = "outdoor_humidity_entity"
# Panelen: geleerd uit een jaar PV-uurstatistiek (gemeten huis: 180°, gelijk
# aan de omvormer). De raamrichting (optie ``window_azimuth``, beta.18–19) is er
# in beta.20 weer uit, met de zon op de ramen: zie CLAUDE.md. Een oude waarde
# in de opties wordt genegeerd.
DEFAULT_ORIENTATION_AZIMUTH = 180.0
PV_ORIENTATION_HISTORY_DAYS = 365
PV_ORIENTATION_REFRESH_HOURS = 24
# Opslag van de zonverwachtingen per vooruitkijktijd (dertig dagen).
SOLAR_FORECAST_LOG_STORAGE_KEY = "quatt_stooklijn.solar_forecast_log"
# Opslag van de schaduwmeting "warmtevraag met zon" (dagen, zie
# analysis/solar_demand.py).
SOLAR_DEMAND_STORAGE_KEY = "quatt_stooklijn.solar_demand"

# Hoe ver vooruit en met welke resolutie de afkoeling wordt gesimuleerd.
COAST_MAX_HOURS = 12
COAST_STEP_MINUTES = 15

# Optioneel: entity die aangeeft dat een externe regelaar de warmtepomp knijpt —
# een tariefsturing, een dynamisch contract, een eigen script. Leeg = uit (geen
# filtering). Bij een waarde < FREE wordt de WP geknepen; die minuten worden
# uitgesloten van de COP- en warmteverlies-analyse, zodat de fits niet vervuild
# raken door ingrepen die niets met het huis te maken hebben.
#
# De opgeslagen sleutel houdt zijn historische naam. Hem hernoemen zou een
# migratie van elke bestaande config-entry vragen voor iets wat de gebruiker
# nergens ziet — het label en de documentatie zijn wél generiek.
CONF_THROTTLE_ENTITY = "eos_throttle_entity"
DEFAULT_THROTTLE_ENTITY = ""  # leeg = geen filtering
THROTTLE_CAP_FREE = 20  # cap-waarde die "geen beperking" betekent

# Zonproductie-fractie per HA weather condition (proxy voor shortwave_radiation).
# Waarde × huidige solaredge_ac_power = geschatte zonproductie dat uur.
# Bron: HA weather condition strings (https://www.home-assistant.io/integrations/weather/)
# Geluidsniveau compensatie — actieve bijsturing via CiC sound level
CONF_SOUND_LEVEL_ENABLED = "sound_level_enabled"
CONF_SOUND_LEVEL_MAX_DAY = "sound_level_max_day"
CONF_SOUND_LEVEL_MAX_NIGHT = "sound_level_max_night"
CONF_SOUND_NIGHT_START_HOUR = "sound_night_start_hour"
CONF_SOUND_NIGHT_END_HOUR = "sound_night_end_hour"
# Welk advies de compensatie volgt; zie advice_sources. "mpc" is wat hij tot
# v0.10.7-beta.4 altijd deed, dus de standaard verandert niets.
CONF_SOUND_LEVEL_SOURCE = "sound_level_source"
DEFAULT_SOUND_LEVEL_SOURCE = "mpc"

# Stuurbron → naam voor de gebruiker (zie advice_sources). Eén plek: de kaarten
# lezen hem uit het attribuut ``bron_naam``, het sturingseffect bouwt er zijn
# labels mee, en een test houdt de keuzelijst in de vertalingen hieraan gelijk.
# Hier en niet in advice_sources, omdat analysis/ zonder Home Assistant moet
# kunnen draaien. Tot v0.10.7-beta.8 heetten ze Stooklijn, MPC en
# Huismodel (1R1C); de interne waarden zijn gebleven.
SOURCE_NAMES: dict[str, str] = {
    "stooklijn": "Buitentemperatuur",
    "mpc": "Buitentemperatuur + kamer",
    "1r1c": "Huismodel + kamer",
}
# Het nulpunt van de warmtevraag (``analysis.solar_demand.choose_zero_point``):
# de interne variantnamen zijn die van de score van "warmtevraag met zon".
ZERO_VARIANT_NAMES: dict[str, str] = {
    "vast": "het vaste nulpunt",
    "zonder_zon": "het geleerde nulpunt zonder zon",
    "met_zon": "het geleerde nulpunt met de zon van vandaag",
}
SOUND_LEVEL_OPTIONS = ["building87", "silent", "library", "normal"]
DEFAULT_SOUND_LEVEL_MAX = "normal"  # standaard: geen beperking
DEFAULT_SOUND_NIGHT_START_HOUR = 23
DEFAULT_SOUND_NIGHT_END_HOUR = 7
SOUND_CYCLE_SECONDS = 300   # 5 minuten — interval soundslider-compensatie
SOUND_ADVICE_TIMEOUT = 600  # 10 minuten zonder advies — soundslider terug naar het maximum
# Invoer (aanvoer, debiet, advies) die langer dan dit niets gerapporteerd heeft,
# telt voor de soundslider als onbekend. Een bevroren maar beschikbare sensor
# liet hem anders doorstappen op een oude waarde.
SOUND_INPUT_MAX_AGE = 1800  # seconden

CONDITION_SOLAR_FRACTION: dict[str, float] = {
    "clear-night":       0.0,
    "cloudy":            0.05,
    "exceptional":       0.3,
    "fog":               0.05,
    "hail":              0.0,
    "lightning":         0.0,
    "lightning-rainy":   0.0,
    "partlycloudy":      0.45,
    "pouring":           0.0,
    "rainy":             0.05,
    "snowy":             0.05,
    "snowy-rainy":       0.0,
    "sunny":             1.0,
    "windy":             0.7,
    "windy-variant":     0.5,
}

# chMaxWaterTemperatuur bijsturing
CONF_CH_MAX_WATER_ENABLED = "ch_max_water_enabled"
CONF_CH_MAX_WATER_ENTITY = "ch_max_water_entity"
CONF_CH_MAX_WATER_SOURCE = "ch_max_water_source"
CONF_CH_MAX_WATER_HYSTERESIS = "ch_max_water_hysteresis"
CONF_CH_MAX_WATER_INTERVAL = "ch_max_water_interval"
CONF_CH_MAX_WATER_MARGIN = "ch_max_water_margin"
CONF_CH_MAX_WATER_BOILER_ASSIST_K = "ch_max_water_boiler_assist_k"

# Standaard voor een nieuwe installatie: "Buitentemperatuur + kamer", gelijk
# aan de soundslider. Een knop die warmte begrenst moet kunnen loslaten als de
# kamer achterblijft. Tot v0.10.7-beta.9 was dit "stooklijn"; een installatie
# die de knop al aan had zonder opgeslagen bron houdt "stooklijn" (migratie in
# __init__._async_pin_ch_max_water_source).
DEFAULT_CH_MAX_WATER_SOURCE = "mpc"
LEGACY_CH_MAX_WATER_SOURCE = "stooklijn"
# Die vastzetting was stil en voorgoed: zo'n installatie mist de kamerterm, de
# inhaalterm en BalanceBias zonder het te weten (analyse 08-12-2026, §2). Een
# reparatiemelding vraagt het één keer; "houden" bewaart deze vlag.
CONF_CH_MAX_WATER_LEGACY_ACK = "ch_max_water_legacy_source_ack"
ISSUE_CH_MAX_WATER_LEGACY = "ch_max_water_legacy_source"
DEFAULT_CH_MAX_WATER_HYSTERESIS = 1.0       # °C
DEFAULT_CH_MAX_WATER_INTERVAL = 30          # minuten
# Ruimte tussen advies en plafond. Het advies is de aanvoer die het huis nodig
# heeft, en de regelaar moduleert al terug vóórdat hij een plafond haalt. Een
# plafond precies op het advies levert dus structureel te weinig, en laat geen
# ruimte om een tekort in te halen (Tweakers, 18-11-2026: CiC pruttelde op
# 400 W terwijl de kamer 0,4 K onder het setpoint zakte). Daarbij ligt het
# stooklijnadvies op ons eigen huis gemiddeld 1,75 K onder de werkelijke aanvoer.
DEFAULT_CH_MAX_WATER_MARGIN = 2.0           # °C
CH_MAX_WATER_MARGIN_MAX = 10.0              # °C
# Zonder advies zo lang, dan gaat het plafond terug naar de waarde van vóór de
# eerste schrijfactie. Een laag plafond uit zacht weer mag niet de vorst in
# blijven staan omdat de adviessensor wegviel.
CH_MAX_WATER_ADVICE_TIMEOUT = 3600          # seconden
# Hoe vaak een openstaand herstel opnieuw geprobeerd wordt als de bijsturing
# uit staat (bijv. omdat de knop bij het uitschakelen onbereikbaar was).
CH_MAX_WATER_RESTORE_INTERVAL = 5           # minuten
# Opt-in voor een hybride (Tweakers 29-11-2026): ligt de kamer al zo lang meer
# dan deze drempel onder het setpoint, dan komt het eigen maximum terug en mag de CiC
# de ketel laten bijspringen. 0 = uit. Op meting, niet op de geschatte
# capaciteit; zie ChMaxWaterController._boiler_assist.
DEFAULT_CH_MAX_WATER_BOILER_ASSIST_K = 0.0  # K, 0 = uit
CH_MAX_WATER_BOILER_ASSIST_MAX_K = 3.0      # K
CH_MAX_WATER_BOILER_ASSIST_AFTER_S = 2 * 3600   # zo lang moet het tekort er al zijn
CH_MAX_WATER_BOILER_ASSIST_MIN_S = 3600         # zo lang blijft het eigen maximum minstens staan
# Komt de kamer met het eigen maximum niet bij, dan helpt de ketelhulp niet:
# de CiC laat de ketel niet bijspringen (hij meet zelf een kleiner tekort, bijv.
# zonder onze extra kamersensoren), of de ketel kan het ook niet. Tweakers
# 01-12-2026: eigen maximum van 03:00 tot de herstart om 08:00, plafond die
# hele tijd los. Daarom: steeg de kamer in het laatste venster minder dan
# zoveel, dan weer bijsturen, en een poos niet opnieuw. Op de kamer, niet op het
# tekort: een setpoint dat 's ochtends omhoog gaat, vergroot het tekort zonder
# dat er iets mis is.
CH_MAX_WATER_BOILER_ASSIST_PROGRESS_S = 2 * 3600  # venster waarover de kamer moet stijgen
CH_MAX_WATER_BOILER_ASSIST_MIN_RISE_K = 0.1       # minimale stijging in dat venster
CH_MAX_WATER_BOILER_ASSIST_LOCKOUT_S = 4 * 3600   # daarna zo lang geen nieuwe ketelhulp


# --- Compressorstarts ------------------------------------------------------
#
# Kortcyclen is af te lezen aan het aantal starts per uur. De diagnose die
# gebruikers zoeken is "veel starts terwijl het buiten niet warm is": dan levert
# de warmtepomp meer dan het huis vraagt en zet ze zichzelf uit.

# Boven deze compressorfrequentie geldt de warmtepomp als draaiend. Niet exact
# nul: de sensor rapporteert bij stilstand af en toe een restwaarde, en zonder
# marge telt die ruis mee als start.
COMPRESSOR_ON_HZ = 1.0

# Een stop korter dan dit is geen stop maar een meethiaat — een gemiste update
# of een seconde ruis. Zonder deze drempel telt één haperende sensor als tien
# starts.
COMPRESSOR_MIN_OFF_SECONDS = 60

# Hoe lang de geschiedenis wordt bewaard. De recorder gooit ruwe states na tien
# dagen weg; deze integratie bewaart zelf, zodat een heel stookseizoen te
# vergelijken valt.
COMPRESSOR_KEEP_DAYS = 400

# Eigen store, los van de recorder — zie de toelichting in cycling.py.
COMPRESSOR_STORAGE_VERSION = 1
COMPRESSOR_STORAGE_KEY = f"{DOMAIN}.compressor_starts"

# Ook zonder toestandswisseling herrekenen: het uursvenster schuift door, dus
# zonder tik blijft de state hangen op het aantal van het moment waarop de
# compressor voor het laatst iets deed.
COMPRESSOR_REFRESH_INTERVAL = timedelta(minutes=5)

# --- Prijsverschuiving (schaduwmeting) ---
#
# Wat had het opgeleverd om de warmtevraag naar goedkope uren te verschuiven?
# Rekent elke nacht het komende etmaal door en telt de voorspelde besparing op.
# Stuurt niets aan. Uit = geen sensor.
CONF_PRICE_MODE = "price_shift_mode"
PRICE_MODE_OFF = "uit"
PRICE_MODE_NORMAL_DAL = "normaal_dal"
PRICE_MODE_DYNAMIC = "dynamisch"
PRICE_MODES = [PRICE_MODE_OFF, PRICE_MODE_NORMAL_DAL, PRICE_MODE_DYNAMIC]
DEFAULT_PRICE_MODE = PRICE_MODE_OFF

# Vast contract: tarieven in €/kWh, inclusief belasting en btw — het bedrag dat
# op de rekening staat, want dat is waartegen verschoven wordt.
CONF_PRICE_NORMAL = "price_normal"
CONF_PRICE_DAL = "price_dal"
DEFAULT_PRICE_NORMAL = 0.25
DEFAULT_PRICE_DAL = 0.23

# Daluren doordeweeks, lokale tijd. Bij de meeste netbeheerders 23–7; in een
# deel van het land 21–7. Het weekend is standaard volledig dal.
CONF_DAL_START_HOUR = "price_dal_start_hour"
CONF_DAL_END_HOUR = "price_dal_end_hour"
CONF_DAL_WEEKEND = "price_dal_weekend"
DEFAULT_DAL_START_HOUR = 23
DEFAULT_DAL_END_HOUR = 7
DEFAULT_DAL_WEEKEND = True

# Dynamisch contract: een prijssensor die de uurprijzen van vandaag en morgen
# als attribuut meelevert (Nord Pool, ENTSO-e, EnergyZero en verwanten).
CONF_PRICE_ENTITY = "price_entity"

# Venster van de herverdeling. 24 uur: de winst zit in de dagzwaai van prijs en
# temperatuur, en de day-ahead-prijzen van morgen zijn rond 13:00 bekend, dus om
# middernacht ligt het hele komende etmaal vast. Zie ook de meting in
# analysis/demand_shift.py: met zes uur valt er niets te verdelen.
DEMAND_SHIFT_HOURS = 24

# Rekenstap van de herverdeling. De day-ahead-markt handelt sinds oktober 2025
# per kwartier; weersverwachting en warmtevraag zijn uurwaarden die binnen het uur
# gelijk blijven. Zonder kwartierprijzen is de verdeling dus die van een uurplan,
# alleen de aan/uit-blokken worden fijner.
DEMAND_SHIFT_STEP_MINUTES = 15
# Kortste blok dat de warmtepomp draait. Gemeten op 09-10-2026: 35–43 minuten aan.
DEMAND_SHIFT_MIN_RUN_MINUTES = 45

# Hoeveel de kamer maximaal onder (drift) of boven (overshoot) de vlakke baan
# mag uitkomen, in K. Onder: dezelfde grens als de oude COP-schaduwsensor,
# gemeten op 20 januari 2026. Boven: voorverwarmen op een goedkoop uur is
# precies wat de prijsweging wil, maar een huis dat een graad te warm staat
# merk je, en het extra warmteverlies eet de winst op. Geen configuratie-optie:
# γ wordt per dag gekozen, dit is de rand waarbinnen dat gebeurt.
DEMAND_SHIFT_MAX_DRIFT_K = 0.3
DEMAND_SHIFT_MAX_OVERSHOOT_K = 0.5

# Tijdstip van de dagelijkse analyse (lokale tijd). Daarnaast draait hij bij
# het opstarten en op de service ``run_analysis``. Tot v0.10.7-beta.16 alleen
# die twee, en dan leerde de capaciteitsgrens (vriescurve plus gemeten trap)
# pas na een herstart van nieuwe uren. Tweakers 26-11-2026: de pomp leverde
# een nacht lang ~5 kW bij −1 °C, en `capaciteit_w` bleef 2,8 kW zeggen.
# Na de koudste nachturen, zodat een koude nacht dezelfde ochtend meetelt.
# Niet rond middernacht: dan is de Quatt-dag van gisteren nog niet af, en
# draait de prijsverschuiving.
ANALYSIS_DAILY_HOUR = 6
ANALYSIS_DAILY_MINUTE = 30

# Tijdstip van de dagelijkse meting (lokale tijd). Net na middernacht: het
# venster valt dan samen met de kalenderdag en alle prijzen liggen vast.
PRICE_SHIFT_RUN_HOUR = 0
PRICE_SHIFT_RUN_MINUTE = 5

# Minimaal aandeel uren in het venster met een echte weersverwachting. Voor
# ontbrekende uren valt de forecast terug op de huidige buitentemperatuur, en
# een vlakke reeks is voor de herverdeling hetzelfde als geen reeks: dan meet
# de sensor alleen het prijseffect op een verzonnen dag. Gezien op 27-09-2026:
# direct na een herlaad rekende hij 24 uur lang met 359 W.
PRICE_SHIFT_MIN_FORECAST_FRACTION = 0.75

# Lukt de nachtmeting niet — net na een herstart ontbreken analyse of
# weersverwachting nog — dan zoveel keer opnieuw, met deze tussenpoos. Daarna
# valt de dag weg; liever een gat dan een dag op verzonnen invoer.
PRICE_SHIFT_RETRIES = 4
PRICE_SHIFT_RETRY_DELAY = timedelta(minutes=15)

# Eigen store, los van de recorder: de vraag is wat het een heel stookseizoen
# oplevert, en de recorder bewaart ruwe states maar tien dagen.
PRICE_SHIFT_STORAGE_VERSION = 1
PRICE_SHIFT_STORAGE_KEY = f"{DOMAIN}.price_shift"
PRICE_SHIFT_KEEP_DAYS = 400

# Rekenwijze van de herverdeling, opgeslagen bij elke dag. Bij het laden vallen
# dagen met een andere rekenwijze weg: een totaal dat twee formules optelt, zegt
# niets, en de oude dagen kunnen niet opnieuw berekend worden omdat de
# weersverwachting van die nacht niet bewaard is.
# 1 = gewichten (COP/prijs)^γ, t/m v0.10.4-beta.4 (dagen zonder veld).
# 2 = buigen vanaf de vlakke reeks, P + γ·P̄·(1 − r).
# 3 = als 2, met de driftgrens van het goedgekeurde 2R2C en de COP op
#     aanvoertemperatuur uit het afgiftemodel (v0.10.7-beta.9).
PRICE_SHIFT_METHOD = 3
