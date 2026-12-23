"""One-off editorial calendar from official published 2027 dates, not a live feed."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import json
from pathlib import Path
out=[]
def add(s,n,sub,a,b,url,source,ad=True):
    out.append(dict(sport=s,title=n,sub=sub,start=a,end=b,allday=ad,local=ad,src=source,url=url,tv="Tarkista"))
f1url='https://www.formula1.com/en/latest/article/official-grand-prix-start-times-for-2027-f1-season-confirmed.1rQfmyNMmlfKoSXqRXuP6G.1rQfmyNMmlfKoSXqRXuP6G'
data=[
('Bahrain','03-14','1800','Asia/Bahrain'),('Saudi Arabia','03-21','2100','Asia/Riyadh'),('Australia','04-04','1500','Australia/Melbourne'),('Japan','04-11','1500','Asia/Tokyo'),('China','04-18','1500','Asia/Shanghai'),('Miami','05-02','1600','America/New_York'),('Canada','05-23','1500','America/Toronto'),('Monaco','06-06','1500','Europe/Monaco'),('Portugal','06-20','1500','Europe/Lisbon'),('Great Britain','07-04','1500','Europe/London'),('Austria','07-11','1500','Europe/Vienna'),('Belgium','07-25','1500','Europe/Brussels'),('Hungary','08-01','1500','Europe/Budapest'),('Italy','09-05','1500','Europe/Rome'),('Spain','09-12','1500','Europe/Madrid'),('Azerbaijan','09-26','1500','Asia/Baku'),('Turkey','10-03','1500','Europe/Istanbul'),('Singapore','10-10','2000','Asia/Singapore'),('United States','10-24','1500','America/Chicago'),('Mexico','10-31','1400','America/Mexico_City'),('Brazil','11-07','1400','America/Sao_Paulo'),('Las Vegas','11-20','2000','America/Los_Angeles'),('Qatar','12-05','1900','Asia/Qatar'),('Abu Dhabi','12-12','1700','Asia/Dubai')]
for i,(n,d,t,z) in enumerate(data,1):
    a=datetime.strptime('2027-'+d+' '+t,'%Y-%m-%d %H%M').replace(tzinfo=ZoneInfo(z)).astimezone(timezone.utc).isoformat()
    add('f1',n+' Grand Prix','Kilpailu',a,None,f1url,'Formula 1 / julkaistu kalenteri',False);out[-1].update(round=str(i),kind='f1',session='race',dur=125)
f2='https://www.fiaformula2.com/en/latest/article/fia-formula-2-championship-announce-2027-season-calendar.4wnKwYRPord5JXNqtqUefN'
f3='https://www.fiaformula3.com/en/latest/article/fia-formula-3-unveils-2027-calendar.2byRPUZdMVH5gh7ida48qF'
for label,indices,url in [('F2',[1,2,3,7,8,10,11,14,15,16,17,20,23,24],f2),('F3',[1,2,3,7,8,10,11,14,15,17],f3)]:
    for i in indices:
        n,d,*_=data[i-1];b=datetime.strptime('2027-'+d,'%Y-%m-%d').date();a=b-timedelta(days=2)
        add('f23',label+' – '+n,'Kilpailuviikonloppu · tarkat ajat myöhemmin',a.isoformat(),b.isoformat(),url,label+' / julkaistu kalenteri')
for n,d,end in [('Doha','05-07',None),('Shanghai/Keqiao','05-15',None),('Xiamen','05-22',None),('Rome','05-27',None),('Rabat','05-30',None),('Oslo','06-03',None),('Stockholm','06-06',None),('Paris','06-25',None),('Eugene','07-03',None),('Monaco','07-09',None),('Lausanne','07-13',None),('London','07-17',None),('Silesia','08-15',None),('Brussels','08-20',None),('Zurich','08-25','2027-08-26')]:
    add('athletics','Timanttiliiga – '+n,'Diamond League','2027-'+d,end,'https://www.diamondleague.com/calendar/','Diamond League / julkaistu kalenteri')
add('dakar','Dakar 2027','Portugali ja Marokko · FIA:n ilmoittama ajankohta, hyväksyntä tarkistettava','2027-01-09','2027-01-23','https://www.fia.com/news/dakar-return-africa-2027-portugal-and-morocco-set-host-49th-edition','FIA / julkaistu kalenteri')
Path(__file__).resolve().parents[1].joinpath('data/editorial.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
