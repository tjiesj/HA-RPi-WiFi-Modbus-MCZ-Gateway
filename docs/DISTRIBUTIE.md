# Distributie van MCZ MUSA regelaar

Ontwikkelversie 1.3.0b3 · MQTT-rapportformaat 1.2 · domein mcz_regelaar.
De doelroute is een handmatig toegevoegde Marketplace-repository. De bèta is nog niet gevalideerd in Home Assistant.

De lokale b3-werkversie is niet gepubliceerd. Test bestaande kaarten en
de gewijzigde bevestiging voor normale stop vóór een eventuele uitrol.
Start is uitsluitend een simulatie. Zie de [bedieningsnotities](../README.md).

## 1. Lokaal minimum

Volgens [Home Assistant](https://contributors.home-assistant.io/core/integrations/create/) bevat de integratiemap een manifest met domein en naam en een Python-ingang met een setupfunctie. Een custom integratie heeft ook een geldige versie en verwijst voor documentatie naar de eigen HTTPS-pagina. Zie de [manifestregels](https://developers.home-assistant.io/docs/creating_integration_manifest/).

- Plaats de volledige map onder custom_components/mcz_regelaar in de HA-configuratie. Manifest en __init__.py staan direct in die map.
- Dit project heeft ook de flow, de platformmodules, services, vertalingen en een geconfigureerde MQTT-integratie nodig. Een passende gateway en een temperatuursensor in °C of een climate-entiteit met current_temperature in °C zijn nodig voor AUTO.
- Gebruik één configuratieroute. De interface heeft geen voorbeeldpackage nodig. De YAML-route en kaart staan apart onder examples.
- Een test op Python 3.14.11 bepaalt geen minimale HA-versie. Die leggen we pas vast na een echte compatibiliteitstest.

## 2. Distributie en publicatie

### Repository toevoegen via link

De [Marketplace-structuur](https://contributors.home-assistant.io/marketplace/reference/repository-structure/) en de [HACS-integratieregels](https://www.hacs.xyz/docs/publish/integration/) gebruiken één publieke GitHub-repository met README.md en hacs.json in de hoofdmap. Alle programmabestanden staan in één integratiemap. De lokale brand/icon.png is een eigen pictogram. Het manifest bevat ook documentation, issue_tracker en codeowners.

Gebruik na vrijgave de [Marketplace-procedure](https://www.home-assistant.io/integrations/marketplace/). Verbind GitHub, kies onder Instellingen → Marketplace de optie voor toevoegen via link en gebruik https://github.com/tjiesj/HA-RPi-WiFi-Modbus-MCZ-Gateway als integratie. Controleer de aangeboden versie vóór installatie. Plan de herstart zelf. Een lokale ontwikkelbranch verschijnt daar niet automatisch.

Marketplace is ingebouwd vanaf HA 2026.11. Op oudere installaties met HACS is de alternatieve route Custom repositories met categorie Integration. Gebruik één beheerder. Het project gebruikt de repositorystructuur zonder zip_release. De ZIP uit de lokale bouw is uitsluitend voor handmatige installatie.

### Aanvullend voor de centrale catalogus

De [catalogusprocedure](https://contributors.home-assistant.io/marketplace/guides/catalog/) vereist onder meer de onderstaande controles.

- Controleer de publieke zichtbaarheid, beschrijving, topics, ingeschakelde Issues en beschikbaarheid van het domein. Controleer of de link voor meldingen werkt.
- De publieke HA-integratie gebruikt de [MIT-licentie](../LICENSE). Controleer de licentieherkenning op GitHub.
- Vereist zijn een GitHub-release en geslaagde [Marketplace-validatie en hassfest](https://contributors.home-assistant.io/marketplace/reference/validation/). De workflow gebruikt geen ignore. Controleer de resultaten voor de beoogde releasecommit.
- Alleen na een afzonderlijk besluit dient de eigenaar een catalogusaanvraag in met de gevraagde bewijslinks. Toevoegen via een link vereist geen catalogusaanvraag.

### Handmatige bouw en terugkeer

~~~sh
python -B tests/test_offline.py
python -B tests/test_distribution.py
python -B tools/build_ha.py
~~~

De bouw maakt in dist een versiegebonden ZIP met custom_components/mcz_regelaar en een los SHA-256-bestand. De controles vergelijken de uitgepakte bestanden en draaien de simulaties opnieuw. Het hashbestand is geen digitale handtekening. De workflows publiceren geen pakket.

Maak vóór een latere update een HA-back-up, bewaar de vorige integratie en noteer de instellingen. Schakel de regeling uit en controleer de werkelijke kachelstand. Installeer handmatig via dezelfde route, controleer de configuratie en herstart op een gekozen moment. Controleer Monitor, meetleeftijd en beschikbaarheid. Herstel bij problemen de vorige versie en zo nodig de back-up. Activeer de regeling nooit automatisch.

## 3. Kwaliteitsrichtlijn

De [Integration Quality Scale](https://contributors.home-assistant.io/core/quality-scale/) stelt Bronze verplicht voor nieuwe integraties in Core. Voor deze custom integratie gebruiken we de regels als verbeterlijst. We claimen geen officieel niveau.

| Onderdeel | Huidige basis | Volgende controle |
|---|---|---|
| Configuratie | Flow, dubbele configuratie geblokkeerd, Nederlandse en Engelse tekst | Test in HA met beschikbare en ontbrekende thermostaat en broker |
| Entiteiten | Unieke IDs voor bediening | Migreer directe diagnose-states naar geregistreerde entiteiten en controleer beschikbaarheid |
| Herstel | Simulaties voor onderbreking en unload | Controleer herladen, herstart en abonnementen met de HA-testomgeving |
| Gebruikerservaring | Voorbeeldkaarten en handleiding | Controleer entiteitsnamen, vertaal fouten en test herconfiguratie |
| Updates | Lokale pakketcontrole | Test installatie, update en rollback in een geïsoleerde HA-omgeving |
