"""Original procedural sports illustrations (not photos). Pillow needed only to regenerate artwork."""
from PIL import Image,ImageDraw,ImageFilter
import math,random
from pathlib import Path
A=Path(__file__).resolve().parents[1]/'assets';A.mkdir(exist_ok=True)
W,H=1200,600
themes={'arena':((20,62,86),(74,213,181)),'futis':((13,59,48),(92,225,149)),'formula':((78,21,34),(255,76,93)),'ralli':((69,45,27),(255,174,88)),'nhl':((22,59,91),(138,216,255)),'winter':((34,65,99),(174,224,255)),'tennis':((76,45,32),(246,177,103)),'athletics':((76,34,58),(255,111,163)),'golf':((24,66,42),(164,224,108))}
for name,(base,accent) in themes.items():
    random.seed(12);im=Image.new('RGB',(W,H));px=im.load()
    for y in range(H):
        for x in range(W):
            glow=max(0,1-math.hypot((x-930)/750,(y-245)/420));v=.35+.75*glow
            px[x,y]=tuple(min(255,int(c*v+random.random()*3)) for c in base)
    d=ImageDraw.Draw(im,'RGBA')
    # angled motion lines and light beams
    for i in range(13):
        x=580+i*60;d.line([(x-270,H),(x+270,0)],fill=(*accent,10+i%4*5),width=2)
    if name in ('arena','futis','nhl','tennis','athletics'):
        ground=420
        for i in range(6):
            y=250+i*21;d.arc((470,y-180,1500,y+240),180,360,fill=(*accent,25+i*5),width=4)
        for i in range(14):
            x=610+i*42;d.ellipse((x,130+int(35*math.sin(i/2)),x+18,148+int(35*math.sin(i/2))),fill=(*accent,175))
        d.polygon([(530,390),(1080,330),(1200,600),(380,600)],fill=(*accent,28))
        if name in ('arena','futis','nhl','tennis'):
            d.line([(530,390),(1080,330),(1200,590),(380,590),(530,390)],fill=(*accent,110),width=4)
            d.line([(805,360),(790,590)],fill=(*accent,105),width=4);d.ellipse((710,416,890,507),outline=(*accent,100),width=4)
        if name=='athletics':
            for j in range(7):d.arc((455-j*25,305-j*12,1130+j*30,750+j*20),178,340,fill=(*accent,110),width=3)
        if name=='futis':
            d.ellipse((945,260,1091,406),fill=(198,229,206,210),outline=(*accent,220),width=3)
            pts=[(1018+35*math.cos(2*math.pi*i/5-1.57),333+35*math.sin(2*math.pi*i/5-1.57)) for i in range(5)];d.polygon(pts,fill=(22,51,43,240))
            for p in pts:d.line([p,(1018+(p[0]-1018)*2,333+(p[1]-333)*2)],fill=(36,74,59,180),width=5)
        if name=='nhl':d.ellipse((920,455,1080,502),fill=(5,13,26,240),outline=(*accent,180),width=4)
        if name=='tennis':d.ellipse((950,210,1095,355),fill=(206,220,93,230));d.arc((935,235,1110,345),30,200,fill=(240,255,190,230),width=7)
    if name in ('formula','ralli'):
        for i in range(9):d.line([(430,600-i*10),(1020,350-i*3),(1200,360-i*3)],fill=(*accent,60-i*5),width=4)
        if name=='ralli':
            for i in range(18):
                x=570+i*38;y=120+random.randrange(100);d.polygon([(x,y),(x-40,y+180),(x+40,y+180)],fill=(7,22,18,150))
            d.polygon([(730,400),(770,305),(925,283),(1035,322),(1115,403)],fill=(*accent,200));d.polygon([(802,311),(916,298),(974,326),(786,338)],fill=(10,24,38,235))
        else:
            d.polygon([(650,395),(790,365),(900,345),(998,358),(1090,402),(1145,415),(1135,446),(707,444)],fill=(*accent,210));d.polygon([(850,365),(889,310),(960,315),(990,366)],fill=(*accent,210));d.rectangle((1050,345,1140,360),fill=(*accent,200));d.rectangle((1120,360,1140,411),fill=(*accent,200))
        for x in (790,1020):d.ellipse((x-45,388,x+45,478),fill=(8,15,22,255),outline=(125,145,160,190),width=6);d.ellipse((x-18,415,x+18,451),fill=(110,130,148,220))
    if name=='winter':
        for pts in [[(400,370),(630,140),(780,310),(940,110),(1230,380)],[(550,400),(800,220),(935,340),(1080,235),(1250,400)]]:
            d.polygon(pts+[(1250,600),(400,600)],fill=(*accent,50))
        for i in range(20):
            x=530+i*40;y=180+random.randrange(170);d.polygon([(x,y),(x-28,y+125),(x+28,y+125)],fill=(7,27,42,165))
        d.polygon([(450,600),(910,411),(1050,411),(790,600)],fill=(199,229,245,80))
        d.line([(490,600),(930,420)],fill=(210,242,255,180),width=4);d.line([(550,600),(951,420)],fill=(210,242,255,180),width=4)
    if name=='golf':
        for j in range(4):d.ellipse((390+j*80,250+j*55,1350+j*60,550+j*40),fill=(*accent,20+j*12))
        d.line((997,165,997,435),fill=(230,250,242,245),width=5);d.polygon([(999,165),(1110,205),(999,242)],fill=(*accent,230));d.ellipse((975,427,1018,443),fill=(0,12,17,190));d.ellipse((885,466,909,490),fill=(255,255,255,245))
    im.save(A/(name+'.webp'),quality=87)
for sz in (192,512):
    im=Image.new('RGB',(sz,sz),'#101e31');d=ImageDraw.Draw(im);s=sz/512
    pts=[(int(x*s),int(y*s)) for x,y in [(96,143),(160,143),(214,315),(272,190),(325,190),(357,261),(416,143),(459,143),(369,365),(322,365),(277,272),(230,365),(173,365)]]
    d.polygon(pts,fill='#5de1b5');d.ellipse((int(377*s),int(371*s),int(420*s),int(414*s)),fill='#5de1b5');im.save(A/f'icon-{sz}.png')
