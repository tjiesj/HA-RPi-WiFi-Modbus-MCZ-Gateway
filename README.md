# HA-RPi-WiFi-Modbus-MCZ-Gateway

Experimentele Home Assistant-integratie voor de MCZ MUSA 2.0 Comfort Air met een afzonderlijke MQTT-gateway. Dit project is onafhankelijk van MCZ. Het is geen client voor de originele wifi-module.

Versie 1.3.2 is lokaal gebouwd. MQTT-basisprotocol 1.2. Gebruik voor bediening een bijpassende gateway 1.3.2. De nieuwe versie is nog niet live gevalideerd. Zie [CHANGELOG](CHANGELOG.md).

## Upgrade vanaf 1.3.1

1. Bewaar een HA-back-up en de kaart. Laat de regeling uit en de gateway in Monitor. Controleer in Instellingen → Apparaten en diensten → Entiteiten ook uitgeschakelde registraties en afhankelijkheden.
2. De vaste namen zijn `sensor.mcz_kamer`, `sensor.mcz_gateway`, `sensor.mcz_busfout` en `binary_sensor.mcz_stop_vrij`. Laat de actieve MCZ-entiteiten bestaan. Is de oorspronkelijke naam nog van een oude, herstelde registratie, geef die na controle een vrije archiefnaam met het achtervoegsel `_archief`. Controleer eerst of de oude MQTT-bron definitief is gestopt. Verwijder geen actieve MQTT-entiteiten. Controleer ook oude YAML en automatiseringen. Bij twijfel de upgrade uitstellen.
3. Bij laden hernoemt de integratie eigen automatisch genummerde registraties naar de vrije basisnamen. Een bewuste afwijkende naam blijft behouden. Een bezette naam blokkeert het laden met een lijst conflicten. Los die op en herlaad de integratie. Geen automatische verwijdering van historie of registraties. Controleer na afloop verwijzingen in eigen dashboards, scripts en automatiseringen. Gebruik de meegeleverde kaart zonder numerieke achtervoegsels.
4. Houd Discovery aan tot deze controle klaar is. Voor samenvoegen op één apparaat volgt de afzonderlijke migratie hieronder. Gebruik een gateway vanaf 1.3.2. Bij opnieuw configureren is een vers rapport met sensorroute native nodig. Controleer na afloop alle 19 meetwaarden, temperatuurbron, busfout, opdracht en uitgeschakelde regeling. Het Marketplace-apparaat voor updates blijft apart.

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

Begin in Monitor. Uitschakelen van de regeling laat de kachel mogelijk op de laatste stand branden. Controleer het toestel ter plaatse. Een handmatig startverzoek met een geschikte gateway kan de kachel daadwerkelijk starten.

## Pellettoevoer in de interface

De [dashboardkaart](examples/kaart_ui.yaml) toont de leesbare stand van
`sensor.mcz_pellettoevoer` naast de bestaande MQTT-sensor
`sensor.mcz_musa_2_0_r1019_ruw`. Pas bij een hernoemde sensor de kaart aan.
De nieuwe sensor leest alleen `r1019` uit het bestaande state-bericht onder
het ingestelde basispad. Het attribuut `r1019` bevat de ruwe waarde.

| FC04 R1019 | Weergave |
| ---: | --- |
| 0 | Stilstand |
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

## Migratie en bediening 1.3.2

1. Bewaar een volledige HA-back-up, dashboard, instellingen en vorige versie. Schakel de regeling en oude YAML-automatiseringen uit. Gebruik alleen de interfaceconfiguratie voor 1.3.2-bediening. Behoud bij een update de bestaande configuratie-entry. Controleer afhankelijkheden van oude helpers en templates voor je verweesde exemplaren opruimt.
2. Installeer handmatig via Marketplace zodra de release beschikbaar is. Gebruik voor een lokale test de uitgepakte integratiemap zoals hierboven beschreven. Plaats geen dubbele integratiemappen. Controleer de configuratie, herstart HA op een gekozen moment en controleer de logs. De versie in Marketplace kan bij een handmatige installatie achterlopen.
3. Behoud standaard de bestaande 19 MQTT Discovery-sensoren. Voor één apparaat op een eigen broker kies je eerst op de Pi `sensors = native`. Dit trekt de 19 Discovery-configuraties voor alle gebruikers van die broker in. Wacht tot de oorspronkelijke sensoren vrij zijn. Selecteer daarna via Opnieuw configureren de native sensoren. Activeer nooit beide routes samen. Controleer de 19 namen en pas eigen kaartverwijzingen aan. Een andere toewijzing kan de historie onderbreken. Bij terugkeer eerst de native optie uitzetten, daarna Discovery herstellen.
4. Gebruik de volledige [kaart voor de kaarteditor](examples/kaart_ui.yaml). Vervang oude stopknoppen met het bevestigingswoord UIT. De nieuwe actie vereist NORMALE STOP. Kort of dubbel tikken doet niets. Houd de knop ingedrukt en bevestig. De beheerdersacties zijn ook buiten de kaart aanroepbaar. De knoppen zijn daarom geen authenticatie. Beperk beheerdersrechten en MQTT-publicatierechten. Alleen HA mag naar ha/step schrijven.
5. De gateway staat standaard op monitor. Alleen na expliciete lokale configuratie van `mode = control` kan hij in Bediening werken. Aparte terminalproeven blijven beschikbaar voor diagnose. Controleer bij de eerste ingebruikname of de regeling uit staat. Verifieer Modbus, MQTT, laatste communicatie, gatewayversie, meetleeftijd en de 19 waarden. De MQTT-status geeft recent gatewayverkeer weer.
6. In rust controleert de beheerder ter plaatse dat het paneel alarmvrij is en de branderkorf leeg, schoon en correct teruggeplaatst is. De software meet dit niet zelf. Houd de korfknop ingedrukt en bevestig. Dezelfde gebruiker kan binnen 300 seconden één keer de startknop ingedrukt houden en bevestigen. Een startfase bewijst geen geslaagde verbranding. Er is geen temperatuurstart. De normale stop vraagt stabiel bedrijf en afzonderlijke bevestiging. Controleer de naloop op het paneel. Gebruik de HA-knop nooit als noodstop. Bij een onzekere uitkomst niet herhalen.
7. MAN kiest een doelstand tussen 1 en 5. AUTO volgt de externe kamertemperatuur. Na expliciete inschakeling wordt per vers rapport om de 5 s geëvalueerd. Maximaal één stap per opdracht, minimaal 60 s tussen stappen. Tijdens een speciale cyclus wordt niet bijgestuurd. Na uitval opnieuw controleren. De startvrijgave en de regeling worden niet hersteld.
8. Herstel bij problemen de back-up, vorige component en bijpassende kaart met regeling uit. Updates blijven bij Marketplace. De integratie voegt geen eigen updater of onbeveiligde startknop toe.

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
