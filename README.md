# OBG activiteitenscherm

Toont automatisch de activiteiten van vandaag + de komende 6 dagen als slideshow
(zelfde stijl als de PowerPoint), gelezen uit https://obg.nu/activiteitenkalender/.
Oude activiteiten verdwijnen vanzelf: de pagina filtert zelf op datum en tijd.

## Hoe het werkt
1. `scripts/build.py` haalt de kalender op (via de API van de kalender-plug-in, anders via de iCal-feed) en schrijft `public/data.json`.
2. `public/index.html` leest `data.json`, zoekt per activiteit het bijbehorende plaatje + locatie in `public/config/activiteiten.json` en toont de slides (10 sec per slide, vloeiende overgang).
3. Het nieuwsbericht "Weekmenu Brasserie ..." op https://obg.nu/nieuws/ wordt automatisch gezocht. De datums uit de titel bepalen in welke week het menu getoond wordt, de eerste afbeelding in het bericht wordt gedownload en als tweede slide getoond (20 sec). In het weekend verschijnt alvast het menu van de komende maandag; een verlopen menu wordt nooit getoond.
4. GitHub Actions draait dit 3x per dag en publiceert `public/` via GitHub Pages.
5. De tv-box opent de Pages-link in een kiosk-browser.

## Workflow handmatig starten: tabblad Actions → links Activiteitenscherm bijwerken → Run workflow → Run workflow.


# Later iets aanpassen

## Een plaatje of activiteit toevoegen:

1. Ga in GitHub naar public/assets/img → Add file → Upload files → sleep je plaatje erin → Commit changes.
2. Ga naar public/config/activiteiten.json en klik op het potloodje (Edit this file).
  Voeg een regel toe, kopieer de vorm van de regels erboven:
  { "zoek": ["woord uit de titel"], "plaatje": "assets/img/naam.jpg", "locatie": "de Brasserie" },
  Klik op Commit changes. Na ongeveer 1 minuut is het live, en de tv pakt het binnen 20 minuten zelf op.

## Brasserie-tekst of prijzen aanpassen: zelfde werkwijze met public/config/menu.json.

Let op de komma's en aanhalingstekens. Eén fout daarin kan het bestand onleesbaar maken. Staat er een rode melding of verdwijnt de slideshow, ga dan terug naar de vorige versie via het tabblad History van dat bestand.

## Op de Google TV-box
- Installeer **Fully Kiosk Browser** (Play Store), stel de Pages-link in als start-URL, zet "Start on boot" en "Keep screen on" aan.
  Dit werkt helaas niet, dus een normale browser is nu geïnstalleerd.
- Alternatief zonder app: Chromecast vanuit een Chrome-tabblad op een pc die de hele dag aan staat (minder betrouwbaar).
## TV Brasserie instellen op de weekactiviteiten
1.	Met de zwarte afstandsbediening: zet de tv op HDMI 3 
2.	Met de witte afstandsbediening: selecteer de app “BrowseHere”
3.	Selecteer “Bladwijzers” (☆)
4.	Selecteer “OBG activiteiten”
5.	Druk op het pijltje (←) van de witte afstandsbediening
6.	Verander de zoom naar 40%
7.	Druk op het pijltje (←) van de witte afstandsbediening


## Opties in de link
- `?sec=15` seconden per slide (standaard 10)
- `?dagen=5` aantal dagen vooruit (standaard 7)
- `?menu=0` Brasserie-slide niet tonen
- Combineren: `?sec=12&dagen=5&menu=0`


## Controleren / problemen oplossen
- `python scripts/build.py --check` toont wat er op dit moment uit de kalender komt (geen installatie nodig, alleen Python 3.9+).
- Mislukt het ophalen, dan blijft de vorige `data.json` staan en wordt de run rood in GitHub (je krijgt een mail).
- Let op: GitHub zet geplande runs in een openbare repository stil na 60 dagen zonder activiteit in de repo. Start de workflow dan één keer handmatig, of doe af en toe een kleine wijziging.
