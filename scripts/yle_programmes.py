"""Public channel schedule fallback. Yle does not offer a public programme API.
Only dated factual broadcast metadata from the public Telsu guide is retained.
No media, programme descriptions or private API calls.
"""
from datetime import datetime, timedelta
from html import unescape
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import tv_programmes as t

CHANNELS = {"yle1":"Yle TV1", "yle2":"Yle TV2", "yleareena":"Yle Areena"}
BASE = "https://www.telsu.fi/"
FIELDS = ("tv", "tv_time", "tv_url", "tv_access", "tv_source", "tv_studio_time", "tv_antenna")


def plain(s):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", s)).split())


def parse_telsu(html, day, slug):
    expected = BASE + day.replace("-", "") + "/" + slug
    canonical = re.search(r'<link[^>]*rel="canonical"[^>]*href="([^"]+)"', html)
    if not canonical or canonical[1] != expected:
        raise ValueError("unverified programme day/channel")
    cards = re.split(r'<div class="dets stat"[^>]*>', html)[1:]
    if not cards:
        raise ValueError("no programme cards")
    rows = []
    for card in cards:
        title = re.search(r'<h2[^>]*><b>(.*?)</b>', card, re.S)
        meta = re.search(r'<div class="meta">(.*?)</div>', card, re.S)
        desc = re.search(r'<div class="t">(.*?)</div>', card, re.S)
        if not title or not meta or not desc or f'rel="{slug}"' not in meta[1]:
            continue
        if not re.search(r'<span class="cr">(?:Talviurheilu|Jalkapallo|Jääkiekko)</span>', desc[1], re.I):
            continue
        if "badge-re" in meta[1] or "badge-re" in desc[1]:
            continue
        times = re.search(r'(\d{1,2}\.\d{2})\s*-\s*(\d{1,2}\.\d{2})', plain(meta[1]))
        if not times or t.time_minutes(times[1]) is None:
            continue
        title, desc = plain(title[1]), plain(desc[1])
        txt=t.norm(title+" "+desc)
        if re.search(r"\b(uusinta|kooste|kohokohta\w*|tallenne|replay|highlights)\b",txt):
            continue
        rows.append(dict(title=title,desc=desc,start=times[1],end=times[2],live=True,channel=CHANNELS[slug],url=expected))
    return rows


def fetch(day, slug):
    url = BASE + day.replace("-", "") + "/" + slug
    req = urllib.request.Request(url, headers={"User-Agent":"Urheilu-PWA/3.4 (public TV schedules)"})
    with urllib.request.urlopen(req,timeout=12) as res:
        data=res.read(1_500_000).decode("utf-8")
    return parse_telsu(data, day, slug)


def match(e, row, day):
    dt=t.event_dt(e)
    m=t.time_minutes(row["start"])
    if not dt or dt.date().isoformat()!=day or m is None or not -5 <= dt.hour*60+dt.minute-m <= 60:
        return False
    if e.get("sport")!="winter":
        return t.team_match(e,row)
    title=t.norm(e.get("title"))
    sub=t.norm(e.get("sub"))
    label=t.norm(row["title"]+" "+row["desc"])
    venue=t.norm(re.split(r"\s*\(|,|\s+[–—]",e.get("venue") or e.get("sub") or "",maxsplit=1)[0])
    if not t.contains(label,venue):
        return False
    pg=t.gender(label)
    gmatch=re.match(r"^\[(W/M|M/W|W|M)\]",e.get("title",""))
    eg=("wm" if "/" in gmatch[1] else gmatch[1].lower()) if gmatch else "w" if "women s" in title else "m" if "men s" in title else ""
    if not eg or pg!=eg:
        return False
    if "makihyppy" in sub:
        if not t.contains(label,"makihypyn") or t.stage(title)!=t.stage(label,True):
            return False
        hs=re.search(r"\bhs\s*(\d+)\b",title)
        if not hs:
            return False
        return bool(re.search(r"\bsuurma\w*\b",label)) if int(hs[1])>=110 else bool(re.search(r"\bnormaalima\w*\b",label))
    if e.get("kind")=="ibu":
        if not t.contains(label,"ampumahiihdon"):
            return False
        rules=[("mass start",r"\byhteislaht\w*\b"),("pursuit",r"\btakaa ajo\w*\b"),("sprint",r"\bpika(matka|kilpailu)\w*\b"),("individual",r"\bnormaalimatka\w*\b"),("relay",r"\bviesti\w*\b")]
        return any(t.contains(title,kind) and re.search(pat,label) for kind,pat in rules)
    # For other winter sports reuse the stricter Viaplay title-based matcher:
    # older Yle titles often miss venue, gender or round, so leave unconfirmed when uncertain.
    return t.winter_match(e, row)


