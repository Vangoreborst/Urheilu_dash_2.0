import unittest
from copy import deepcopy
import yle_programmes as y

DAY="2027-01-02"
def card(title, desc, time="12.20", replay=False):
    return '<div class="dets stat"><h2><b>'+title+'</b></h2><div class="meta"><img rel="yle2"><i>la 02.01.2027 '+time+' - 13.50 <small>1h</small></i>'+('<span class="badge-re">UUSINTA</span>' if replay else '')+'</div><div class="t">'+desc+' <span class="cr">Talviurheilu</span></div></div>'

class Yle(unittest.TestCase):
    def setUp(self):
        self.html='<link rel="canonical" href="https://www.telsu.fi/20270102/yle2">'+card("Ampumahiihdon maailmancup, miesten pikamatka","Miesten pikamatka, Pokljuka.")
        self.rows=y.parse_telsu(self.html,DAY,"yle2")
        self.e=dict(uid="race",sport="winter",kind="ibu",title="Ampumahiihto – Men's 10km Sprint",sub="Pokljuka",start="2027-01-02T10:25:00Z",tv="Yle / Yle Areena",tv_confirmed=False)
    def test_exact(self):
        self.assertEqual(len(self.rows),1)
        self.assertTrue(y.match(self.e,self.rows[0],DAY))
        self.assertFalse(y.match({**self.e,"title":"Ampumahiihto – Women's 7.5km Sprint"},self.rows[0],DAY))
        self.assertFalse(y.match({**self.e,"sub":"Ruhpolding"},self.rows[0],DAY))
    def test_replay_and_wrong_day(self):
        self.assertEqual(y.parse_telsu(self.html+card("Ampumahiihdon maailmancup","Pokljuka",replay=True),DAY,"yle2"),self.rows)
        with self.assertRaises(ValueError):y.parse_telsu(self.html,"2027-01-03","yle2")
    def test_free_yle_preserves_pay_option_and_race(self):
        e={**self.e,"tv":"Viaplay 3 Urheilu","tv_confirmed":True,"tv_time":"12.15","tv_access":"paid"}
        info=dict(uid="race",tv="Yle TV2",tv_time="12.20",tv_access="free",tv_url="https://www.telsu.fi/20270102/yle2",tv_source="Telsu")
        y.apply([e],{"day/channel":{"found":[info]}})
        self.assertEqual(e["tv"],"Yle TV2")
        self.assertEqual(e["tv_access"],"free")
        self.assertEqual(e["tv_alternatives"][0]["tv"],"Viaplay 3 Urheilu")
        self.assertEqual(e["start"],self.e["start"])
    def test_multiple_free_options(self):
        e={**self.e,"tv":"Viaplay TV (maksuton)","tv_confirmed":True,"tv_access":"free"}
        y.apply([e],{"day/channel":{"found":[dict(uid="race",tv="Yle Areena",tv_time="12.20",tv_access="free")]}})
        self.assertEqual(e["tv"],"Viaplay TV (maksuton)")
        self.assertEqual(e["tv_alternatives"][0]["tv"],"Yle Areena")

if __name__=="__main__":unittest.main()
