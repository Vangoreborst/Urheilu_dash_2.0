#!/usr/bin/env python3
"""Urheilu-dashboard (Pydroid 3 + Chrome). Ei vaadi asennettavia paketteja.
Käynnistys: aja tiedosto -> avaa Chromessa http://127.0.0.1:8765
Chromessa: valikko (⋮) -> "Asenna sovellus" (tai sivun "Asenna"-painike).

Omat tapahtumat: muokkaa omat_tapahtumat.json. Automaattiset kalenterisyötteet (ICS): lahteet.json. Kelvolliset sport-arvot:
rally, athletics, winter, f23, endurance, dakar, fin_nt, fin_u21, fin_u17
"""
import json, os, re, time, math, zlib, struct, threading, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

PORT = int(os.environ.get("PORT", 8765))  # pilvipalvelu antaa portin ympäristömuuttujana
CLOUD = "PORT" in os.environ
HERE = os.path.dirname(os.path.abspath(__file__))
MANUAL_FILE = os.path.join(HERE, "omat_tapahtumat.json")
TTL = 120  # oletusvälimuisti 2 min (live-tulokset)
_cache, _lock = {}, threading.Lock()

# Seurasarjat (ESPN-sarjakoodit)
LEAGUES = {
    "eng.1": "Valioliiga", "ger.1": "Bundesliga", "uefa.champions": "Mestarien liiga",
    "uefa.europa": "Eurooppa-liiga", "uefa.europa.conf": "Konferenssiliiga", "fin.1": "Veikkausliiga",
    "esp.1": "La Liga", "ita.1": "Serie A", "fra.1": "Ligue 1", "eng.2": "Championship",
    "swe.1": "Allsvenskan", "ita.2": "Serie B", "ger.2": "2. Bundesliga", "fra.2": "Ligue 2", "esp.2": "La Liga 2",
}
# Maajoukkuekilpailut (ESPN). Avain -> (slug, nimi)
NAT = {
    "nl": ("uefa.nations", "Nations League"), "euroq": ("uefa.euroq", "EM-karsinta"),
    "wcq": ("fifa.worldq.uefa", "MM-karsinta"), "euro": ("uefa.euro", "EM-kisat"),
    "wc": ("fifa.world", "MM-kisat"), "friendly": ("fifa.friendly", "Maaottelu"),
}
NAT_CAT = {"nl": "nt_nl", "euroq": "nt_euroq", "wcq": "nt_wcq", "euro": "nt_euro", "wc": "nt_wc"}
GROUPED = {"nl", "euroq", "wcq"}  # kilpailut, joissa on lohkot -> "Suomen lohkon pelit"
LONG = {"euro", "wc"}             # kaukana tulevaisuudessa -> pidempi hakuikkuna
ALLOWED_SLUGS = set(LEAGUES) | {v[0] for v in NAT.values()}
SAFE = re.compile(r"^[\w.\-]{0,40}$")

FI = {"Finland": "Suomi", "Belarus": "Valko-Venäjä", "Spain": "Espanja", "Germany": "Saksa", "France": "Ranska",
      "England": "Englanti", "Italy": "Italia", "Netherlands": "Hollanti", "Belgium": "Belgia", "Sweden": "Ruotsi",
      "Norway": "Norja", "Denmark": "Tanska", "Estonia": "Viro", "Lithuania": "Liettua", "Poland": "Puola",
      "Czechia": "Tšekki", "Czech Republic": "Tšekki", "Hungary": "Unkari", "Austria": "Itävalta",
      "Switzerland": "Sveitsi", "Croatia": "Kroatia", "Greece": "Kreikka", "Turkey": "Turkki", "Türkiye": "Turkki",
      "Ukraine": "Ukraina", "Russia": "Venäjä", "Scotland": "Skotlanti", "Northern Ireland": "Pohjois-Irlanti",
      "Republic of Ireland": "Irlanti", "Ireland": "Irlanti", "Iceland": "Islanti", "Kazakhstan": "Kazakstan",
      "Luxembourg": "Luxemburg", "Cyprus": "Kypros", "Bosnia and Herzegovina": "Bosnia ja Hertsegovina",
      "North Macedonia": "Pohjois-Makedonia", "Faroe Islands": "Färsaaret", "United States": "Yhdysvallat",
      "Brazil": "Brasilia", "Argentina": "Argentiina", "Japan": "Japani", "Mexico": "Meksiko", "Azerbaijan": "Azerbaidžan"}