def collect(events, now, previous):
    today=now.astimezone(t.TZ).date()
    prev=previous or {}
    dates=sorted({dt.date().isoformat() for e in events if e.get("sport") in ("winter","football","nhl") for dt in [t.event_dt(e)] if dt and today<=dt.date()<today+timedelta(days=7)})
    out={}
    def one(job):
        day,slug=job
        key=day+"/"+slug
        cached=prev.get(key)
        try:
            if cached and now-datetime.fromisoformat(cached["checked"])<timedelta(hours=6):
                return key,cached
        except (ValueError,TypeError,KeyError):
            pass
        try:
            rows=fetch(day,slug)
            claims={}
            for row in rows:
                matches=[e for e in events if match(e,row,day)]
                if len(matches)==1:
                    e=matches[0]
                    if e.get("uid"):
                        claims.setdefault(e["uid"],set()).add(row["start"])
            found=[]
            for uid,times in claims.items():
                if len(times)==1:
                    found.append(dict(uid=uid, tv=CHANNELS[slug], tv_time=next(iter(times)), tv_url=BASE+day.replace("-","")+"/"+slug,tv_access="free",tv_source="Telsun julkaistu Yle-ohjelmatieto"))
            return key,dict(checked=now.isoformat(),found=found)
        except Exception as exc:
            print("Yle TV guide",key,str(exc)[:100],flush=True)
            try:
                if cached and now-datetime.fromisoformat(cached["checked"])<timedelta(hours=24):
                    return key,cached
            except (ValueError,TypeError,KeyError):
                pass
            return key,None
    with ThreadPoolExecutor(max_workers=2) as pool:
        out={key:v for key,v in pool.map(one,[(d,s) for d in dates for s in CHANNELS]) if v is not None}
    return out


def apply(events, data):
    by_uid={e.get("uid"):e for e in events if e.get("uid")}
    matches={}
    for v in data.values():
        for info in v.get("found",[]):
            matches.setdefault(info["uid"],[]).append({k:info[k] for k in FIELDS if k in info})
    for uid,infos in matches.items():
        e=by_uid.get(uid)
        if not e:
            continue
        infos=sorted(infos,key=lambda r:(t.time_minutes(r["tv_time"]),r["tv"]=="Yle Areena"))
        primary=infos[0]
        if e.get("tv_confirmed") and e.get("tv_access")=="free":
            # Keep the already verified free channel and add independently timed Yle options.
            t.apply_metadata(e,{"tv_alternatives":[*(e.get("tv_alternatives") or []),*infos]}, e.get("tv_programme") or "yle-guide")
        else:
            extras=infos[1:]
            if e.get("tv_confirmed") and e.get("tv_access")=="paid":
                extras.append({k:e[k] for k in FIELDS if k in e})
            for key in ("tv_studio_time","tv_antenna","tv_free_url","tv_paid_url","tv_checked"):
                e.pop(key,None)
            t.apply_metadata(e,{**primary,"tv_confirmed":True,"tv_alternatives":extras},"yle-guide")
