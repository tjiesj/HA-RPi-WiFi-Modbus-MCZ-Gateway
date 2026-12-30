# HA-RPi-WiFi-Modbus-MCZ-Gateway

Experimentele Home Assistant-integratie voor de MCZ MUSA 2.0 Comfort Air met een afzonderlijke MQTT-gateway. Dit project is onafhankelijk van MCZ. Het is geen client voor de originele wifi-module.

De ontwikkelversie 1.3.0b3 verwacht het MQTT-rapportformaat 1.2. Er is nog geen gevalideerde Marketplace-release. De configuratie via Home Assistant en de dashboardkaarten moeten nog in een afzonderlijke HA-testomgeving worden gecontroleerd.

## Installatie en distributie

De beoogde route is handmatig toevoegen via een repositorylink in Home Assistant Marketplace. Zie de [installatiehandleiding en publicatiecriteria](docs/DISTRIBUTIE.md) voor de lokale vereisten, de route via HACS, catalogusopname en kwaliteitsrichtlijnen.

Voor een geïsoleerde handmatige test bevat het lokale ZIP-bestand de map custom_components/mcz_regelaar. Pak uit in een tijdelijke map. Controleer de inhoud en plaats uitsluitend de integratiemap onder custom_components in de HA-configuratie. Plan de herstart zelf. De voorbeelden staan los van de integratie.

## Kies één configuratieroute

De component staat in custom_components/mcz_regelaar. Beide routes gebruiken één regelaar per HA-installatie. Gebruik voor tests een geïsoleerde broker met gesimuleerde rapporten.

### Via de interface

1. Gebruik in de testomgeving de MQTT-integratie en de component MCZ MUSA regelaar. Laad het YAML-voorbeeldpackage daarbij niet.
2. Kies bij het toevoegen een temperatuursensor (sensor) in °C of een thermostaat (climate) met current_temperature in °C. Kies het basispad van dezelfde gateway voor rapporten en opdrachten. De standaard is mcz/musa01. Een afwijkend pad vereist een overeenkomstige gateway of simulator.
3. Controleer in Monitor de kamertemperatuur en gatewaystatus. De regeling begint uit. De integratie maakt een schakelaar, twee keuzelijsten, een virtuele thermostaat en tien numerieke instellingen aan. Pas de instellingen alleen aan terwijl de regeling uit staat.
4. Gebruik desgewenst de [voorbeeldkaart voor de interface](examples/kaart_ui.yaml). Controleer de door HA toegewezen entiteitsnamen, ook voor de afzonderlijke Discovery-sensoren van de gateway.

Wijzig de temperatuurbron via **Instellingen → Apparaten en diensten → MCZ MUSA regelaar → ⋮ → Opnieuw configureren**. Zet de regeling eerst uit. Een al bekende sensor mag tijdelijk offline zijn. Is de entiteit nog niet aanwezig in HA, voeg die eerst toe. Bij uitval is er geen terugval op een andere bron. AUTO stuurt niet bij zonder geldige, recente temperatuur. MAN blijft onafhankelijk van de temperatuur.

De kaart voor `climate.mcz_thermostaat` deelt de doeltemperatuur met het bestaande getal (15–25 °C in stappen van 0,1 °C). De modus toont de stand van de regelschakelaar, niet de branderstatus. Alleen de schakelaar geeft regeling vrij. Temperatuurcorrectie (−5 tot +5 °C) wordt opgeteld bij de meting. Controleer na een bronwissel de correctie en de rapportagefrequentie. Gebruik geen afgeleide waarde van de MCZ-regelaar als bron.

Temperatuurbron en basispad worden bij de configuratie opgeslagen. De instellingen blijven bewaard bij herladen en herstart. De regeling start altijd uit. Het standaarddoel is 22 °C, de vlamgrenzen zijn 1 en 5 en de wachttijd is 60 seconden per richting. De time-out voor de thermostaat is 300 seconden. Controleer deze waarden vóór elke proef.

### Bestaande YAML-configuratie

Gebruik één [voorbeeldpackage](examples/packages/mcz.yaml) met het vaste basispad mcz/musa01. Vervang alle vermeldingen van climate.example door dezelfde klimaatsensor met current_temperature. Een leeg mcz_regelaar-blok vereist de sleutel thermostat. De [YAML-voorbeeldkaart](examples/kaart.yaml) gebruikt de helpers van het package.

Maak bij overstappen eerst een back-up. Zet de regeling uit en verwijder het oude package uit de ingelezen configuratie voordat de interface-route wordt gebruikt. Controleer de configuratie en plan de herstart zelf. Controleer de kaart opnieuw na de overstap.