fi = lambda n: FI.get(n, n)

def get_json(url, ttl=TTL):
    now = time.time()
    with _lock:
        hit = _cache.get(url)
        if hit and now - hit[0] < hit[2]:
            return hit[1]
    req = urllib.request.Request(url, headers={"User-Agent": "urheilu-dashboard/2.0"})
    with urllib.request.urlopen(req, timeout=12) as r:
        data = json.loads(r.read().decode("utf-8"))
    with _lock:
        if len(_cache) > 500:  # siivotaan vanhentuneet
            for k in [k for k, v in _cache.items() if now - v[0] >= v[2]]:
                _cache.pop(k, None)
        _cache[url] = (now, data, ttl)
    return data

# Lähetysoikeudet Suomessa (kausi 2026-27, tarkista ajantasaisuus tilaajapalvelusta)
TV = {"f1": "Viaplay", "nhl": "Viaplay", "eng.1": "Viaplay", "ger.1": "Viaplay", "fra.1": "Viaplay",
      "eng.2": "Viaplay", "uefa.europa": "Viaplay", "uefa.champions": "MTV Katsomo+ (osa MTV3)",
      "ita.1": "MTV Katsomo+", "swe.1": "MTV Katsomo+", "fin.1": "Ruutu+ (osa Yle)",
      "esp.1": "tarkista", "uefa.europa.conf": "tarkista", "tennis": "tarkista",
      "rally": "MTV Katsomo+ / Yle Areena (tarkista)", "athletics": "Yle / MTV Katsomo+ (tarkista)",
      "winter": "Yle / Viaplay / MTV Katsomo+ (tarkista)",
      "golf": "Viaplay (tarkista)", "f23": "Viaplay (tarkista)", "endurance": "Eurosport / HBO Max (tarkista)",
      "dakar": "tarkista", "fin_nt": "Yle (tarkista)", "fin_u21": "Yle (Areena)", "fin_u17": "tarkista"}
DUR = {"football": 125, "nhl": 170, "f1": 120}  # lähetyksen arvioitu kesto minuutteina

def ev(sport, title, sub, start, end=None, src="", **kw):
    tv = kw.pop("tv", None) or TV.get(kw.get("key") or sport, "")
    dur = kw.pop("dur", None)
    d = {"sport": sport, "title": title, "sub": sub, "start": start, "end": end, "src": src,
         "tv": tv, "dur": DUR.get(sport, 0) if dur is None else dur}
    d.update(kw)
    return d

def espn_range(url, d0, d1):
    """Hakee ESPN:stä päiväväliltä. Jos haku kerralla epäonnistuu, pilkotaan pienempiin osiin."""
    if "/soccer/" in url:
        # ESPN soccer accepts YYYYMM queries even when date ranges fail.
        months=[]
        day=d0.replace(day=1)
        while day<=d1:
            months.append(day)
            day=(day.replace(day=28)+timedelta(days=4)).replace(day=1)
        events=[]
        for m in months:
            j=get_json(f"{url}?dates={m:%Y%m}&limit=400")
            events.extend(e for e in j.get("events",[]) if d0.isoformat()<=e["date"][:10]<=d1.isoformat())
        return {"events":events}
    try:
        return get_json(f"{url}?dates={d0:%Y%m%d}-{d1:%Y%m%d}&limit=400")
    except Exception as e:
        err = e
    span = (d1 - d0).days
    if span > 200:
        raise err
    step = 14 if span > 30 else 1
    evs, day, ok = [], d0, False
    while day <= d1:
        end = min(day + timedelta(days=step - 1), d1)
        rng = f"{day:%Y%m%d}" if step == 1 else f"{day:%Y%m%d}-{end:%Y%m%d}"
        try:
            evs += get_json(f"{url}?dates={rng}&limit=400").get("events", []); ok = True
        except Exception as e:
            err = e
        day = end + timedelta(days=1)
    if not ok:
        raise err
    return {"events": evs}

def parse_match(e):
    comp = sorted(e["competitions"][0]["competitors"], key=lambda c: c.get("homeAway") != "home")
    if len(comp) < 2:
        return None
    names = [c["team"]["displayName"] for c in comp]
    state = e.get("status", {}).get("type", {}).get("state", "pre")
    sc = f'{comp[0].get("score","")}–{comp[1].get("score","")}' if state != "pre" else ""
    return names, state, sc

