"""Conservative broadcast enrichment. Calendar times stay untouched.

The free Viaplay TV programme guide is read on each scheduled refresh.
Exact dated announcements supply paid and studio times where known.
No programme is inferred solely from broadcasting rights.
"""
import json
import re
import unicodedata
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Helsinki")
GUIDE = "https://viaplaytv.fi/ohjelmatiedot/"
FIELDS = ("tv", "tv_confirmed", "tv_time", "tv_url", "tv_access", "tv_antenna", "tv_studio_time", "tv_checked", "tv_source", "tv_free_url", "tv_paid_url", "tv_alternatives")


def norm(s):
    s = unicodedata.normalize("NFKD", str(s or ""))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", "".join(c for c in s.lower() if not unicodedata.combining(c))).split())


def contains(hay, needle):
    return bool(needle and f" {needle} " in f" {hay} ")


def time_minutes(s):
    m = re.fullmatch(r"(\d{1,2})[:.](\d{2})", s or "")
    if not m or int(m[1]) > 23 or int(m[2]) > 59:
        return None
    return int(m[1]) * 60 + int(m[2])


def event_dt(e):
    if e.get("allday") or len(e.get("start", "")) < 16:
        return None
    try:
        dt = datetime.fromisoformat(e["start"].replace("Z", "+00:00"))
        return (dt if dt.tzinfo else dt.replace(tzinfo=TZ)).astimezone(TZ)
    except (ValueError, KeyError, TypeError):
        return None


class GuideParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.dates, self.selected, self.rows = [], [], []
        self.row = None
        self.depth = 0
        self.field = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        cls = attrs.get("class", "").split()
        if tag == "a" and "date-tab" in cls:
            self.dates.append(attrs.get("data-date"))
            if "#ff0055" in attrs.get("style", "").lower() or attrs.get("aria-current") == "date":
                self.selected.append(attrs.get("data-date"))
        if tag == "div" and "programslide" in cls:
            self.row = {"live": False, "antenna": False, "title": "", "desc": "", "time": ""}
            self.depth = 1
            self.field = None
            return
        if self.row is None:
            return
        if tag == "div":
            self.depth += 1
        if "live-tag" in cls:
            self.row["live"] = True
        if "dtt-tag" in cls:
            self.row["antenna"] = True
        if tag == "h5":
            self.field = "title"
        elif tag == "p" and "desc" in cls:
            self.field = "desc"
        elif tag == "p" and "time" in cls:
            self.field = "time"

    def handle_data(self, data):
        if self.row is not None and self.field:
            self.row[self.field] += data

    def handle_endtag(self, tag):
        if self.row is None:
            return
        if tag in ("p", "h5"):
            self.field = None
        if tag == "div":
            self.depth -= 1
            if self.depth == 0:
                row, self.row = self.row, None
                m = re.fullmatch(r"\s*(\d{1,2}:\d{2})\s*[–-]\s*(\d{1,2}:\d{2})\s*", row["time"])
                if row["title"].strip() and m and time_minutes(m[1]) is not None and time_minutes(m[2]) is not None:
                    row.update(start=m[1].zfill(5), end=m[2].zfill(5), title=row["title"].strip(), desc=row["desc"].strip())
                    row.pop("time")
                    self.rows.append(row)


def parse_page(html, day):
    parser = GuideParser()
    parser.feed(html)
    if parser.selected != [day] or not parser.rows:
        raise ValueError("EPG date or programme rows not verified")
    return parser.rows


def fetch_day(day):
    url = GUIDE + "?epg_date=" + day
    req = urllib.request.Request(url, headers={"User-Agent": "Urheilu-PWA/3.4 (public TV schedule)"})
    with urllib.request.urlopen(req, timeout=15) as response:
        html = response.read(2_000_000).decode("utf-8")
    return parse_page(html, day)


def gender(s):
    # Explicit Finnish programme gender only; mixed sprint is handled separately.
    men = bool(re.search(r"\b(miesten|miehet|m)\b", s))
    women = bool(re.search(r"\b(naisten|naiset|n)\b", s))
    return "wm" if men and women else "m" if men else "w" if women else ""


def stage(s, fi=False):
    if fi:
        return "qual" if re.search(r"\bkarsinta\w*\b", s) else "final"
    return "qual" if "quali" in s else "final"


