#!/usr/bin/env python3
"""Haalt de OBG-activiteitenkalender op en schrijft public/data.json.

Gebruik:
    python scripts/build.py            # live ophalen (API, anders iCal)
    python scripts/build.py --check    # alleen tonen wat er gevonden wordt
    python scripts/build.py --api-json bestand.json   # testen met opgeslagen API-antwoord
    python scripts/build.py --ical bestand.ics        # testen met opgeslagen iCal

Alleen standaardbibliotheek, geen installatie nodig.
"""
import argparse, html, json, re, sys, urllib.parse, urllib.request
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--api-json")
    ap.add_argument("--ical")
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

    print(f"{len(items)} activiteiten gevonden via {bron} ({first} t/m {last})")
    if a.check:
        for i in items[:40]:
            print(f"  {i['datum']} {i['van'] or 'hele dag':>8}  {i['titel']}  [{i['locatie'] or '-'}]  img={'ja' if i['plaatje'] else 'nee'}")
        return
    OUT.write_text(json.dumps({
        "bijgewerkt": datetime.now(TZ).isoformat(timespec="seconds"),
        "bron": bron, "activiteiten": items}, ensure_ascii=False, indent=1), "utf-8")
    print(f"Geschreven: {OUT}")


if __name__ == "__main__":
    main()
