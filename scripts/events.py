"""Public events in and around Kathmandu, for the Nepali Patro "Events" page.

Reads the schema.org event data that listing sites publish in their pages
(katajaam.com, allevents.in), tags each with its city, keeps only events that any member of the public
can attend (free or with a ticket anyone can buy), in the Kathmandu Valley,
in the next 60 days. Writes events.json. Runs every hour with the holiday robot.
"""
import datetime as dt
import html as H
import json
import os
import re
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Mobile Safari/537.36"
NPT = dt.timezone(dt.timedelta(hours=5, minutes=45))

SOURCES = [
    ("katajaam", "https://katajaam.com/events/near-me"),
    ("katajaam", "https://katajaam.com/events/nepal"),
    ("katajaam", "https://katajaam.com/events/free-this-week"),
    ("katajaam", "https://katajaam.com/events/concerts"),
    ("katajaam", "https://katajaam.com/events/expos-kathmandu"),
    ("katajaam", "https://katajaam.com/events"),
    ("katajaam", "https://katajaam.com/events/this-weekend"),
    ("katajaam", "https://katajaam.com/lalitpur"),
    ("katajaam", "https://katajaam.com/bhaktapur"),
    ("katajaam", "https://katajaam.com/pokhara"),
    ("katajaam", "https://katajaam.com/dharan"),
    ("allevents", "https://allevents.in/kathmandu/all"),
]

VALLEY = ("kathmandu", "lalitpur", "patan", "bhaktapur", "kirtipur", "thamel", "boudha", "baneshwor", "baneshwar", "jhamsikhel",
          "lazimpat", "durbarmarg", "durbar marg", "naxal", "maharajgunj", "baluwatar", "pulchowk", "kupondole", "sanepa",
          "jawalakhel", "bhrikutimandap", "tripureshwor", "teku", "kalimati", "kalanki", "chabahil", "budhanilkantha", "godawari",
          "tokha", "swayambhu", "nagarkot", "dhulikhel", "chandragiri", "tinkune", "koteshwor", "satdobato", "lainchaur",
          "sinamangal", "gaushala", "kamaladi", "putalisadak", "bagbazar", "jamal", "basundhara", "mulpani", "kirtipur",
          "suryabinayak", "thimi", "thapathali", "anamnagar", "hadigaun", "kamalpokhari", "sundhara", "new road", "bhanimandal",
          "kumaripati", "nakhipot", "kamalpokhari", "maitighar", "babarmahal", "baber mahal", "dillibazar", "gyaneshwor", "panipokhari",
          "chhauni", "balaju", "gongabu", "samakhusi", "sitapaila", "nayabazar", "kapan", "jorpati", "gokarna", "sankhamul", "lagankhel", "ekantakuna", "bansbari", "tangal", "battisputali", "hattiban", "dhapasi")
# Every event is tagged with its city so the app can filter (Kathmandu by default).
# Other cities are checked before the valley because some place names
# (e.g. Basundhara) exist in both.
CITIES = [
    ("Pokhara", ("pokhara", "lakeside", "chhorepatan", "damside", "sarangkot", "begnas", "phewa", "fewa")),
    ("Chitwan", ("chitwan", "sauraha", "bharatpur", "narayangarh", "narayangadh")),
]
# smaller cities keep their own name
TOWNS = {"butwal": "Butwal", "bhairahawa": "Bhairahawa", "siddharthanagar": "Bhairahawa", "lumbini": "Lumbini", "tansen": "Tansen",
         "biratnagar": "Biratnagar", "dharan": "Dharan", "itahari": "Itahari", "damak": "Damak", "birtamod": "Birtamod",
         "birgunj": "Birgunj", "nepalgunj": "Nepalgunj", "hetauda": "Hetauda", "janakpur": "Janakpur", "janakpurdham": "Janakpur",
         "ghorahi": "Dang", "tulsipur": "Dang", "dhangadhi": "Dhangadhi", "mahendranagar": "Mahendranagar", "bandipur": "Bandipur",
         "gorkha": "Gorkha", "ilam": "Ilam", "surkhet": "Surkhet", "birendranagar": "Surkhet", "bardiya": "Bardiya",
         }
ONLINE = ("online", "virtual", "zoom")


def _town(t, valley=True):
    for c, words in CITIES:
        if has(words, t):
            return c
    for w, c in TOWNS.items():
        if has((w,), t):
            return c
    if valley and has(VALLEY, t):
        return "Kathmandu"
    return None