## Bediening en diagnose

De interface-route leest availability, state, ha/report en ha/error onder het gekozen basispad. Opdrachten gaan uitsluitend naar ha/step. De thermostaat wordt alleen uitgelezen. AUTO gebruikt de kamertemperatuur. MAN gebruikt de handmatige doelstand.

Begin uitsluitend in Monitor. De regeling kan bij lokale vrijgave de vlamstand wijzigen en bij aparte vrijgave een normale stop aanvragen. Alleen een beheerder kan die stop bevestigen. Er is geen ontstekingsfunctie. Uitschakelen van de regeling laat de kachel mogelijk op de laatste stand branden. Controleer het toestel ter plaatse.

## Pellettoevoer in de interface

De [dashboardkaart](examples/kaart_ui.yaml) toont de leesbare stand van
`sensor.mcz_pellettoevoer` naast de bestaande MQTT-sensor
`sensor.mcz_musa_2_0_r1019_ruw`. Pas bij een hernoemde sensor de kaart aan.
De nieuwe sensor leest alleen `r1019` uit het bestaande state-bericht onder
het ingestelde basispad. Het attribuut `r1019` bevat de ruwe waarde.

| FC04 R1019 | Weergave |
| ---: | --- |
| 311 | Pellettoevoer stand 1 |
| 544 | Pellettoevoer stand 2 |
| 650 | Pellettoevoer speciale cyclus |
| 910 | Pellettoevoer stand 3 |
| 1155 | Pellettoevoer stand 4 |
| 1400 | Pellettoevoer stand 5 |

Andere registerwaarden verschijnen als ‘Onbekende stand’ met het getal.
Bij ontbrekende of ongeldige data, een offline gateway of 45 seconden zonder
nieuwe meting is de sensor niet beschikbaar. De labels beschrijven het
toerental van de pellettoevoer. De schaal en eenheid zijn onbekend.
Het register bewijst geen pellettransport en bepaalt geen vlamstand.

## Bediening 1.3.0b3 · uitsluitend offline beproefd

De [interfacekaart](examples/kaart_ui.yaml) en [YAML-kaart](examples/kaart.yaml)
gebruiken voor normale stop lang indrukken en daarna bevestigen. Kort en dubbel
tikken voeren niets uit. Vervang oude kaarten afzonderlijk. De oude bevestiging
`UIT` wordt geweigerd. De nieuwe actie vereist `NORMALE STOP`. Controleer
ook eigen scripts die de oude actie gebruikten. De knop is geen noodstop.
De afzonderlijke Stopproef vraagt een compatibele, lokaal vrijgegeven gateway.
De vermogensregeling kan hierbij uit blijven. Monitor geeft geen stop vrij.

**Start is een simulatie.** Alleen een simulatierapport onder een basispad
dat met `lab/` begint kan de extra knoppen tonen. De echte gateway biedt
deze functie niet aan. De simulatie gebruikt uitsluitend `<basis>/sim/power`.
De beheerder bevestigt eerst dat de branderkorf leeg, schoon en correct
teruggeplaatst is. Daarna heeft dezelfde gebruiker maximaal 300 seconden
om één start te simuleren. Beide acties vragen lang indrukken en bevestigen.
De knoppen zijn gekoppeld aan `binary_sensor.mcz_korf_bevestigen` en
`binary_sensor.mcz_start_vrij`. De resterende tijd staat in
`sensor.mcz_start_resterend`. De simulatie vereist rust, zonder aparte
afkoeltimer of temperatuurgrens. Er is geen automatische start of herhaling.

De kaart voorkomt onbedoelde tikken. De beheerdersacties zijn ook buiten
de kaart aanroepbaar. De software kan het fysieke legen van de korf niet
vaststellen. Er is geen detectie van een leeg pelletreservoir toegevoegd.

## Offline tests

Voer vanuit deze repository onderstaande opdracht uit met Python 3.14.

~~~sh
python -B tests/test_offline.py
python -B tests/test_distribution.py
python -B tools/build_ha.py
~~~

De tests simuleren Home Assistant en MQTT met de standaardbibliotheek. Ze controleren geen echte HA-installatie, frontend of broker.

## Beheer

Deze repository wordt uitsluitend door de eigenaar onderhouden. Externe bijdragen worden niet aanvaard.

## Licentie

[MIT](LICENSE) · Copyright (c) 2026 tjiesj. Deze licentie betreft de inhoud van deze HA-repository.
