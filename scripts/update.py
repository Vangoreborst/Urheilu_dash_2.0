"""Public data snapshots; runs locally and in GitHub Actions, no keys."""
import json, re, sys, os, hashlib
from pathlib import Path
from datetime import datetime, date, timedelta, timezone
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor
import providers as p
import tv_programmes
import yle_programmes
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'data/events.json'
now=datetime.now(timezone.utc)
today=now.astimezone(ZoneInfo('Europe/Helsinki')).date()
d0,d1=today-timedelta(days=14),today+timedelta(days=65)
def read(path, default):
    try:return json.loads(path.read_text(encoding='utf-8'))
    except (OSError,ValueError):return default
def ics_date(value, params):
    if re.fullmatch(r'\d{8}',value):return datetime.strptime(value,'%Y%m%d').date().isoformat()
    fmt='%Y%m%dT%H%M%S' if len(value.rstrip('Z'))==15 else '%Y%m%dT%H%M'
    dt=datetime.strptime(value.rstrip('Z'),fmt)
    tz=timezone.utc if value.endswith('Z') else ZoneInfo(params.get('TZID','Europe/Helsinki').strip('"'))
    return dt.replace(tzinfo=tz).astimezone(timezone.utc).isoformat()
def ics(feed):
    url=feed['url']
    req=p.urllib.request.Request(url,headers={'User-Agent':'Urheilu-PWA/2.0'})
    with p.urllib.request.urlopen(req,timeout=20) as r:raw=r.read(8_000_000).decode('utf-8-sig')
    if 'BEGIN:VCALENDAR' not in raw:raise ValueError('Ei ICS-kalenteri')
    raw=re.sub(r'\r?\n[ \t]','',raw)
    out=[]
    for block in re.findall(r'BEGIN:VEVENT\r?\n(.*?)END:VEVENT',raw,re.S):
        v={}
        for ln in block.splitlines():
            if ':' not in ln:continue
            key,value=ln.split(':',1); name,*pairs=key.split(';')
            v[name]=(value,dict(x.split('=',1) for x in pairs if '=' in x))
        if 'DTSTART' not in v or 'SUMMARY' not in v or v.get('STATUS',('',''))[0]=='CANCELLED':continue
        if 'RRULE' in v:continue
        a=ics_date(*v['DTSTART']); b=ics_date(*v['DTEND']) if 'DTEND' in v else None
        ad=len(a)==10
        if ad and b:b=(date.fromisoformat(b[:10])-timedelta(days=1)).isoformat()
        if (b or a)[:10]<d0.isoformat() or a[:10]>(today+timedelta(days=400)).isoformat():continue
        title=v['SUMMARY'][0].replace('\\,',',').replace('\\;',';').replace('\\n',' ')
        out.append(p.ev(feed['sport'],title,feed['name'],a,b,feed['name'],allday=ad,local=ad,url=v.get('URL',(feed.get('website',url),{}))[0],tv='Tarkista',venue=v.get('LOCATION',('',{}))[0].replace('\\,',',')))
    for e in out:
        # Rights are not a programme schedule; use a time-limited, clearly marked hint.
        if feed['sport']=='winter' and 'Snow-Online' in feed['name'] and 'Ampumahiihto' not in feed['name'] and '2026-10-01'<=e['start'][:10]<='2027-04-30':
            e.update(tv='Viaplay / Yle (tarkista)',tv_url='https://press.viaplaygroup.fi/post/ihan-kaikki-hiihdon-maailmancupit-ja-koko-tour-de-ski-yksinoikeu',tv_confirmed=False)
            if 'tour de ski' in e.get('venue','').lower() and '2027-01-01'<=e['start'][:10]<='2027-01-10':
                e.update(tv='Viaplay (tarkista lähetys)',tv_url='https://www.epressi.com/tiedotteet/media/joulunajan-huippu-urheilut-viaplaylla-tour-de-ski-yksinoikeudella-ja-nhlaa-seka-valioliigaa-parhaaseen-katseluaikaan.html')
        # One specifically verified programme/list; no propagation to other races or runs.
        if e['sport']=='winter' and e['start'][:10]=='2026-12-23' and 'madonna di campiglio' in e.get('venue','').lower() and '[M] Slalom' in e['title']:
            tv_url='https://www.telsu.fi/alppihiihdon-maailmancup-miesten-pujottelu-madonna-di-campiglio'
            if '1st run' in e['title']:
                e.update(tv='Viaplay TV (maksuton kanava)',tv_confirmed=True,tv_time='18.40',tv_url=tv_url,fin_athletes=['Eduard Hallberg','Jesper Pohjolainen','Salomo Sirviö'],fin_source='FIS: ensimmäisen kierroksen lähtölista 22.12.2026',fin_list_complete=True,fin_url='https://assets.fis-ski.com/DB/v2/download/competition-attachment/83411de3-5eb9-43d3-b585-b365c29dc31c.pdf')
            elif '2nd run' in e['title']:
                e.update(tv='Viaplay 1 Urheilu',tv_confirmed=True,tv_time='21.55',tv_url=tv_url)
    return out