def city_of(venue, title, address, desc):
    """Venue name, then title; then a city outside the valley named in the
    description (listing sites sometimes fill 'Kathmandu' as a default
    address); then the address; then the description."""
    if has(ONLINE, venue + title) and not _town(venue + title):
        return None
    return _town(venue) or _town(title) or _town(desc, valley=False) or _town(address) or _town(desc)


CLOSED = ("approval required", "invite only", "invitation only", "by invitation", "members only", "member only", "private event",
          "closed event", "registration closed", "sold out", "staff only", "students of", "for employees", "delegates only",
          "only for", "pre-registered", "shortlisted")
TRIPS = ("trek", "hike", "hiking", "trip", "tour package", "night 3 days", "nights")

CATS = [
    ("Expo & fairs", ("expo", "fair", "mela", "trade show", "bazaar", "flea market", "market", "christmas market", "thrift", "exhibition hall", "fest 20")),
    ("Sports & fitness", ("run", "race", "daud", "marathon", "cricket", "football", "futsal", "fight", "boxing", "muay", "yoga",
                          "fitness", "cycling", "skate", "skateboarding", "match", "tournament", "km", "5k", "10k", "21k")),
    ("Music", ("concert", "live", "live music", "music", "singer", "sufi", "band", "dj", "gig", "orchestra", "karaoke", "salsa", "dance", "rave", "tour",
               "bollywood night", "classical")),
    ("Food & drink", ("food", "momo", "beer", "wine", "coffee", "brunch", "tasting", "sip")),
    ("Art & culture", ("art", "gallery", "exhibition", "theatre", "theater", "drama", "film", "movie", "screening", "literature",
                       "poetry", "book", "heritage", "jatra", "photo", "museum", "comedy", "standup", "improv", "storytelling",
                       "painting", "paint", "drawing", "draw", "doodling", "workshop", "projection mapping", "fan fest", "variety show", "drag", "open mic")),
    ("Talks & tech", ("conference", "summit", "meetup", "talk", "seminar", "devfest", "hackathon", "buildathon", "conf", "aws",
                      "community day", "startup", "launch", "trivia")),
    ("Family & kids", ("kids", "children", "family", "carnival")),
]


def has(words, s):
    """Whole-word match (so 'Chhorepatan' is not 'Patan')."""
    return any(re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", s) for w in words)


def fetch(url):
    for _ in range(2):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en"})
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception as e:  # noqa
            print("fetch failed", url, e)
            time.sleep(3)
    return None


def walk(o):
    """Every schema.org Event inside a JSON-LD blob."""
    if isinstance(o, list):
        for x in o:
            yield from walk(x)
    elif isinstance(o, dict):
        t = o.get("@type")
        types = t if isinstance(t, list) else [t]
        if any(isinstance(x, str) and x.endswith("Event") for x in types) and o.get("name") and o.get("startDate"):
            yield o
        for k, v in o.items():
            if k in ("item", "itemListElement", "@graph", "subEvent", "mainEntity", "event", "events"):
                yield from walk(v)


def text(x):
    if isinstance(x, dict):
        return " ".join(text(v) for k, v in x.items() if k not in ("@type", "@context", "geo", "image"))
    if isinstance(x, list):
        return " ".join(text(v) for v in x)
    return H.unescape(str(x)) if x is not None else ""


def when(s):
    if not s:
        return None
    s = str(s).strip()
    try:
        if len(s) == 10:
            return dt.datetime.fromisoformat(s).replace(tzinfo=NPT), False
        d = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=NPT)
        return d.astimezone(NPT), True
    except Exception:
        return None


def price(o):
    if o.get("isAccessibleForFree") in (True, "true", "True"):
        return "Free"
    offers = o.get("offers")
    offers = offers if isinstance(offers, list) else ([offers] if offers else [])
    ps = []
    for of in offers:
        if not isinstance(of, dict):
            continue
        p = of.get("lowPrice", of.get("price"))
        try:
            p = float(str(p).replace(",", ""))
        except Exception:
            continue
        ps.append(p)
    if not ps:
        return ""
    lo = min(ps)
    if lo == 0:
        return "Free"
    return f"NPR {int(lo):,}" + ("+" if max(ps) > lo else "")


def category(name, desc):
    """Words in the name count 5, words in the description 1; highest wins."""
    n, d = f" {name} ".lower(), f" {desc} ".lower()
    best, top = "Other", 0
    for c, words in CATS:
        sc = 5 * sum(1 for w in words if has((w,), n)) + sum(1 for w in words if has((w,), d))
        if sc > top:
            best, top = c, sc
    return best


