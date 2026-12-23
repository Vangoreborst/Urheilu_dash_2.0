"""Public data snapshots; runs locally and in GitHub Actions, no keys."""
import json, re, sys, os, hashlib
from pathlib import Path
from datetime import datetime, date, timedelta, timezone
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor
import providers as p
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'data/events.json'
now=datetime.now(timezone.utc)
today=now.date()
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
    return out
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
            out.append(p.ev('winter','Ampumahiihto – '+r.get('ShortDescription',r['Description']),e['ShortDescription'],r['StartTime'],src='IBU Datacenter',kind='ibu',id=r['RaceId'],url='https://biathlonresults.com/',dur=0,tv='Tarkista'))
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

def enrich(sources,previous):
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
        elif kind=='ibu' and start>=d0.isoformat():done.append(e)
        elif kind=='f1' and start>=oldf1 and e.get('session') in ('race','q','sprint'):done.append(e)
    # One roster lookup per relevant team, rather than one per scorer. Cache it in process.
    upcoming=[e for e in all_events if e.get('kind')=='nhl' and e.get('state')=='pre' and today.isoformat()<=e['start'][:10]<=(today+timedelta(days=7)).isoformat()]
    teams={t.get('abbr') for e in nhls+upcoming for t in e.get('teams',[]) if t.get('abbr')}
    season=str(today.year-(today.month<7))+str(today.year+1-(today.month<7))
    def roster(ab):
        try:
            j=p.get_json('https://api-web.nhle.com/v1/roster/'+ab+'/'+season,21600)
            return ab,{x['id']:x for v in j.values() if isinstance(v,list) for x in v if 'id' in x}
        except Exception as exc:print('NHL roster',ab,str(exc)[:100],flush=True);return ab,{}
    with ThreadPoolExecutor(max_workers=8) as ex:rosters=dict(ex.map(roster,sorted(teams)))
    for e in upcoming:
        e['possible_fins']=sorted({nhl_name(x) for t in e.get('teams',[]) for x in rosters.get(t.get('abbr'),{}).values() if x.get('birthCountry')=='FIN' and nhl_name(x)})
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
    print('Detailed results fetched:',count,'/',len(done)+len(nhls),flush=True)

def main():
    old=read(OUT,{}); previous=old.get('sources',{})
    jobs={'F1 (Jolpica)':f1,'NHL':lambda:p.nhl(d0,d1),'Tennis':lambda:p.tennis(d0,d1),'Golf':lambda:p.golf(d0,d1),'Ampumahiihto (IBU)':ibu}
    for k in p.LEAGUES:jobs['ESPN / '+p.LEAGUES[k]]=lambda k=k:p.club(k,d0,today+timedelta(days=35))
    for k in p.NAT:jobs['ESPN / '+p.NAT[k][1]]=lambda k=k:p.nat_comp(k,d0,today+timedelta(days=150))
    for f in read(ROOT/'lahteet.json',[]):jobs[f['name']]=lambda f=f:ics(f)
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
    editorial=read(ROOT/'data/editorial.json',[])
    auto_f1=sources.get('F1 (Jolpica)',{}).get('events',[])
    auto_f2=sources.get('F2 / Motorsport Radio',{}).get('events',[])
    auto_f3=sources.get('F3 / Motorsport Radio',{}).get('events',[])
    def has_auto(e):
        if e['sport']=='f1':return any(x.get('session')=='race' and x['start'][:10]==e['start'][:10] for x in auto_f1)
        if e['sport']=='f23':
            return any(e['start'][:10]<=x['start'][:10]<=e['end'][:10] for x in (auto_f2 if e['title'].startswith('F2') else auto_f3))
        return False
    editorial=[e for e in editorial if not has_auto(e) and (e.get('end') or e['start'])[:10]>=d0.isoformat()]
    sources['Julkaistut kausikalenterit']={'updated':'2026-12-23T12:00:00Z','status':'ok','events':editorial}
    enrich(sources,previous)
    doc={'generated':now.isoformat(),'sources':sources}
    OUT.parent.mkdir(exist_ok=True)
    tmp=OUT.with_suffix('.tmp');tmp.write_text(json.dumps(doc,ensure_ascii=False,separators=(',',':')),encoding='utf-8');tmp.replace(OUT)
if __name__=='__main__':main()