def country(a):
    f=a.get('flag') or {}
    return str(f.get('alt') or a.get('citizenship') or a.get('nationality') or '')

def is_fin(value):
    return str(value or '').strip().lower() in {'fin','finland','finnish','suomi','fi'}

def soccer_goals(e):
    co=e['competitions'][0]
    if 'details' not in co:return None
    teams={str(x['team']['id']):x['team']['displayName'] for x in co.get('competitors',[])}
    rows=[]
    for x in co['details'] or []:
        if not x.get('scoringPlay') or x.get('shootout'):continue
        a=next(iter(x.get('athletesInvolved') or []),{}); name=a.get('displayName') or a.get('fullName')
        if not name:continue
        team=teams.get(str(x.get('team',{}).get('id')),'')
        finn=is_fin(country(a)) or (is_fin(team) and not x.get('ownGoal'))
        rows.append(dict(name=name,athlete_id=str(a.get('id','')),clock=x.get('clock',{}).get('displayValue',''),team=fi(team),fin=finn,note='oma maali' if x.get('ownGoal') else 'rangaistuspotku' if x.get('penaltyKick') else ''))
    return {'type':'goals','source':'ESPN','rows':rows,'complete':bool(rows) or all(str(x.get('score'))=='0' for x in co.get('competitors',[]))}

def f1():
    d = get_json("https://api.jolpi.ca/ergast/f1/current.json", 6 * 3600)
    out = []
    keys = [("FirstPractice", "Harjoitus 1", "fp1", 60), ("SecondPractice", "Harjoitus 2", "fp2", 60), ("ThirdPractice", "Harjoitus 3", "fp3", 60), ("Qualifying", "Aika-ajo", "q", 70), ("SprintQualifying", "Sprint-aika-ajo", "sq", 60),
            ("SprintShootout", "Sprint-aika-ajo", "sq", 60), ("Sprint", "Sprint", "sprint", 60)]
    for r in d["MRData"]["RaceTable"]["Races"]:
        base = dict(kind="f1", round=r["round"], src="Jolpica F1")
        for k, label, ses, dur in keys:
            if k in r:
                out.append(ev("f1", r["raceName"], label, r[k]["date"] + ("T" + r[k]["time"] if r[k].get("time") else ""), session=ses, dur=dur, **base))
        out.append(ev("f1", r["raceName"], "Kilpailu", r["date"] + ("T" + r["time"] if r.get("time") else ""), session="race", dur=125, **base))
    return out

def nhl(d0, d1):
    out, seen = [], set()
    day = d0
    while day <= d1 + timedelta(days=1):
        j = get_json("https://api-web.nhle.com/v1/schedule/" + day.isoformat(), 300)
        for w in j.get("gameWeek", []):
            for g in w.get("games", []):
                if g["id"] in seen:
                    continue
                seen.add(g["id"])
                a, h = g["awayTeam"], g["homeTeam"]
                an = a.get("commonName", {}).get("default") or a["abbrev"]
                hn = h.get("commonName", {}).get("default") or h["abbrev"]
                st = {"FUT": "pre", "PRE": "pre", "LIVE": "in", "CRIT": "in", "OFF": "post", "FINAL": "post"}.get(g.get("gameState"), "unknown")
                sc = f'{a["score"]}–{h["score"]}' if st != "pre" and "score" in a else ""
                out.append(ev("nhl", f"{an} @ {hn}", "NHL", g["startTimeUTC"], src="NHL Web API", kind="nhl", id=g["id"], state=st, score=sc, teams=[{"name":an,"logo":a.get("logo",""),"abbr":a["abbrev"]},{"name":hn,"logo":h.get("logo",""),"abbr":h["abbrev"]}],season=g.get("season"), url="https://www.nhl.com/gamecenter/"+str(g["id"])))
        day += timedelta(days=7)
    return out

