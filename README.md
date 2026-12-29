# HA-RPi-WiFi-Modbus-MCZ-Gateway

Experimentele Home Assistant-integratie voor de MCZ MUSA 2.0 Comfort Air via een afzonderlijke MQTT-gateway met rapportformaat 1.2. Dit project is onafhankelijk van MCZ. Het is geen client voor de originele wifi-module.

## Ontwikkelversie

Er is nog geen stabiele Marketplace-release. De generieke configuratie is nog niet op een werkende HA-installatie getest. Een gateway die het beschreven MQTT-formaat ondersteunt is vereist. Deze repository bevat uitsluitend het HA-deel.

- De integratie staat onder `custom_components/mcz_regelaar`.
- Het vereiste [voorbeeldpackage](examples/packages/mcz.yaml) bevat de helpers en MQTT-sensoren. Vervang alle vermeldingen van `climate.example` door dezelfde klimaatsensor met het attribuut `current_temperature`. Gebruik slechts één package. Oudere configuraties met een leeg mcz_regelaar-blok vereisen nu de sleutel `thermostat`.
- De [voorbeeldkaart](examples/kaart.yaml) is losse dashboard-YAML. Controleer de entiteitsnamen. Voorbeelden worden apart beheerd.
- Het vaste MQTT-basispad is `mcz/musa01`. De gateway levert status en een vers rapport via `ha/report`. De regelaar kan opdrachten publiceren op `ha/step`. Gebruik geen productiebroker voor tests.

Begin uitsluitend in Monitor. De regeling kan bij lokale vrijgave de vlamstand wijzigen en bij aparte vrijgave een normale stop aanvragen. Er is geen ontstekingsfunctie. Uitschakelen van de regeling laat de kachel mogelijk op de laatste stand branden. Controleer het toestel ter plaatse.

## Beheer

Deze repository wordt uitsluitend door de eigenaar onderhouden. Externe bijdragen worden niet aanvaard.
