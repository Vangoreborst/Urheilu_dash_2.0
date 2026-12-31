# Urheilu 3.4.2

## Käynnissä-näkymä (3.4.2)

- Kellonaikaan sidotut kalenteritapahtumat (mm. mäkihypyn karsinnat) näkyvät alkamis- ja päättymisaikansa välissä merkinnällä **Arvio: käynnissä**. Vahvistettu LIVE säilyy erillisenä. Käynnissä-laskuri käyttää samaa rajausta; koko päivän tapahtumia ei lasketa mukaan ilman vahvistettua LIVE-tietoa.
- Testit: `node scripts/test_live_filter.js`.

Suomenkielinen PWA GitHub Pagesiin. Käynnistä asennus lukemalla **ASENNUS.md**. Käyttöliittymä toimii ilman Python-palvelinta; Pythonin tietojenhakuskripti toimii GitHub Actionsissa. Mukana aidot 23.12.2026 ladatut tiedot ja lähdekohtainen tilanne. Ei avaimia, käyttäjätunnuksia tai maksullisia rajapintoja.

Grafiikat ovat sovellukselle luotuja alkuperäisiä tyyliteltyjä urheilukuvituksia, eivät valokuvia. Omien tapahtumien ja asetusten tallennus on paikallinen laitekohtainen.

## TV-opas (3.4)

- TV-näkymässä voi rajata kaikki, vahvistetut tai maksuttomat lähetykset. Tapahtuman kalenteriaika ja lähetyksen alkamisaika pysyvät erillään; studio ja vaihtoehtoiset kanavat näytetään erikseen, kun tieto löytyy.
- Viaplay TV:n julkista ohjelmaopasta haetaan seitsemälle päivälle. Ylen TV1:n, TV2:n ja Areenan julkaistut ohjelmatiedot yhdistetään Telsun päiväkohtaisesta oppaasta (Ylellä ei ole avointa ohjelmatieto-API:a). Ylen haku välimuistitetaan kuudeksi tunniksi. Tietoja ei merkitä vahvistetuiksi, jos osumaa ei voida yksilöidä; uusinnat ja koosteet jätetään pois.
- `data/tv_programmes.json` sisältää lisäksi päivä- ja kilpailukohtaisesti vahvistetut ohjelmatiedot, mm. Viaplayn vuodenvaihteen tiedotteen lähetykset. Lähteen URL on jokaisessa osumassa. Maksulliset kanavat jäävät muulloin lähetysvihjeiksi, ellei tarkkaa ohjelmatietoa ole. Kaikkia lähetyksiä ei voida automaattisesti tunnistaa.
- Testit: `python -m unittest discover -s scripts -p 'test_*programmes.py'`.
