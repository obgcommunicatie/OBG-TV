#!/usr/bin/env python3
"""Haalt de OBG-activiteitenkalender op en schrijft public/data.json.

Gebruik:
    python scripts/build.py            # live ophalen (API, anders iCal)
    python scripts/build.py --check    # alleen tonen wat er gevonden wordt
    python scripts/build.py --api-json bestand.json   # testen met opgeslagen API-antwoord
    python scripts/build.py --ical bestand.ics        # testen met opgeslagen iCal

Alleen standaardbibliotheek, geen installatie nodig.
"""
import argparse, html, json, re, shutil, sys, urllib.parse, urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = "https://obg.nu"
API = BASE + "/wp-json/tribe/events/v1/events"
ICAL = BASE + "/?post_type=tribe_events&ical=1&eventDisplay=list"
TZ = ZoneInfo("Europe/Amsterdam")
DAGEN_VOORUIT = 14           # hoeveel dagen data we bewaren (de pagina toont er zelf 7)
OUT = Path(__file__).resolve().parent.parent / "public" / "data.json"
UA = {"User-Agent": "OBG-TV-scherm/1.0 (activiteitenscherm)"}
NIEUWS = BASE + "/nieuws/"
POSTS_API = BASE + "/wp-json/wp/v2/posts"
MENU_DIR = Path(__file__).resolve().parent.parent / "public" / "assets" / "weekmenu"
MAANDEN = {m: i + 1 for i, m in enumerate(
    "januari februari maart april mei juni juli augustus september oktober november december".split())}
MAANDEN.update({"jan": 1, "feb": 2, "mrt": 3, "apr": 4, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "sept": 9, "okt": 10, "nov": 11, "dec": 12})


def get(url, timeout=30):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def strip_html(s):
    s = re.sub(r"<[^>]+>", " ", s or "")
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


# ---------- bron 1: The Events Calendar REST API ----------
def from_api(first, last, raw=None):
    pages = []
    if raw is not None:
        pages.append(json.loads(raw))
    else:
        q = urllib.parse.urlencode({"start_date": first.isoformat(), "end_date": last.isoformat(), "per_page": 50})
        url = f"{API}?{q}"
        while url and len(pages) < 20:
            data = json.loads(get(url))
            pages.append(data)
            url = data.get("next_rest_url")
    out = []
    for data in pages:
        for e in data.get("events", []):
            venue = e.get("venue")
            if isinstance(venue, list):
                venue = venue[0] if venue else {}
            img = e.get("image")
            start = datetime.strptime(e["start_date"], "%Y-%m-%d %H:%M:%S")
            end = datetime.strptime(e["end_date"], "%Y-%m-%d %H:%M:%S")
            out.append({
                "titel": html.unescape(e.get("title", "")).strip(),
                "start": start, "eind": end,
                "heledag": bool(e.get("all_day")),
                "locatie": html.unescape((venue or {}).get("venue", "") or "").strip(),
                "plaatje": img.get("url") if isinstance(img, dict) else "",
                "tekst": strip_html(e.get("excerpt") or e.get("description")),
                "url": e.get("url", ""),
            })
    return out