def start_dt(e):
    dt=datetime.fromisoformat(e['start'].replace('Z','+00:00'))
    return dt if dt.tzinfo else dt.replace(tzinfo=ZoneInfo('Europe/Helsinki'))

def calendar_day(e):
    return start_dt(e).astimezone(ZoneInfo('Europe/Helsinki')).date()

def final_result(e):
    return bool((e.get('result') or {}).get('final'))

def combine_backup(sources, primary_name, backup_name):
    # The backup supplies uncovered dates, or replaces stale schedules on covered days.
    # Preserve official final results and never label calendar-only events as live results.
    primary=sources.get(primary_name,{}); backup=sources.get(backup_name,{})
    pp=primary.get('events',[]); bb=backup.get('events',[])
    if not bb:return
    if primary.get('status')!='ok' and backup.get('status')=='ok':
        days={calendar_day(e) for e in bb}
        pp=[e for e in pp if calendar_day(e) not in days or final_result(e)]
        primary['events']=pp
        final=[e for e in pp if final_result(e)]
        bb=[e for e in bb if not any(calendar_day(e)==calendar_day(x) and abs((start_dt(e)-start_dt(x)).total_seconds())<=1800 for x in final)]
    else:
        days={calendar_day(e) for e in pp}
        bb=[e for e in bb if calendar_day(e) not in days]
    backup['events']=bb
    backup['note']='Varakalenteri: käytössä '+str(len(bb))+' tapahtumaa; ei vahvistettuja tuloksia.'

def f1():
    out=p.f1()
    # next season calendar obtained from published API where available
    if today.month>=10:
        orig=p.get_json
        
        # no global monkeypatch: independently parse next season
        j=orig(f'https://api.jolpi.ca/ergast/f1/{today.year+1}.json',21600)
        for r in j['MRData']['RaceTable']['Races']:
            for key,lab,mins in [('FirstPractice','Harjoitus 1',60),('SecondPractice','Harjoitus 2',60),('ThirdPractice','Harjoitus 3',60),('SprintQualifying','Sprint-aika-ajo',60),('Sprint','Sprint',60),('Qualifying','Aika-ajo',70),('race','Kilpailu',125)]:
                x=r if key=='race' else r.get(key)
                if x:out.append(p.ev('f1',r['raceName'],lab,x['date']+('T'+x['time'] if x.get('time') else ''),src='Jolpica F1',dur=mins,round=r['round'],kind='f1',session={'race':'race','Qualifying':'q','Sprint':'sprint','SprintQualifying':'sq','FirstPractice':'fp1','SecondPractice':'fp2','ThirdPractice':'fp3'}[key],url='https://www.formula1.com/en/racing'))
    return out
def ibu():
    y=today.year-(today.month<7); season=f'{y%100:02}{(y+1)%100:02}'
    base='https://api.biathlonresults.com/modules/sportapi/api/'
    events=p.get_json(base+'Events?SeasonId='+season+'&Level=1')
    out=[]
    for e in events:
        if e['EndDate'][:10]<d0.isoformat() or e['StartDate'][:10]>d1.isoformat():continue
        races=p.get_json(base+'Competitions?EventId='+e['EventId'])
        for r in races:
            if not r.get('StartTime') or r.get('ScheduleStatus')=='CANCELLED':continue
            out.append(p.ev('winter','Ampumahiihto – '+r.get('ShortDescription',r['Description']),e['ShortDescription'],r['StartTime'],src='IBU Datacenter',kind='ibu',id=r['RaceId'],url='https://biathlonresults.com/',dur=0,tv='Yle / Yle Areena',tv_url='https://areena.yle.fi/1-3863007?t=tulevat-jaksot',tv_confirmed=False))
    return out
# Structured results. Never derive athletes' citizenship from names.
def rank_rows(rows):
    return [r for r in rows if (isinstance(r.get('rank'),int) and 1<=r['rank']<=10) or r.get('fin')]
def integer(v):
    try:return int(v)
    except (ValueError,TypeError):return None

