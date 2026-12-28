import unittest
from copy import deepcopy
from tv_programmes import parse_page, apply_curated, apply_free, candidate, reset

DAY = "2027-01-01"
def event(title="[W/M] Cross-Country: Sprint Classic Quali", start="2027-01-01T10:45:00+00:00", venue="Les Rousses, FRA (Tour de Ski)", sub="Maastohiihto / Snow-Online"):
    return dict(sport="winter", title=title,start=start, venue=venue, sub=sub, tv="Viaplay / Yle (tarkista)", tv_confirmed=False)

def slide(title, date="1.1.2027.", start="12:45", end="14:05", live=True, antenna=True):
    return '<div class="programslide"><div class="tv-thumb">'+('<span class="live-tag">LIVE</span>' if live else '')+('<span class="dtt-tag">Antenni</span>' if antenna else '')+'</div><div class="tv-info"><p class="time"><strong>'+start+' – '+end+'</strong></p><h5>'+title+'</h5><p class="desc">'+date+'</p></div></div>'

class TV(unittest.TestCase):
    def setUp(self):
        html='<a class="date-tab" data-date="2027-01-01" style="background-color:#ff0055">1.1.</a>'+slide('Viaplay Talvi -studio','Suora lähetys.','12:15','12:45')+slide('Hiihdon maailmancup – Sprintti (p), karsinta, Les Rousses')
        self.rows=parse_page(html,DAY)
        self.e=event()
        self.days={DAY:dict(rows=self.rows,checked="2026-12-28T17:00:00+00:00")}
    def test_exact_and_qualifier_separate(self):
        self.assertTrue(candidate(self.e,self.rows[1],DAY))
        self.assertFalse(candidate(event(title="[W/M] Cross-Country: Sprint Classic Finals"),self.rows[1],DAY))
        self.assertFalse(candidate(event(venue="Oberstdorf (GER)"),self.rows[1],DAY))
        self.assertFalse(candidate(event(start="2027-01-02T10:45:00Z"),self.rows[1],DAY))
    def test_no_replays(self):
        row={**self.rows[1],"live":False}
        self.assertFalse(candidate(self.e,row,DAY))
        self.assertFalse(candidate(self.e,{**row,"live":True,"desc":"31.12.2026."},DAY))
    def test_wrong_date_page(self):
        with self.assertRaises(ValueError):parse_page('<a class="date-tab" data-date="2027-01-02" style="background-color:#ff0055">'+slide('x'),DAY)
    def test_studio_and_race_time_preserved(self):
        start=self.e["start"]
        apply_free([self.e],self.days)
        self.assertEqual(self.e["tv_time"],"12.45")
        self.assertEqual(self.e["tv_studio_time"],"12.15")
        self.assertEqual(self.e["start"],start)
        self.assertTrue(self.e["tv_antenna"])
        self.assertEqual(self.e["tv_access"],"free")
        reset(self.e)
        self.assertFalse(self.e["tv_confirmed"])
        self.assertNotIn("tv_time",self.e)
    def test_ambiguous_never_confirm(self):
        both=[self.e,deepcopy(self.e)]
        apply_free(both,self.days)
        self.assertTrue(all(not e["tv_confirmed"] for e in both))
    def test_alpine_round_and_gender(self):
        e=event("[W] Slalom (2nd run)","2027-01-01T12:00:00Z","Gosau (AUT)","Alppihiihto / Snow-Online")
        row={"title":"Alppihiihdon maailmancup – Naisten pujottelu, Gosau","desc":"1.1.2027. 1. kierros.","start":"13:55","live":True}
        self.assertFalse(candidate(e,row,DAY))
        self.assertTrue(candidate(e,{**row,"desc":"1.1.2027. 2. kierros."},DAY))
        self.assertFalse(candidate(e,{**row,"title":row["title"].replace("Naisten","Miesten"),"desc":"2. kierros."},DAY))
    def test_curated_and_free_merge(self):
        fields=dict(tv="Viaplay TV (maksuton) · Viaplay 3 Urheilu / Viaplay (maksullinen)",tv_confirmed=True,tv_access="free",tv_time="12.15",tv_url="https://example.com/announcement")
        entry=dict(date=DAY,sport="winter",title=self.e["title"],venue="Les Rousses",fields=fields)
        final=event("[W/M] Cross-Country: Sprint Classic Finals","2027-01-01T13:15:00Z")
        apply_curated([self.e,final],[entry])
        self.assertFalse(final["tv_confirmed"])
        apply_free([self.e,final],self.days)
        self.assertIn("Viaplay 3 Urheilu",self.e["tv"])
        self.assertEqual(self.e["tv_paid_url"],fields["tv_url"])
        self.assertFalse(final["tv_confirmed"])

if __name__=="__main__":unittest.main()