def round_num(s, fi=False):
    m = re.search(r"\b([12])\s*kierros\b" if fi else r"\b([12])(?:st|nd) run\b", s)
    return m[1] if m else ""


def winter_match(e, row):
    t = norm(e.get("title"))
    sub = norm(e.get("sub"))
    title = norm(row["title"])
    text = norm(row["title"] + " " + row.get("desc", ""))
    venue = norm(re.split(r"\s*\(|,|\s+[–—]", e.get("venue", ""), maxsplit=1)[0])
    if not contains(title, venue):
        return False
    eg = re.match(r"^\[(W/M|M/W|W|M)\]", e.get("title", ""))
    g = "wm" if eg and "/" in eg[1] else eg[1].lower() if eg else ""
    pg = gender(title)
    if "alppihiihto" in sub:
        if not title.startswith("alppihiihdon") or not g or g != pg:
            return False
        pairs = (("giant slalom", "suurpujottelu"), ("slalom", "pujottelu"), ("super g", "supersuurpujottelu"), ("downhill", "syoksy"))
        kind = next((k for a, k in pairs if contains(t, a)), None)
        if not kind or not contains(title, kind):
            return False
        a, b = round_num(t), round_num(text, True)
        return a == b and (bool(a) or kind in ("supersuurpujottelu", "syoksy"))
    if "makihyppy" in sub:
        if not title.startswith("makihypyn") or not g or g != pg or stage(t) != stage(title, True):
            return False
        hs1 = re.search(r"\bhs\s*(\d+)\b", t)
        hs2 = re.search(r"\bhs\s*(\d+)\b", title)
        return bool(hs1 and hs2 and hs1[1] == hs2[1])
    if "maastohiihto" in sub:
        if not title.startswith("hiihdon") or not g:
            return False
        if pg != g and not (g == "wm" and pg == "" and contains(t, "sprint")):
            return False
        if contains(t, "sprint"):
            return contains(title, "sprintti") and stage(t) == stage(title, True) and (contains(t, "classic") and contains(title, "p") or contains(t, "free") and contains(title, "v"))
        dist = re.search(r"\b(\d+(?:\s+\d+)?)\s*km\b", t)
        if not dist or not re.search(r"\b" + re.escape(dist[1]) + r"\s*km\b", title):
            return False
        style = (contains(t, "classic") and contains(title, "p")) or (contains(t, "free") and contains(title, "v"))
        phase = (contains(t, "mass start") and contains(title, "yhteislahto")) or (contains(t, "pursuit") and contains(title, "takaa ajo")) or (contains(t, "interval start") and contains(title, "valiaikalahto"))
        return bool(style and phase)
    return False


def team_match(e, row):
    # Exact two team names, same sport and live listing; never match highlights/replays.
    names = [norm(t.get("name")) for t in (e.get("teams") or [])]
    title = norm(row["title"])
    if len(names) != 2 or names[0] == names[1] or not all(contains(title, n) for n in names):
        return False
    if e.get("sport") == "nhl":
        return title.startswith("nhl ")
    if e.get("sport") == "football":
        return any(contains(title, x) for x in ("valioliiga", "bundesliiga", "efl championship", "ligue 1", "la liga", "serie a", "mestaruussarja"))
    return False


def candidate(e, row, day):
    dt = event_dt(e)
    m = time_minutes(row["start"])
    if not dt or dt.date().isoformat() != day or m is None or not row.get("live"):
        return False
    # Some programme guides explicitly distinguish the prior day's replays.
    descdate = re.match(r"\s*(\d{1,2})\.(\d{1,2})\.(\d{4})\.", row.get("desc", ""))
    if descdate and f"{descdate[3]}-{int(descdate[2]):02d}-{int(descdate[1]):02d}" != day:
        return False
    delta = dt.hour * 60 + dt.minute - m
    if not -10 <= delta <= 90:
        return False
    return winter_match(e, row) if e.get("sport") == "winter" else team_match(e, row)


def apply_metadata(e, fields, source):
    if "tv_original" not in e:
        e["tv_original"] = {k:e[k] for k in FIELDS if k in e}
    e.update(fields)
    e["tv_programme"] = source


def reset(e):
    if not e.get("tv_programme"):
        return
    original = e.pop("tv_original", {})
    e.pop("tv_programme", None)
    for k in FIELDS:
        e.pop(k, None)
    e.update(original)