def club(slug, d0, d1):
    j = espn_range(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard", d0, d1)
    out, seen = [], set()
    for e in j.get("events", []):
        if e["id"] in seen:
            continue
        seen.add(e["id"])
        m = parse_match(e)
        if not m:
            continue
        names, state, sc = m
        out.append(ev("football", " – ".join(names), LEAGUES[slug], e["date"], src="ESPN", key=slug, kind="football",
                      id=e["id"], slug=slug, state=state, score=sc, result=soccer_goals(e) if state in ("post","in") else None, teams=[{"name":c["team"]["displayName"],"id":c["team"].get("id"),"logo":c["team"].get("logo","")} for c in sorted(e["competitions"][0]["competitors"], key=lambda c:c.get("homeAway")!="home")], status=e.get("status",{}).get("type",{}).get("shortDetail",""), url=next((x.get("href") for x in e.get("links",[]) if x.get("href")), "")))
    return out

def nat_comp(key, d0, d1):
    """Maajoukkuekilpailu. Jokaiselle ottelulle lasketaan luokat (cats):
    fin_nt = Suomen peli, fin_grp = Suomen lohkon peli, nt_* = kilpailun kaikki pelit."""
    slug, name = NAT[key]
    j = espn_range(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard", d0, d1)
    games, seen, group = [], set(), set()
    for e in j.get("events", []):
        if e["id"] in seen:
            continue
        seen.add(e["id"])
        m = parse_match(e)
        if not m:
            continue
        isfin = any("Finland" in n for n in m[0])
        if isfin:
            group.update(m[0])  # Suomen vastustajat + Suomi = Suomen lohko
        games.append((e, m, isfin))
    out = []
    for e, (names, state, sc), isfin in games:
        if key == "friendly" and not isfin:
            continue
        cats = []
        if isfin:
            cats.append("fin_nt")
        if key in GROUPED and all(n in group for n in names):
            cats.append("fin_grp")
        if key in NAT_CAT:
            cats.append(NAT_CAT[key])
        if not cats:
            continue
        tv = ("Yle" if key == "nl" else "Yle (tarkista)") if isfin and key != "friendly" else ("Yle / MTV (tarkista)" if isfin else "tarkista")
        out.append(ev("football", " – ".join(fi(n) for n in names), name, e["date"], src="ESPN", kind="football",
                      id=e["id"], slug=slug, state=state, score=sc, result=soccer_goals(e) if state in ("post","in") else None, cats=cats, tv=tv, status=e.get("status",{}).get("type",{}).get("shortDetail",""), teams=[{"name":fi(c["team"]["displayName"]),"id":c["team"].get("id"),"logo":c["team"].get("logo","")} for c in sorted(e["competitions"][0]["competitors"], key=lambda c:c.get("homeAway")!="home")], url=next((x.get("href") for x in e.get("links",[]) if x.get("href")), "")))
    return out

def tennis(d0, d1):
    out=[]
    for tour in ('atp','wta'):
        j=espn_range(f'https://site.api.espn.com/apis/site/v2/sports/tennis/{tour}/scoreboard',d0,d1)
        for e in j.get('events',[]):
            name=e.get('name','Turnaus'); out.append(ev('tennis',name,tour.upper(),e['date'],e.get('endDate'),src='ESPN',allday=True))
            for group in e.get('groupings',[]):
                for co in group.get('competitions',[]):
                    st=co.get('status',{}).get('type',{}).get('state'); cs=co.get('competitors') or []
                    if len(cs)!=2 or not co.get('date') or co['date'][:10]<d0.isoformat():continue
                    if not all(x.get('athlete',{}).get('displayName') for x in cs):continue
                    if st not in ('post','in') and (not co.get('timeValid') or co['date'][:10]>(date.today()+timedelta(days=14)).isoformat()):continue
                    # Preserve side order and per-set score; no assumed rank.
                    cs=sorted(cs,key=lambda x:x.get('homeAway')!='home')
                    rows=[dict(name=x['athlete']['displayName'],country=country(x['athlete']),fin=is_fin(country(x['athlete'])),sets=' '.join(str(int(v['value'])) for v in x.get('linescores',[]) if isinstance(v.get('value'),(int,float))),winner=x.get('winner',False)) for x in cs]
                    result=dict(type='tennis',source='ESPN',rows=rows) if st in ('post','in') and any(x['sets'] for x in rows) else None
                    score='–'.join(str(sum(bool(v.get('winner')) for v in x.get('linescores',[]))) for x in cs) if result else ''
                    out.append(ev('tennis',' – '.join(x['name'] for x in rows),tour.upper()+' · '+name,co['date'],src='ESPN',id=co['id'],state=st or 'pre',score=score,result=result,fin_athletes=[x['name'] for x in rows if x['fin']],fin_source='ESPN ottelupari',fin_list_complete=all(bool(x['country']) for x in rows),url='https://www.espn.com/tennis/scoreboard'))
    return out

def golf(d0, d1):
    out,err=[],None
    for tour,name in (('pga','PGA Tour'),('eur','DP World Tour'),('lpga','LPGA')):
        try:j=espn_range(f'https://site.api.espn.com/apis/site/v2/sports/golf/{tour}/scoreboard',d0,d1)
        except Exception as e:err=e;continue
        for e in j.get('events',[]):
            st=e.get('status',{}).get('type',{}).get('state','pre'); co=next(iter(e.get('competitions',[])),{}); rows=[]
            # ESPN order is leaderboard order, not necessarily tied rank. Derive tied rank only for numeric equal scores, excluding unclassified entries.
            entries=sorted(co.get('competitors',[]),key=lambda x:x.get('order',999999)); ranks={}; entrants=[]
            for x in entries:
                a=x.get('athlete',{}); nm=a.get('displayName'); sc=str(x.get('score','')); order=x.get('order'); nat=country(a)
                if nm and is_fin(nat):entrants.append(nm)
                if not nm or not sc:continue
                rank=None
                if re.fullmatch(r'[+-]?\d+|E',sc) and isinstance(order,int) and order>0:
                    rank=ranks.setdefault(sc,order)
                if (rank is not None and rank<=10) or is_fin(nat):rows.append(dict(rank=rank,name=nm,country=nat,fin=is_fin(nat),value=sc,medal=False))
            result=dict(type='rank',source='ESPN · tulosjärjestys',rows=rows,final=st=='post') if rows and st in ('post','in') else None
            out.append(ev('golf',e.get('name','Turnaus'),name,e['date'],e.get('endDate'),src='ESPN',allday=True,state=st,result=result,fin_athletes=entrants,fin_source='ESPN kilpailijalista',url='https://www.espn.com/golf/leaderboard'))
    if not out and err:raise err
    return out

def detail(q):
    g = lambda k: q.get(k, [""])[0]
    if not all(SAFE.match(g(k)) for k in ("kind", "id", "slug", "round", "session")):
        return {"lines": ["Virheellinen pyyntö."]}
    kind, lines = g("kind"), []
    if kind == "football":
        if g("slug") not in ALLOWED_SLUGS:
            return {"lines": ["Virheellinen pyyntö."]}
        j = get_json(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{g('slug')}/summary?event={g('id')}", 60)
        v = j.get("gameInfo", {}).get("venue", {}).get("fullName")
        if v: lines.append("Paikka: " + v)
        for k in j.get("keyEvents", []):
            if any(x in k.get("type", {}).get("text", "") for x in ("Goal", "Card", "Penalty")):
                lines.append(f'{k.get("clock", {}).get("displayValue", "")} {k.get("shortText") or k.get("text", "")}')
    elif kind == "nhl":
        j = get_json(f"https://api-web.nhle.com/v1/gamecenter/{g('id')}/landing", 60)
        v = j.get("venue", {}).get("default")
        if v: lines.append("Paikka: " + v)
        for per in j.get("summary", {}).get("scoring", []):
            for gl in per.get("goals", []):
                nm = gl.get("name", {}).get("default") or gl.get("lastName", {}).get("default", "")
                lines.append(f'{per["periodDescriptor"]["number"]}. erä {gl.get("timeInPeriod", "")} {gl.get("teamAbbrev", {}).get("default", "")} {nm} ({gl.get("awayScore")}–{gl.get("homeScore")})')
    elif kind == "f1":
        ses = g("session")
        ep = {"q": ("qualifying", "QualifyingResults"), "sprint": ("sprint", "SprintResults"), "race": ("results", "Results")}.get(ses)
        if ep:
            j = get_json(f"https://api.jolpi.ca/ergast/f1/current/{g('round')}/{ep[0]}.json", 300)
            rs = j["MRData"]["RaceTable"]["Races"]
            for r in (rs[0].get(ep[1], []) if rs else [])[:20]:
                t = r.get("Time", {}).get("time") or r.get("Q3") or r.get("Q2") or r.get("Q1") or r.get("status", "")
                lines.append(f'{r["position"]}. {r["Driver"]["familyName"]} – {r["Constructor"]["name"]}  {t}')
    return {"lines": lines or ["Tuloksia tai lisätietoja ei ole vielä saatavilla."]}