def ibu_result(e):
    j=p.get_json('https://api.biathlonresults.com/modules/sportapi/api/Results?RaceId='+e['id'])
    if not j.get('IsResult') or j.get('Competition',{}).get('StatusText','').lower()!='final':return None
    rows=[]
    for r in j.get('Results',[]):
        # Relay team rows only; a competitor's leg is not the final team rank.
        if r.get('Leg') not in (None,0,'0',''):continue
        rank=integer(r.get('Rank')); nm=r.get('Name'); nat=r.get('Nat','')
        if not nm:continue
        value=r.get('Result') or r.get('IRM') or r.get('TotalTime') or ''
        rows.append(dict(rank=rank,name=nm,country=nat,fin=p.is_fin(nat),value=value,note=('Ammunta '+r['Shootings']) if r.get('Shootings') else '',medal=bool(rank and 1<=rank<=3)))
    return dict(type='rank',source='IBU Datacenter',rows=rank_rows(rows),final=True) if rows else None

def ibu_start(e):
    j=p.get_json('https://api.biathlonresults.com/modules/sportapi/api/Results?RaceId='+e['id'])
    if j.get('IsStartList') is not True or not j.get('Results'):return
    rows=j['Results']; names=sorted({r['Name'] for r in rows if r.get('Name') and p.is_fin(r.get('Nat'))})
    e.update(fin_athletes=names,fin_list_complete=all(bool(r.get('Nat')) for r in rows if r.get('Name')),fin_source='IBU Datacenter: julkaistu lähtölista',fin_url='https://biathlonresults.com/')
def f1_result(e):
    ep={'race':('results','Results'),'q':('qualifying','QualifyingResults'),'sprint':('sprint','SprintResults')}.get(e.get('session'))
    if not ep or not e.get('round'):return None
    j=p.get_json(f"https://api.jolpi.ca/ergast/f1/{e['start'][:4]}/{e['round']}/{ep[0]}.json")
    rs=j['MRData']['RaceTable']['Races']; rows=[]
    if not rs:return None
    # The season and round are authoritative; date can differ for qualifying and sprint.
    for r in rs[0].get(ep[1],[]):
        d=r['Driver']; nat=d.get('nationality',''); pos=integer(r.get('position')); classified=str(r.get('positionText',r.get('position',''))).isdigit()
        rows.append(dict(rank=pos if classified else None,name=(d.get('givenName','')+' '+d.get('familyName','')).strip(),country=nat,fin=p.is_fin(nat),value=r.get('Time',{}).get('time') or r.get('Q3') or r.get('Q2') or r.get('Q1') or r.get('status',''),note=r.get('Constructor',{}).get('name',''),medal=bool(classified and pos and pos<=3 and e['session'] in ('race','sprint'))))
    # Top 10 source-listed competitors include any non-classified top 10 positions.
    selected=[r for i,r in enumerate(rows) if i<10 or r['fin']]
    return dict(type='rank',source='Jolpica F1',rows=selected,final=True) if selected else None

def nhl_name(x):
    return (' '.join(x.get(k,{}).get('default','') for k in ('firstName','lastName')).strip() or x.get('name',{}).get('default',''))

def nhl_result(e,rosters):
    landing=p.get_json('https://api-web.nhle.com/v1/gamecenter/'+str(e['id'])+'/landing')
    # Roster birth country is a separate, clearly labelled signal, not citizenship.
    players={}
    for t in (landing.get('awayTeam',{}),landing.get('homeTeam',{})):
        players.update(rosters.get(t.get('abbrev'),{}))
    def fin(x):return players.get(x.get('playerId'),{}).get('birthCountry')=='FIN'
    goals=[]
    for per in landing.get('summary',{}).get('scoring',[]):
        pd=per.get('periodDescriptor',{}); period=pd.get('number'); label='JA' if pd.get('periodType')=='OT' else 'VL' if pd.get('periodType')=='SO' else (str(period)+'. erä' if period else '')
        for g in per.get('goals',[]):
            name=nhl_name(g)
            if not name:continue
            goals.append(dict(name=name,clock=' '.join((label,g.get('timeInPeriod',''))).strip(),team=g.get('teamAbbrev',{}).get('default',''),fin=fin(g),score=str(g.get('awayScore',''))+'–'+str(g.get('homeScore','')),assists=[dict(name=nhl_name(a),fin=fin(a)) for a in g.get('assists',[]) if nhl_name(a)]))
    stats=[]
    try:
        box=p.get_json('https://api-web.nhle.com/v1/gamecenter/'+str(e['id'])+'/boxscore')
        for side in ('awayTeam','homeTeam'):
            for group,entries in box.get('playerByGameStats',{}).get(side,{}).items():
                for x in entries:
                    if not fin(x):continue
                    goalie=group=='goalies'; value=(str(x.get('saveShotsAgainst',''))+' torj./lauk.') if goalie and x.get('saveShotsAgainst') else str(x.get('goals',0))+'+'+str(x.get('assists',0))+'='+str(x.get('points',0)) if not goalie else ''
                    stats.append(dict(name=nhl_name(players.get(x['playerId'],{})) or nhl_name(x),fin=True,team=box.get(side,{}).get('abbrev',''),value=value,note=('Pel aika '+str(x.get('toi',''))) if x.get('toi') else ''))
    except Exception as exc:print('NHL boxscore',e['id'],str(exc)[:100],flush=True)
    return dict(type='goals',source='NHL Web API',rows=goals,fin_players=stats,fin_note='NHL: Suomessa syntyneet pelaajat (syntymämaa, ei kansalaisuus).',complete=bool(goals) or e.get('score')=='0–0',roster_complete=all(rosters.get(t.get('abbrev')) for t in (landing.get('awayTeam',{}),landing.get('homeTeam',{}))),final=landing.get('gameState') in ('OFF','FINAL'))


