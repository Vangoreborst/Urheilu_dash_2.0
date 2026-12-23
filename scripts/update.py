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
        out.append(p.ev(feed['sport'],title,feed['name'],a,b,feed['name'],allday=ad,local=ad,url=v.get('URL',(feed.get('website',url),{}))[0],tv='Tarkista'))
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
                if x:out.append(p.ev('f1',r['raceName'],lab,x['date']+('T'+x['time'] if x.get('time') else ''),src='Jolpica F1',dur=mins,round=r['round'],url='https://www.formula1.com/en/racing'))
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
            out.append(p.ev('winter','Ampumahiihto – '+r.get('ShortDescription',r['Description']),e['ShortDescription'],r['StartTime'],src='IBU Datacenter',id=r['RaceId'],url='https://biathlonresults.com/',dur=0,tv='Tarkista'))
    return out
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
            events=[e for e in events if (e.get('end') or e['start'])[:10]>=d0.isoformat()]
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
    doc={'generated':now.isoformat(),'sources':sources}
    OUT.parent.mkdir(exist_ok=True)
    tmp=OUT.with_suffix('.tmp');tmp.write_text(json.dumps(doc,ensure_ascii=False,separators=(',',':')),encoding='utf-8');tmp.replace(OUT)
if __name__=='__main__':main()