# ---------- bron 2: iCal-feed (terugval) ----------
def parse_ics_dt(val, params):
    val = val.strip()
    allday = "VALUE=DATE" in params and "T" not in val
    if allday:
        return datetime.strptime(val, "%Y%m%d"), True
    if val.endswith("Z"):
        dt = datetime.strptime(val, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        return dt.astimezone(TZ).replace(tzinfo=None), False
    return datetime.strptime(val, "%Y%m%dT%H%M%S"), False


def from_ical(raw=None):
    text = raw if raw is not None else get(ICAL)
    text = re.sub(r"\r?\n[ \t]", "", text)  # regels ontvouwen
    out = []
    for block in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", text, re.S):
        f = {}
        for line in block.strip().splitlines():
            if ":" not in line:
                continue
            key, val = line.split(":", 1)
            name, *params = key.split(";")
            f[name.upper()] = (val, ";".join(params))
        if "DTSTART" not in f:
            continue
        unesc = lambda s: s.replace("\\,", ",").replace("\\;", ";").replace("\\n", " ").replace("\\\\", "\\")
        start, allday = parse_ics_dt(*f["DTSTART"])
        end = parse_ics_dt(*f["DTEND"])[0] if "DTEND" in f else start
        loc = unesc(f.get("LOCATION", ("", ""))[0]).split(",")[0].strip()
        out.append({
            "titel": html.unescape(unesc(f.get("SUMMARY", ("", ""))[0])).strip(),
            "start": start, "eind": end, "heledag": allday,
            "locatie": loc,
            "plaatje": f.get("ATTACH", ("", ""))[0],
            "tekst": strip_html(unesc(f.get("DESCRIPTION", ("", ""))[0]))[:400],
            "url": f.get("URL", ("", ""))[0],
        })
    return out


# ---------- weekmenu (nieuwsbericht "Weekmenu Brasserie 7 december – 11 december") ----------
def get_bytes(url, timeout=30):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def parse_periode(titel, post_datum):
    """'Weekmenu Brasserie 7 december – 11 december' -> (2026-12-07, 2026-12-11)."""
    t = html.unescape(titel).replace("\xa0", " ").lower()
    m = re.search(r"(\d{1,2})\s*([a-z]+)?\s*(?:[-–—]|t/m|tot en met|tot)\s*(\d{1,2})\s*([a-z]+)", t)
    if m:
        d1, m1, d2, m2 = int(m.group(1)), m.group(2), int(m.group(3)), m.group(4)
        mo2 = MAANDEN.get(m2)
        mo1 = MAANDEN.get(m1) if m1 else mo2
        if mo1 and mo2:
            y = post_datum.year
            try:
                start = date(y, mo1, d1)
                if (start - post_datum).days < -180:
                    start = date(y + 1, mo1, d1)
                eind = date(start.year + (1 if mo2 < mo1 else 0), mo2, d2)
                return start, eind
            except ValueError:
                pass
    # terugval: bericht van do-zo -> volgende week, anders deze week (ma t/m vr)
    ma = post_datum - timedelta(days=post_datum.weekday())
    if post_datum.weekday() >= 3:
        ma += timedelta(days=7)
    return ma, ma + timedelta(days=4)


def kandidaten_afbeeldingen(content_html, featured_url):
    """Afbeeldingen uit het bericht, de grootst beschikbare versie eerst."""
    urls = []
    for tag in re.findall(r"<img\b[^>]*>", content_html or "", re.I):
        if re.search(r"emoji|logo|avatar", tag, re.I):
            continue
        src = re.search(r'\bsrc="([^"]+)"', tag)
        srcset = re.search(r'\bsrcset="([^"]+)"', tag)
        cand = []
        if srcset:
            parts = [x.strip().split() for x in srcset.group(1).split(",") if x.strip()]
            parts = [(int(re.sub(r"\D", "", p[1]) or 0), p[0]) for p in parts if len(p) > 1]
            cand += [u for _, u in sorted(parts, reverse=True)]
        if src:
            cand.append(src.group(1))
        if cand:
            urls.append(cand)
    if featured_url:
        urls.append([featured_url])
    out = []
    for cand in urls:
        full = re.sub(r"-\d+x\d+(\.\w+)$", r"\1", cand[-1] if len(cand) == 1 else cand[0])
        out.append(list(dict.fromkeys([full] + cand)))
    return out


def weekmenu_posts(raw=None):
    """Geeft lijst (titel, publicatiedatum, link, content_html, featured_url)."""
    posts = []
    try:
        if raw is not None:
            data = json.loads(raw)
        else:
            q = urllib.parse.urlencode({"search": "weekmenu", "per_page": 10, "orderby": "date",
                                        "order": "desc", "_embed": "wp:featuredmedia"})
            data = json.loads(get(f"{POSTS_API}?{q}"))
        for p in data:
            emb = (p.get("_embedded") or {}).get("wp:featuredmedia") or [{}]
            posts.append((html.unescape(p["title"]["rendered"]), datetime.fromisoformat(p["date"][:10]).date(),
                          p.get("link", ""), p["content"]["rendered"], (emb[0] or {}).get("source_url", "")))
        if posts:
            return posts
    except Exception as e:
        print(f"Weekmenu via API mislukt ({e}); nieuwspagina proberen...", file=sys.stderr)
    # terugval: nieuwsoverzicht + berichtpagina's
    overzicht = get(NIEUWS)
    links = list(dict.fromkeys(re.findall(r'href="(https://obg\.nu/weekmenu[^"#?]*)"', overzicht)))[:4]
    for link in links:
        page = get(link)
        titel = re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S)
        titel = strip_html(titel.group(1)) if titel else ""
        pub = re.search(r'article:published_time"?\s*content="(\d{4}-\d{2}-\d{2})', page) or \
              re.search(r'published_time"?[^\n]*?(\d{4}-\d{2}-\d{2})', page)
        datum = datetime.fromisoformat(pub.group(1)).date() if pub else date.today()
        body = page.split("</h1>", 1)[-1]
        og = re.search(r'og:image"?\s*content="([^"]+)"', page)
        posts.append((titel, datum, link, body, og.group(1) if og else ""))
    return posts