# Dated public federation/team announcements (not an automatic FIS start-list API).
HIIHTO='https://hiihtoliitto.fi/suomen-joukkueet-tour-de-skille-ja-keski-euroopan-makiviikolle-nimetty-naisten-makihypyssa-historiallinen-ensimmainen-makiviikko/'
HIIHTO_SEASON='https://hiihtoliitto.fi/maastohiihdon-makihypyn-ja-yhdistetyn-a-maajoukkueet-nimetty-kaudelle-2026-2027/'
ALPINE='https://skisport.fi/uutiset/alppimaajoukkueet-kaudelle-2026-2027-on-nimetty/'
POKLJUKA='https://www.biathlon.fi/2026/12/18/joukkuevalinnat-maailmancupiin-pokljukaan/'
F1_SIGN='https://www.formula1.com/en/latest/article/cadillac-confirm-bottas-will-remain-with-the-team-in-2027.2FzTQfliXlMixOPFUMpPB4'
F2_SIGN='https://www.fiaformula2.com/en/latest/article/tuukka-taponen-steps-up-with-art-grand-prix-for-the-2027-season.hHDxuXhraxxhqj9KH2fpl'
WRC_SIGN='https://www.wrc.com/en/news/taenak-and-rovanperae-return-as-toyota-revives-celica-for-2027'
TOUR={'w':['Jasmi Joensuu','Johanna Matintalo','Hilla Niemelä','Vilma Nissinen','Tiia Olkkonen','Vilma Ryytty'],'m':['Ville Ahonen','Niko Anttola','Ristomatti Hakola','Petteri Koivisto','Emil Liekari','Remi Lindholm','Alexander Ståhlberg']}
JUMP={'w':['Sofia Mattila','Jenny Rautionaho'],'m':['Antti Aalto','Kasperi Valto']}
POK={'w':['Erika Jänkä','Noora Kaisa Keränen','Venla Lehtonen','Sonja Leinamo','Suvi Minkkinen'],'m':['Tuomas Harjula','Arttu Heikkinen','Olli Hiidensalo','Otto Invenius','Tero Seppälä']}
COMBINED={'w':['Heta Hirvonen','Anna Kerko','Minja Korhonen'],'m':['Herman Happonen','Ilkka Herola','Eero Hirvonen','Wille Karhumaa','Otto Niittykoski']}
JUMP_SEASON={'w':['Sofia Mattila','Jenny Rautionaho','Oosa Thure','Julia Äikiä'],'m':['Antti Aalto','Niko Kytösaho','Jarkko Määttä','Eetu Nousiainen','Vilho Palosaari','Kasperi Valto']}
ALPINE_TECH={'w':['Rosa Pohjolainen','Erika Pykäläinen'],'m':['Eduard Hallberg','Jesper Pohjolainen','Jaakko Tapanainen']}
def sex(e):
    t=e.get('title','').lower()
    if '[w]' in t or re.search(r"\bwomen(?:'s)?\b|\bnaiset\b",t):return 'w'
    if '[m]' in t or re.search(r"\bmen(?:'s)?\b|\bmiehet\b",t):return 'm'
    return 'mixed'
def select_names(e,roster):
    g=sex(e)
    return list(roster.get(g,[])) if g in ('w','m') else list(roster.get('w',[]))+list(roster.get('m',[]))
