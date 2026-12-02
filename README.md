# OBG activiteitenscherm

Toont automatisch de activiteiten van vandaag + de komende 6 dagen als slideshow
(zelfde stijl als de PowerPoint), gelezen uit https://obg.nu/activiteitenkalender/.
Oude activiteiten verdwijnen vanzelf: de pagina filtert zelf op datum en tijd.

## Hoe het werkt
1. `scripts/build.py` haalt de kalender op (via de API van de kalender-plug-in, anders via de iCal-feed) en schrijft `public/data.json`.
2. `public/index.html` leest `data.json`, zoekt per activiteit het bijbehorende plaatje + locatie in `public/config/activiteiten.json` en toont de slides (10 sec per slide, vloeiende overgang).
3. GitHub Actions draait dit 3x per dag en publiceert `public/` via GitHub Pages.
4. De tv-box opent de Pages-link in een kiosk-browser.

## Eenmalig instellen (ca. 15 minuten)
1. Maak een gratis account op github.com en een nieuwe repository (bijv. `obg-tv`). Upload alle bestanden uit deze map (ook de verborgen map `.github`).
2. Repository → **Settings → Pages → Source: GitHub Actions**.
3. Tabblad **Actions** → "Activiteitenscherm bijwerken" → **Run workflow**. Na ± 1 minuut staat de link onder Settings → Pages (`https://<naam>.github.io/obg-tv/`).
4. Open de link in een gewone browser en controleer of de juiste activiteiten verschijnen. Voeg `?debug=1` toe achter de link om onderin te zien wanneer de data voor het laatst is bijgewerkt.

## Op de Google TV-box
- Installeer **Fully Kiosk Browser** (Play Store), stel de Pages-link in als start-URL, zet "Start on boot" en "Keep screen on" aan.
- Alternatief zonder app: Chromecast vanuit een Chrome-tabblad op een pc die de hele dag aan staat (minder betrouwbaar).

## Opties in de link
- `?sec=15` seconden per slide (standaard 10)
- `?dagen=5` aantal dagen vooruit (standaard 7)
- `?menu=0` Brasserie-slide niet tonen
- Combineren: `?sec=12&dagen=5&menu=0`

## Een nieuwe activiteit toevoegen
Een activiteit die op de website staat maar nog niet in `public/config/activiteiten.json`, wordt toch getoond (met plaatje en locatie van de website, of anders de beschrijving). Wil je er een eigen plaatje bij:
1. Zet het plaatje in `public/assets/img/` (liefst jpg, max. 1400 px breed).
2. Voeg een regel toe in `public/config/activiteiten.json`:
   `{ "zoek": ["woord uit de titel"], "plaatje": "assets/img/naam.jpg", "locatie": "de Brasserie" }`
   Met `"extra": ["Inschrijven bij Informatiepunt", "€ 15,00"]` komen er regels onder de tijd.
3. Opslaan (commit) → de volgende run (of handmatig starten) publiceert het.

Meldingen zoals "Brasserie de hele dag gesloten" worden geen slide maar een oranje balk onderin op de dag zelf. Pas de woorden aan onder `meldingen` in hetzelfde bestand.
De tekst en prijzen van de Brasserie-slide staan in `public/config/menu.json`.

## Controleren / problemen oplossen
- `python scripts/build.py --check` toont wat er op dit moment uit de kalender komt (geen installatie nodig, alleen Python 3.9+).
- Mislukt het ophalen, dan blijft de vorige `data.json` staan en wordt de run rood in GitHub (je krijgt een mail).
- Let op: GitHub zet geplande runs in een openbare repository stil na 60 dagen zonder activiteit in de repo. Start de workflow dan één keer handmatig, of doe af en toe een kleine wijziging.
