# Urheilu 2.0 – asennus GitHub Pagesiin (Android / tietokone)

## 1. Luo oma ilmainen GitHub-repositorio
1. Pura ZIP. Paketin juurihakemistossa pitää näkyä index.html, app.js, config.js, style.css, sw.js, manifest.webmanifest, assets, data, scripts, lahteet.json sekä piilotettu .github.
2. Luo GitHub.comissa uusi **Public**-repositorio, esimerkiksi `urheilu`. Aloita README-tiedostolla, jolloin main-haara on olemassa.
3. Lataa tiedostot repositorion juureen: Add file → Upload files. Älä lataa ZIPiä tai koko Urheilu-2.0-kansiota ylimääräisenä alikansiona. Säilytä assets/, scripts/ ja data/ kansiorakenne.
4. Tietokoneella voit käyttää GitHub Desktopia tai gitiä. Androidilla GitHubin selaimen työpöytänäkymä helpottaa. Jos kansioiden massalataus ei onnistu, luo GitHubissa kansiot / tiedostot niiden täsmällisillä poluilla. **Älä unohda .github/workflows/pages.yml**.
5. Jos Android ei näytä piilotettua .github-kansiota: GitHubin repositoriossa Add file → Create new file, kirjoita tiedoston nimeksi `.github/workflows/pages.yml`, avaa ZIPin näkyvä `WORKFLOW-KOPIO.txt` ja kopioi sen koko sisältö uuteen tiedostoon. Commit changes. Älä tarvitse WORKFLOW-KOPIO.txt-tiedostoa repossa.
6. Repositorion Settings → Pages → Build and deployment → Source: **GitHub Actions**. Älä valitse Deploy from a branch.
7. Avaa Actions-välilehti. Valitse **Päivitä urheilutiedot ja julkaise** → Run workflow → main → Run workflow. Ensimmäinen ajo voi kestää muutaman minuutin. Jos GitHub kysyy Actionsin käyttöönottoa, hyväksy se.
8. Kun julkaisu on vihreä, avaa Settings → Pages → Visit site (yleensä https://KÄYTTÄJÄ.github.io/urheilu/).
9. Avaa sivu Chromessa. Valitse kolmen pisteen valikko → Asenna sovellus / Lisää aloitusnäyttöön. Voit myös käyttää sovelluksen Asenna-painiketta, jos Chrome näyttää sen.

## 2. Päivittyminen
- GitHub Actions hakee tiedot kahden tunnin välein ja julkaisee uuden JSON-tiedoston. GitHub voi viivästyttää ajoja, erityisesti ruuhkassa; ajastus ei ole reaaliaikainen. Julkisessa repositoriossa ajastus voi poistua käytöstä, jos repositorio on pitkään passiivinen. Käynnistä ajo tarvittaessa uudelleen.
- Sovellus tarkistaa julkaistun tiedoston viiden minuutin välein ja yrittää päivittää tänään näkyviä ESPN/NHL-ottelutilanteita suoraan selaimella. Selainrajapinta voi estää haun; silloin Actionsin tiedot ja tulospalvelulinkki toimivat vararatkaisuna.
- Käynnissä-laskuri näyttää vain lähteen vahvistaman ja enintään 45 minuuttia vanhan live-tilan. Aikataulun perusteella käynnissä oleva kilpailu merkitään arvioksi.
- Jos lähde kaatuu, viimeinen onnistunut tieto jää Actionsin välimuistiin ja lähteiden tilaan merkitään virhe. Välimuisti ei ole pysyvä arkisto. Ensimmäisellä asennuksella mukana on 23.12.2026 ladattu tapahtumatiedosto.
- Päivittäminen ei poista paikallisia asetuksia, omia tapahtumia tai suosikkeja, kun sivuston osoite pysyy samana. Asetuksista voi tallentaa ja palauttaa JSON-varmuuskopion; se ei sisällä verkkodataa.
- Palvelu on tarkoitettu henkilökohtaiseen, ei-kaupalliseen käyttöön. Tiedot ovat ulkopuolisia, julkisia lähteitä; tarkista kulloisetkin käyttöehdot ennen laajempaa levitystä. GitHubin julkisen repositorion Actions ja Pages toimivat ilman maksullista palvelinta; mahdolliset käyttörajat ja palveluehdot muuttuvat.

## 3. Tietolähteet ja kattavuus
- ESPN: 11 seurasarjaa, 6 maajoukkuekilpailua, ATP/WTA, PGA/DP World Tour/LPGA.
- NHL Web API: ottelut ja tilanne. NHL:n ja ESPN:n tarkempi ottelutieto yritetään hakea suoraan avatusta tapahtumasta.
- Jolpica F1: harjoitukset, aika-ajot, sprintit ja kilpailut, kun rajapinta tarjoaa tiedot. Vuoden 2027 F1-kisojen alkuajat on lisätty Formula 1:n 9.12.2026 virallisesta julkaisusta, koska Jolpica ei vielä palauttanut kauden 2027 tietoja. Ei keksittyjä aloitusaikoja.
- DORD: WRC, ERC, WEC ja GT World Challenge Europe. ICS-syötteet sisältävät lähteen omat ajankohdat, mutta eivät välttämättä erikoiskoekohtaisia aikatauluja. Virallinen kalenterilinkki löytyy Lähteet-näkymästä.
- Motorsport Radio: F2/F3, mutta haussa 23.12.2026 ei ollut tulevia merkintöjä. Virallisiin julkaistuihin kilpailuviikonloppuihin perustuva kausikalenteri on mukana; tarkat lähtöajat puuttuvat siihen asti, kun syöte tarjoaa ne.
- IBU: ampumahiihdon maailmancupin kilpailut. Snow-Online: maastohiihdon, mäkihypyn ja yhdistetyn kalenterit (ICS). Kolmannen osapuolen syötteet voivat sisältää puutteita tai muuttua.
- Timanttiliiga ja Dakar 2027: julkaistuihin lähteisiin perustuva käsin koottu kausikalenteri. Dakar-ajankohta on merkitty FIA:n ilmoituksen mukaisesti vielä varmistettavaksi. Nämä eivät ole itsestään päivittyviä lähteitä.
- Suomi U21/U17: lajivalinnat säilytetty. Automaattista toimivaa maksutonta syötettä ei vahvistettu; lisää tapahtumia sovelluksesta tai lähdetiedostoon. Mukana on alkuperäinen omat_tapahtumat.json; esimerkkiriviä ei näytetä.
- TV-opas on mahdollisten lähetyspalvelujen luettelo, ei vahvistettu TV-ohjelma. Tulosten piilotus piilottaa tuloslukemat ja yksityiskohtaiset tulokset, ei tapahtuman päättymistietoa.
- Suomalaisnäkymä etsii maajoukkueita sekä suomalaisuuteen viittaavia sanoja tapahtumatiedoista. Se ei sisällä kaikkia kilpailujen suomalaisten osallistujien nimiä. Suosikkihakusanat toimivat tapahtumien nimissä ja kuvauksissa.
- Omat tapahtumat tallentuvat selaimeen. Voit lisätä, muokata ja poistaa niitä. Repossa olevat `data/omat_tapahtumat.json` -tapahtumat näkyvät kaikille sivuston käyttäjille ja niitä muokataan repositoriossa.

## 4. Lisää kalenterisyöte
Muokkaa repositoriossa `lahteet.json`-tiedostoa. Lisää esimerkiksi oma oikea, julkinen ICS-kalenterin URL:
`{"sport":"winter","name":"Kalenterin nimi","url":"https://.../kalenteri.ics","website":"https://..."}`
Käytä yksilöllistä name-arvoa. Lajikoodit ovat config.js-tiedostossa. Julkaisun jälkeen seuraava Actions-ajo hakee syötteen. ICS-tuki sisältää koko päivän tapahtumat, UTC:n ja IANA-aikavyöhykkeet. Toistuvat RRULE-tapahtumat jätetään pois; tietolähteen aikavyöhyketön kellonaika tulkitaan Suomen ajaksi.

## 5. Paikallinen testaus
Tietokoneella ZIPin juurihakemistossa: `python -m http.server 8765`, sitten avaa http://localhost:8765.
Älä avaa index.html:ää suoraan file://-osoitteesta, sillä JSON-haku ja service worker eivät yleensä toimi.
Hae uudet tiedot tarvittaessa: `python scripts/update.py` (Python 3.9+ ja netti; ei pip-paketteja). Taustagrafiikat ovat valmiina assets-kansiossa. make_art.py on vain grafiikan uudelleenluontia varten (Pillow).