def annotate_public_participants(events):
    # A second slalom run is a cut from the first; first-run starters are only candidates.
    first_run={(e['start'][:10],e.get('venue',''),e.get('title','').lower().replace('1st run','2nd run')):e for e in events if '1st run' in e.get('title','').lower() and e.get('fin_athletes')}
    for e in events:
        d=e['start'][:10]; title=e.get('title','').lower()
        t=' '.join(str(e.get(k,'')) for k in ('title','sub','venue','source_key','src')).lower()
        if d<today.isoformat() or e.get('state')=='post' or e.get('fin_list_complete') or e.get('fin_athletes'):continue
        def squad(roster,note,url):
            ns=select_names(e,roster)
            if ns:e.update(fin_squad=ns,fin_squad_note=note,fin_squad_url=url)
        def hint(names,note,url):
            if names and not e.get('fin_squad') and not e.get('possible_fins'):
                e.update(possible_fins=names,possible_note=note,possible_url=url)
        if e.get('sport')=='f1' and d[:4]=='2027':
            hint(['Valtteri Bottas'],'F1: Cadillac vahvisti kausipaikan 18.11.2026. Yksittäistä lähtöä ei ole vahvistettu.',F1_SIGN)
        elif e.get('sport')=='f23' and d[:4]=='2027' and re.search(r'\bf2\b|formula 2',t):
            hint(['Tuukka Taponen'],'F2: ART Grand Prix on vahvistanut kausipaikan 2027, ei kilpailukohtaista lähtöä.',F2_SIGN)
        elif e.get('sport')=='rally' and d[:4]=='2027' and re.search(r'\bwrc\b',t) and not re.search(r'\berc\b',t):
            hint(['Sami Pajari','Kalle Rovanperä'],'WRC: Toyotan kausikuljettajat 2027. Rovanperällä osa-aikainen ohjelma; tarkka kilpailukohtainen kokoonpano ei tiedossa.',WRC_SIGN)
        elif e.get('sport')=='winter':
            # Named event selections take precedence. Stage-specific starting list may differ.
            if 'tour de ski' in t and '2027-01-01'<=d<='2027-01-10' and 'maastohiihto' in t:
                squad(TOUR,'Hiihtoliitto 22.12.2026: Tour de Skille valittu joukkue, etappikohtainen lähtölista voi muuttua.',HIIHTO)
            elif 'four hills' in t and '2026-12-27'<=d<='2027-01-06' and 'mäkihyppy' in t:
                squad(JUMP,'Hiihtoliitto 22.12.2026: mäkiviikolle valittu joukkue, karsinta ja kilpailukohtainen lähtö vahvistamatta.',HIIHTO)
            elif (e.get('kind')=='ibu' or 'ampumahiihto' in t) and 'pokljuka' in t and '2027-01-02'<=d<='2027-01-03':
                squad(POK,'Ampumahiihtoliitto 18.12.2026: Pokljukan joukkuevalinta, ei kilpailun tai viestin lopullinen kokoonpano.',POKLJUKA)
            elif '2026-12-23'<=d<='2027-03-31':
                if 'maastohiihto' in t:
                    hint(select_names(e,TOUR),'Viimeisin julkaistu joukkue (Tour de Ski, 22.12.2026), ei tämän kilpailun valinta.',HIIHTO)
                elif 'mäkihyppy' in t:
                    hint(select_names(e,JUMP_SEASON),'Hiihtoliitto: A-maajoukkue 2026–27 (4.5.2026), ei tämän kilpailun valinta.',HIIHTO_SEASON)
                elif 'yhdistetty' in t:
                    hint(select_names(e,COMBINED),'Hiihtoliitto: A-maajoukkue 2026–27 (4.5.2026), ei tämän kilpailun valinta.',HIIHTO_SEASON)
                elif e.get('kind')=='ibu' or 'ampumahiihto' in t:
                    hint(select_names(e,POK),'Viimeisin julkaistu joukkue (Pokljuka 18.12.2026), ei tämän kilpailun valinta.',POKLJUKA)
                elif 'alppihiihto' in t and 'slalom' in title:
                    first=first_run.get((d,e.get('venue',''),title))
                    if first and '2nd run' in title:
                        hint(first['fin_athletes'],'FIS: ensimmäisen kierroksen lähtölista; vain jatkoon päässeet voivat osallistua toiselle kierrokselle.',first.get('fin_url',ALPINE))
                    else:hint(select_names(e,ALPINE_TECH),'Ski Sport Finland: maailmancupin A/B-ryhmän tekniikkalajien ehdokkaita 2026–27, ei lähtölista.',ALPINE)