_STOP = {"the", "at", "by", "of", "and", "in", "a", "an", "with", "ft", "2026", "2027", "2083", "2084", "nepal", "kathmandu"}


def tokens(name):
    return {w for w in re.findall(r"[a-z0-9]+", name.lower().replace("coca-cola", "coke")) if w not in _STOP and len(w) > 2}


def norm_key(name, day):
    return re.sub(r"[^a-z0-9]", "", name.lower())[:40] + "|" + day


def collect():
    now = dt.datetime.now(NPT)
    horizon = now + dt.timedelta(days=60)
    found = {}
    stats = []
    for src, url in SOURCES:
        page = fetch(url)
        if not page:
            stats.append(f"{url}: not reachable")
            continue
        n = 0
        for blob in re.findall(r'<script[^>]+type="application/ld\+json"[^>]*>(.*?)</script>', page, flags=re.S):
            try:
                data = json.loads(blob.strip())
            except Exception:
                continue
            for o in walk(data):
                n += 1
                name = re.sub(r"\s+", " ", H.unescape(str(o.get("name", "")))).strip()
                st = when(o.get("startDate"))
                if not name or not st:
                    continue
                start, timed = st
                en = when(o.get("endDate"))
                end = en[0] if en else start
                if end < now - dt.timedelta(hours=3) or start > horizon:
                    continue
                loc = o.get("location") or {}
                locs = loc if isinstance(loc, list) else [loc]
                venue = ""
                place_text = ""
                for l in locs:
                    if isinstance(l, dict):
                        venue = venue or re.sub(r"\s+", " ", H.unescape(str(l.get("name", "")))).strip()
                        place_text += " " + text(l)
                    else:
                        place_text += " " + str(l)
                desc = re.sub(r"\s+", " ", text(o.get("description", "")))[:600]
                place = f" {venue} {place_text} ".lower()
                hay = f" {name} {place} ".lower()
                mode = str(o.get("eventAttendanceMode", "")).lower()
                if "online" in mode and "mixed" not in mode:
                    continue
                city = city_of(f" {venue} ".lower(), f" {name} ".lower(), f" {place_text} ".lower(), f" {desc} ".lower())
                if not city:
                    continue  # online, or the place can't be told
                full = f" {name} {desc} ".lower()
                if any(w in full for w in CLOSED):
                    continue
                if has(TRIPS, f" {name} ".lower()):
                    continue
                status = str(o.get("eventStatus", "")).lower()
                if "cancel" in status:
                    continue
                day = start.date().isoformat()
                k = norm_key(name, day)
                ev = found.get(k)
                if ev is None:  # same day and mostly the same words = the same event
                    tk = tokens(name)
                    for k2, e2 in found.items():
                        if e2["start"][:10] == day:
                            t2 = tokens(e2["title"])
                            if tk and t2 and len(tk & t2) / len(tk | t2) >= 0.5:
                                ev = e2
                                break
                link = o.get("url") or url
                if isinstance(link, list):
                    link = link[0]
                if ev:
                    if src not in ev["sources"]:
                        ev["sources"].append(src)
                    ev["price"] = ev["price"] or price(o)
                    ev["venue"] = ev["venue"] or venue
                    continue
                found[k] = {
                    "title": name[:140],
                    "start": start.isoformat(),
                    "end": end.isoformat(),
                    "timed": timed,
                    "venue": venue[:100],
                    "city": city,
                    "price": price(o),
                    "category": category(name, desc),
                    "desc": desc if len(desc) <= 300 else desc[:300].rsplit(" ", 1)[0] + "…",
                    "url": str(link)[:300],
                    "sources": [src],
                }
        stats.append(f"{url}: {n} events in page data")
    events = sorted(found.values(), key=lambda e: e["start"])
    return events, stats


def main():
    events, stats = collect()
    out = os.path.join(ROOT, "events.json")
    try:
        prev = json.load(open(out, encoding="utf-8"))
    except Exception:
        prev = {"events": []}
    reachable = [s for s in stats if "not reachable" not in s]
    if not reachable:
        print("no source reachable; keeping previous list")
        events = prev.get("events", [])
    new = {"events": events, "sources": stats}
    if not os.path.exists(out) or json.dumps(prev.get("events"), sort_keys=True) != json.dumps(events, sort_keys=True):
        new["updated"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        json.dump(new, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("events.json:", len(events), "events")
    else:
        print("events: no change")
    for s in stats:
        print(" ", s)


if __name__ == "__main__":
    sys.exit(main())