def apply_curated(events, entries):
    for entry in entries:
        day = entry["date"]
        matched = []
        for e in events:
            dt = event_dt(e)
            if not dt or dt.date().isoformat() != day or e.get("sport") != entry["sport"]:
                continue
            if norm(e.get("title")) != norm(entry["title"]):
                continue
            if entry.get("venue") and not contains(norm(e.get("venue")), norm(entry["venue"])):
                continue
            m = time_minutes(entry["fields"].get("tv_time"))
            if m is None or not -10 <= dt.hour*60 + dt.minute - m <= 90:
                continue
            matched.append(e)
        if len(matched) == 1:
            apply_metadata(matched[0], entry["fields"], "announcement")


def apply_free(events, days):
    for day, value in days.items():
        rows = value["rows"]
        claims = {}
        for i,row in enumerate(rows):
            matches = [e for e in events if candidate(e, row, day)]
            if len(matches) == 1:
                claims.setdefault(id(matches[0]), []).append((matches[0], i, row))
        for claim in claims.values():
            if len(claim) != 1:
                continue
            e,i,row = claim[0]
            prev = rows[i-1] if i else None
            studio = prev["start"] if prev and prev.get("live") and prev["end"] == row["start"] and norm(prev["title"]) == "viaplay talvi studio" and e.get("sport") == "winter" else None
            fields = dict(tv="Viaplay TV (maksuton)", tv_confirmed=True, tv_time=row["start"].replace(":", "."), tv_url=GUIDE+"?epg_date="+day, tv_free_url=GUIDE+"?epg_date="+day, tv_access="free", tv_antenna=row.get("antenna") is True, tv_source="Viaplay TV:n ohjelmaopas", tv_checked=value["checked"])
            if studio:
                fields["tv_studio_time"] = studio.replace(":", ".")
                fields["tv_antenna"] = bool(row.get("antenna") and prev.get("antenna"))
            # Preserve separately verified additional pay channels; free schedule supplies the current TV times.
            if e.get("tv_programme") == "announcement":
                previous = e.get("tv", "")
                if "Viaplay TV" in previous and e.get("tv_access") == "free":
                    fields["tv"] = previous
                    fields["tv_paid_url"] = e.get("tv_url")
            e.pop("tv_studio_time", None)
            apply_metadata(e, fields, "free-guide")


def enrich(sources, previous, now, entries_file):
    events = [e for v in sources.values() for e in v.get("events", [])]
    for e in events:
        reset(e)
    entries = json.loads(Path(entries_file).read_text(encoding="utf-8"))
    apply_curated(events, entries)
    today = now.astimezone(TZ).date()
    dates = [(today+timedelta(days=i)).isoformat() for i in range(7)]
    old = (previous or {}).get("days", {})
    def get(day):
        try:
            rows = fetch_day(day)
            # Retain sports schedule facts only, not descriptions or images for display.
            return day, {"rows": rows, "checked": now.isoformat()}
        except Exception as exc:
            print("Viaplay TV", day, str(exc)[:130], flush=True)
            v = old.get(day)
            try:
                if v and now - datetime.fromisoformat(v["checked"]) <= timedelta(hours=24):
                    return day, v
            except (TypeError, ValueError, KeyError):
                pass
            return day, None
    with ThreadPoolExecutor(max_workers=3) as pool:
        days = {day: v for day,v in pool.map(get, dates) if v is not None}
    apply_free(events, days)
    print("TV: verified", sum(e.get("tv_confirmed") is True for e in events), "free", sum(e.get("tv_access")=="free" for e in events), flush=True)
    # Cache only minimal matching fields; remove commentary/credits beyond round and date evidence.
    for value in days.values():
        value["rows"] = [r for r in value["rows"] if r.get("live") and re.match(r"^(alppihiihdon|makihypyn|hiihdon|viaplay talvi studio|nhl|valioliiga|bundesliiga|efl championship|ligue 1|la liga|serie a|mestaruussarja)\b", norm(r["title"]))]
        for row in value["rows"]:
            desc = row.get("desc", "")
            d = re.match(r"\s*\d{1,2}\.\d{1,2}\.\d{4}\.", desc)
            r = re.search(r"\b[12]\.\s*kierros\b", desc, re.I)
            row["desc"] = " ".join(x.group() for x in (d,r) if x)
    return {"days": days}