def enrich(sources,previous,old_rosters=None):
    # Previous final details survive transient failures; refresh once fetched after completion.
    prev={e.get('uid'):e for s in previous.values() for e in s.get('events',[]) if e.get('uid')}
    all_events=[e for s in sources.values() for e in s.get('events',[])]
    # ESPN's national squad supplies verified identifiers for Finnish club scorers.
    try:
        roster_data=p.get_json('https://site.api.espn.com/apis/site/v2/sports/soccer/uefa.euroq/teams/458/roster',21600)
        athletes=roster_data.get('athletes',[])
        fin_ids={str(a.get('id')) for a in athletes if isinstance(a,dict) and p.is_fin(p.country(a)) and a.get('id')}
        for e in all_events:
            r=e.get('result') or {}
            if r.get('source')=='ESPN' and r.get('type')=='goals':
                for row in r.get('rows',[]):
                    if row.get('athlete_id') in fin_ids:row['fin']=True
    except Exception as exc:print('ESPN Finland roster',str(exc)[:100],flush=True)
    recent=(today-timedelta(days=7)).isoformat(); oldf1=(today-timedelta(days=65)).isoformat()
    done=[]; nhls=[]
    for e in all_events:
        kind=e.get('kind'); start=e['start'][:10]; past=start<=today.isoformat()
        if not past:continue
        old=prev.get(e.get('uid'),{}).get('result')
        if old and old.get('final') and old.get('complete',True) and old.get('rows') and (kind!='nhl' or ('fin_players' in old and old.get('roster_complete'))):
            e['result']=old; e['state']='post';continue
        if kind=='nhl' and start>=recent and e.get('state') in ('post','in'):nhls.append(e)
        elif kind=='ibu' and sources.get('Ampumahiihto (IBU)',{}).get('status')=='ok' and start>=d0.isoformat():done.append(e)
        elif kind=='f1' and start>=oldf1 and e.get('session') in ('race','q','sprint'):done.append(e)
    # One roster lookup per relevant team, rather than one per scorer. Cache it in process.
    upcoming=[e for e in all_events if e.get('kind')=='nhl' and e.get('state')=='pre' and e['start'][:10]>=today.isoformat()]
    teams={t.get('abbr') for e in nhls+upcoming for t in e.get('teams',[]) if t.get('abbr')}
    season=str(today.year-(today.month<7))+str(today.year+1-(today.month<7))
    def roster(ab):
        try:
            j=p.get_json('https://api-web.nhle.com/v1/roster/'+ab+'/'+season,21600)
            return ab,{x['id']:x for v in j.values() if isinstance(v,list) for x in v if 'id' in x}
        except Exception as exc:print('NHL roster',ab,str(exc)[:100],flush=True);return ab,{}
    with ThreadPoolExecutor(max_workers=8) as ex:rosters=dict(ex.map(roster,sorted(teams)))
    for e in upcoming:
        complete=all(rosters.get(t.get('abbr')) for t in e.get('teams',[])) and len(e.get('teams',[]))==2
        names=sorted({nhl_name(x) for t in e.get('teams',[]) for x in rosters.get(t.get('abbr'),{}).values() if x.get('birthCountry')=='FIN' and nhl_name(x)})
        if names or complete:e.update(possible_fins=names,possible_note='NHL: kauden joukkueiden listoilla olevat Suomessa syntyneet, ei vahvistettu ottelukokoonpano.',possible_url='https://www.nhl.com/players/')
        elif prev.get(e.get('uid'),{}).get('possible_fins'):
            e.update(possible_fins=prev[e['uid']]['possible_fins'],possible_note='NHL: edellisen haun pelaajalista, ajantasaisuus tarkistamatta.',possible_url='https://www.nhl.com/players/')
    # Upcoming IBU start lists are only requested close to competition, when published.
    near=[e for e in all_events if sources.get('Ampumahiihto (IBU)',{}).get('status')=='ok' and e.get('kind')=='ibu' and e.get('state')!='post' and today.isoformat()<=e['start'][:10]<=(today+timedelta(days=7)).isoformat() and e['start'][:10]>=today.isoformat()]
    def start_list(e):
        try:ibu_start(e)
        except Exception as exc:print('IBU start list',e.get('id'),str(exc)[:100],flush=True)
    with ThreadPoolExecutor(max_workers=5) as ex:list(ex.map(start_list,near))
    # Refresh a rotating set of club rosters and retain only timestamped successful lookups.
    # ESPN soccer team identifiers are shared across competitions.
    soccer=[e for e in all_events if e.get('kind')=='football' and e.get('slug') in p.LEAGUES]
    candidates={}
    new_slugs={'ita.2','ger.2','fra.2','esp.2'}
    for e in sorted(soccer,key=lambda e:e['start']):
        for t in e.get('teams',[]):
            if not t.get('id'):continue
            tid=str(t['id']); c=candidates.setdefault(tid,{'slug':e['slug'],'name':t['name'],'logo':t.get('logo',''),'leagues':[]})
            if e['slug'] not in c['leagues']:c['leagues'].append(e['slug'])
            if e['slug'] in new_slugs:c['slug']=e['slug']
    roster_cache={k:v for k,v in (old_rosters or {}).items() if k in candidates and isinstance(v,dict)}
    def fresh(v,hours):
        try:return (now-datetime.fromisoformat(v['updated'])).total_seconds()<hours*3600
        except (KeyError,ValueError,TypeError):return False
    due=[k for k in candidates if not fresh(roster_cache.get(k,{}),36)]
    due.sort(key=lambda k:(bool(roster_cache.get(k)),0 if candidates[k]['slug'] in new_slugs else 1,roster_cache.get(k,{}).get('updated','')))
    def soccer_roster(tid):
        slug=candidates[tid]['slug']
        try:
            j=p.get_json(f'https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/teams/{tid}/roster',21600)
            aa=j.get('athletes',[])
            if not isinstance(aa,list) or not aa or not any(p.country(x) for x in aa):raise ValueError('Pelaajalista tai maatiedot puuttuvat')
            names=sorted({x['displayName'] for x in aa if x.get('displayName') and p.is_fin(p.country(x))})
            return tid,{'names':names,'updated':now.isoformat(),'slug':slug}
        except Exception as exc:print('ESPN club roster',tid, str(exc)[:100],flush=True);return tid,None
    with ThreadPoolExecutor(max_workers=10) as ex:
        for tid,v in ex.map(soccer_roster,due[:120]):
            if v is not None:roster_cache[tid]=v
    directory=[]
    for tid,c in candidates.items():
        v=roster_cache.get(tid,{})
        if v.get('names') and fresh(v,168):
            directory.append(dict(sport='football',name=c['name'],logo=c['logo'],leagues=[p.LEAGUES[k] for k in c['leagues']],names=v['names'],updated=v['updated'],url=f"https://site.api.espn.com/apis/site/v2/sports/soccer/{v['slug']}/teams/{tid}/roster"))
    for e in soccer:
        if e.get('state')!='pre':continue
        groups=[]
        for t in e.get('teams',[]):
            v=roster_cache.get(str(t.get('id')),{})
            if v.get('names') and fresh(v,168):groups.append({'team':t['name'],'names':v['names']})
        if groups:
            e.update(possible_fins=sorted({n for g in groups for n in g['names']}),fin_clubs=groups,possible_note='ESPN: joukkueen pelaajalista (ei vahvistettu ottelukokoonpano).')
    for ab,rr in rosters.items():
        names=sorted({nhl_name(x) for x in rr.values() if x.get('birthCountry')=='FIN' and nhl_name(x)})
        if not names:continue
        t=next((x for e in upcoming for x in e.get('teams',[]) if x.get('abbr')==ab),{'name':ab})
        directory.append(dict(sport='nhl',name=t['name'],logo=t.get('logo',''),leagues=['NHL'],names=names,updated=now.isoformat(),url=f'https://api-web.nhle.com/v1/roster/{ab}/{season}'))
    print('Joukkuehakemisto:',len(directory),'suomalaisjoukkuetta;',sum(fresh(v,168) for v in roster_cache.values()),'/',len(candidates),'seurajoukkuelistaa',flush=True)
    # Season driver listings are hints only, never inferred race starters.
    future_f1=[e for e in all_events if e.get('sport')=='f1' and e['start'][:10]>=today.isoformat()]
    for y in {e['start'][:4] for e in future_f1}:
        try:
            j=p.get_json(f'https://api.jolpi.ca/ergast/f1/{y}/drivers.json',21600)
            names=sorted({(d.get('givenName','')+' '+d.get('familyName','')).strip() for d in j.get('MRData',{}).get('DriverTable',{}).get('Drivers',[]) if p.is_fin(d.get('nationality'))})
            for e in future_f1:
                if e['start'][:4]==y and names:e.update(possible_fins=names,possible_note='Jolpica: kauden kuljettajalista, ei kilpailukohtainen vahvistus.',possible_url=f'https://api.jolpi.ca/ergast/f1/{y}/drivers.json')
        except Exception as exc:print('F1 drivers',y,str(exc)[:100],flush=True)
    def one(e):
        try:
            r={'nhl':lambda:nhl_result(e,rosters),'ibu':lambda:ibu_result(e),'f1':lambda:f1_result(e)}[e['kind']]()
            if r and (r.get('rows') or r.get('fin_players') or r.get('complete')):
                e['result']=r
                if r.get('final'):e['state']='post'
                return 1
        except Exception as exc:print('Result',e.get('id',e.get('title')),str(exc)[:100],flush=True)
        old=prev.get(e.get('uid'),{}).get('result')
        if old:e['result']=old
        return 0
    with ThreadPoolExecutor(max_workers=8) as ex:count=sum(ex.map(one,done+nhls))
    annotate_public_participants(all_events)
    print('Detailed results fetched:',count,'/',len(done)+len(nhls),flush=True)
    print('Suomi: lähtölistat',sum(bool(e.get('fin_athletes')) for e in all_events),'joukkuevalinnat',sum(bool(e.get('fin_squad')) for e in all_events),'mahdolliset',sum(bool(e.get('possible_fins')) for e in all_events),flush=True)

    return directory,roster_cache,len(candidates)