def verwerk_weekmenus(first, raw=None):
    posts = weekmenu_posts(raw)
    menus = []
    for titel, pub, link, content, featured in posts:
        if "weekmenu" not in titel.lower():
            continue
        van, tot = parse_periode(titel, pub)
        if tot < first or van > first + timedelta(days=10):
            continue                      # verlopen of nog te ver weg
        menus.append({"titel": titel, "van": van.isoformat(), "tot": tot.isoformat(),
                      "link": link, "_kandidaten": kandidaten_afbeeldingen(content, featured)})
    menus.sort(key=lambda m: m["van"])
    MENU_DIR.mkdir(parents=True, exist_ok=True)
    klaar, behouden = [], set()
    for m in menus:
        kand = m.pop("_kandidaten")
        bestand = None
        for groep in kand:                # eerste afbeelding in het bericht = het menu
            for url in groep:
                try:
                    data = get_bytes(url)
                    ext = (re.search(r"\.(jpe?g|png|webp|gif)(?:\?|$)", url, re.I) or [None, "jpg"])[1].lower()
                    naam = f"menu-{m['van']}.{ext}"
                    (MENU_DIR / naam).write_bytes(data)
                    bestand = f"assets/weekmenu/{naam}"
                    break
                except Exception as e:
                    print(f"  afbeelding niet te halen ({url}): {e}", file=sys.stderr)
            if bestand:
                break
        if bestand:
            m["afbeelding"] = bestand
            behouden.add(Path(bestand).name)
            klaar.append(m)
        else:
            print(f"Geen afbeelding gevonden voor '{m['titel']}'", file=sys.stderr)
    for f in MENU_DIR.iterdir():          # oude menu's opruimen
        if f.is_file() and f.name not in behouden:
            f.unlink()
    return klaar


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--api-json")
    ap.add_argument("--ical")
    ap.add_argument("--weekmenu-json", help="opgeslagen WordPress-API antwoord (voor testen)")
    a = ap.parse_args()

    first = datetime.now(TZ).date()
    last = first + timedelta(days=DAGEN_VOORUIT)
    events, bron = [], None
    try:
        if a.ical:
            events, bron = from_ical(Path(a.ical).read_text("utf-8")), "ical-bestand"
        elif a.api_json:
            events, bron = from_api(first, last, Path(a.api_json).read_text("utf-8")), "api-bestand"
        else:
            try:
                events, bron = from_api(first, last), "api"
            except Exception as e:
                print(f"API mislukt ({e}); iCal proberen...", file=sys.stderr)
                events, bron = from_ical(), "ical"
    except Exception as e:
        print(f"FOUT: kalender niet op te halen: {e}", file=sys.stderr)
        sys.exit(1)

    seen, items = set(), []
    for e in sorted(events, key=lambda x: (x["start"], x["titel"])):
        d = e["start"].date()
        if d < first or d > last or not e["titel"]:
            continue
        key = (e["titel"], e["start"])
        if key in seen:
            continue
        seen.add(key)
        items.append({
            "titel": e["titel"], "datum": d.isoformat(),
            "van": "" if e["heledag"] else e["start"].strftime("%H:%M"),
            "tot": "" if e["heledag"] else e["eind"].strftime("%H:%M"),
            "heledag": e["heledag"], "locatie": e["locatie"],
            "plaatje": e["plaatje"], "tekst": e["tekst"][:400], "url": e["url"],
        })

    if not items:
        print("Geen activiteiten gevonden; data.json blijft ongewijzigd.", file=sys.stderr)
        sys.exit(1)

    try:
        menus = verwerk_weekmenus(first, Path(a.weekmenu_json).read_text("utf-8") if a.weekmenu_json else None)
    except Exception as e:
        menus = []
        print(f"::warning::Weekmenu niet opgehaald: {e}", file=sys.stderr)

    print(f"{len(items)} activiteiten gevonden via {bron} ({first} t/m {last})")
    for m in menus:
        print(f"  weekmenu: {m['titel']} ({m['van']} t/m {m['tot']}) -> {m['afbeelding']}")
    if not menus:
        print("  (geen weekmenu gevonden)")
    if a.check:
        for i in items[:40]:
            print(f"  {i['datum']} {i['van'] or 'hele dag':>8}  {i['titel']}  [{i['locatie'] or '-'}]  img={'ja' if i['plaatje'] else 'nee'}")
        return
    OUT.write_text(json.dumps({
        "bijgewerkt": datetime.now(TZ).isoformat(timespec="seconds"),
        "bron": bron, "weekmenu": menus, "activiteiten": items}, ensure_ascii=False, indent=1), "utf-8")
    print(f"Geschreven: {OUT}")


if __name__ == "__main__":
    main()