def main():
    old=read(OUT,{}); previous=old.get('sources',{})
    jobs={'F1 (Jolpica)':f1,'NHL':lambda:p.nhl(d0,d1),'Tennis':lambda:p.tennis(d0,d1),'Golf':lambda:p.golf(d0,d1),'Ampumahiihto (IBU)':ibu}
    for k in p.LEAGUES:jobs['ESPN / '+p.LEAGUES[k]]=lambda k=k:p.club(k,d0,today+timedelta(days=35))
    for k in p.NAT:jobs['ESPN / '+p.NAT[k][1]]=lambda k=k:p.nat_comp(k,d0,today+timedelta(days=150))
    feeds=read(ROOT/'lahteet.json',[])
    for f in feeds:jobs[f['name']]=lambda f=f:ics(f)
    def run(item):
        name,fn=item
        try:
            events=fn()
            events=[e for e in events if (e.get('end') or e['start'])[:10]>=(today-timedelta(days=65) if e.get('kind')=='f1' else d0).isoformat()]
            for e in events:
                if len(e['start'])==10:e.update(allday=True,local=True)
                e['source_key']=name
                e['tv']=e.get('tv','') # rights are hints, not confirmed broadcasts
                e['uid']=hashlib.sha256('|'.join(str(e.get(k,'')) for k in ('sport','id','title','start','sub')).encode()).hexdigest()[:20]
            print(name,len(events),flush=True)
            return name,{'updated':now.isoformat(),'status':'ok','events':events}
        except Exception as exc:
            print(name,'ERROR',str(exc)[:150],flush=True)
            return name,{**previous.get(name,{'events':[],'updated':None}),'status':'error','error':str(exc)[:200]}
    with ThreadPoolExecutor(max_workers=8) as ex:sources=dict(ex.map(run,jobs.items()))
    for feed in feeds:
        if feed.get('backup_for'):combine_backup(sources,feed['backup_for'],feed['name'])
    editorial=read(ROOT/'data/editorial.json',[])
    auto_f1=sources.get('F1 (Jolpica)',{}).get('events',[])
    auto_f2=sources.get('F2 / Motorsport Radio',{}).get('events',[])+sources.get('F2 / GreenFlag TV',{}).get('events',[])
    auto_f3=sources.get('F3 / Motorsport Radio',{}).get('events',[])
    def has_auto(e):
        if e['sport']=='f1':return any(x.get('session')=='race' and x['start'][:10]==e['start'][:10] for x in auto_f1)
        if e['sport']=='f23':
            return any(e['start'][:10]<=x['start'][:10]<=e['end'][:10] for x in (auto_f2 if e['title'].startswith('F2') else auto_f3))
        return False
    editorial=[e for e in editorial if not has_auto(e) and (e.get('end') or e['start'])[:10]>=d0.isoformat()]
    sources['Julkaistut kausikalenterit']={'updated':'2026-12-30T11:00:00Z','status':'ok','events':editorial}
    directory,roster_cache,total=enrich(sources,previous,old.get('club_rosters',{}))
    try:
        tv_guide=tv_programmes.enrich(sources,old.get('tv_guide',{}),now,ROOT/'data/tv_programmes.json')
        all_events=[e for v in sources.values() for e in v.get('events',[])]
        yle_guide=yle_programmes.collect(all_events,now,old.get('tv_guide',{}).get('yle',{}))
        yle_programmes.apply(all_events,yle_guide)
        tv_guide['yle']=yle_guide
        print('TV Yle:',sum(len(v.get('found',[])) for v in yle_guide.values()),'channel matches',flush=True)
    except Exception as exc:
        print('TV guide ERROR',str(exc)[:200],flush=True)
        tv_guide={}
    doc={'generated':now.isoformat(),'sources':sources,'finn_teams':directory,'club_rosters':roster_cache,'club_total':total,'tv_guide':tv_guide}
    OUT.parent.mkdir(exist_ok=True)
    tmp=OUT.with_suffix('.tmp');tmp.write_text(json.dumps(doc,ensure_ascii=False,separators=(',',':')),encoding='utf-8');tmp.replace(OUT)
if __name__=='__main__':main()
