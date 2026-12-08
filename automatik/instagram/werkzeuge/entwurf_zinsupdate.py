"""
Woechentlicher Zins-Beitrag: Chart, Beleihungsauslauf-Tabelle, Handlungsaufruf.

Datenquelle ist die eigene Website: https://online-finanzierungsspezialist.de/zinsdaten.php
Dieselbe Quelle, die auch den Zinschart und die Rechner auf der Seite speist -
dadurch zeigen Beitrag und Website immer dieselben Zahlen. Kein Abtippen,
keine veraltete konditionen.md.

Die Datei liefert:
  verlauf.datum / verlauf.reihen   Zinsverlauf seit 2011 fuer 5/10/15/20 Jahre
  beleihung.werte                  aktuelle Woche nach Beleihungsauslauf
  stand / veraltet                 Aktualitaet der Quelle

Quellenangabe auf den Kacheln bewusst nur "Bauzinsen-Monitor von facts42" -
das ist der Datendienst. Die dahinterliegenden Konditionsgeber sind Wettbewerber
und werden im eigenen Beitrag nicht genannt.

    python instagram/werkzeuge/entwurf_zinsupdate.py
"""
import datetime
import json
import os
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rendern import erzeuge

PROJEKT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
QUELLE_URL = "https://online-finanzierungsspezialist.de/zinsdaten.php"
MONAT = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]


def hole_daten():
    req = urllib.request.Request(QUELLE_URL, headers={"Accept": "application/json"})
    d = json.load(urllib.request.urlopen(req, timeout=30))
    if d.get("veraltet"):
        print("  WARNUNG: Die Quelle meldet sich selbst als veraltet.")
    return d


def tag(s):
    return datetime.date.fromisoformat(s)


def chart_svg(punkte, breite=900, hoehe=360):
    """Liniendiagramm als SVG. Eine Reihe, deshalb ohne Legende - der Titel
    benennt sie. Duenne Linie, zurueckgenommenes Raster, nur der letzte Punkt
    traegt ein Label."""
    werte = [w for _, w in punkte]
    lo, hi = min(werte), max(werte)
    spanne = max(hi - lo, 0.30)
    lo, hi = lo - spanne * 0.18, hi + spanne * 0.18
    links, rechts, oben, unten = 86, 28, 24, 52
    pb, ph = breite - links - rechts, hoehe - oben - unten

    def x(i):
        return links + pb * i / max(len(punkte) - 1, 1)

    def y(w):
        return oben + ph * (1 - (w - lo) / (hi - lo))

    teile = []

    # Waagerechtes Raster mit wenigen, runden Schritten
    schritt = 0.25 if (hi - lo) <= 1.2 else 0.5
    marke = round(lo / schritt) * schritt
    while marke <= hi:
        if marke >= lo:
            yy = y(marke)
            teile.append(f'<line x1="{links}" y1="{yy:.1f}" x2="{breite-rechts}" y2="{yy:.1f}" '
                         f'stroke="#e6e2d8" stroke-width="1.5"/>')
            beschriftung = f"{marke:.2f}".replace(".", ",")
            teile.append(f'<text x="{links-16}" y="{yy+9:.1f}" text-anchor="end" '
                         f'font-size="24" fill="#91929c">{beschriftung}&#160;%</text>')
        marke += schritt

    # Monatsbeschriftung, hoechstens sechs Stueck
    schrittweite = max(len(punkte) // 6, 1)
    for i in range(0, len(punkte), schrittweite):
        d = punkte[i][0]
        teile.append(f'<text x="{x(i):.1f}" y="{hoehe-18}" text-anchor="middle" '
                     f'font-size="23" fill="#91929c">{MONAT[d.month-1]}</text>')

    flaeche = (f'M {x(0):.1f} {oben+ph:.1f} ' +
               " ".join(f"L {x(i):.1f} {y(w):.1f}" for i, (_, w) in enumerate(punkte)) +
               f' L {x(len(punkte)-1):.1f} {oben+ph:.1f} Z')
    linie = "M " + " L ".join(f"{x(i):.1f} {y(w):.1f}" for i, (_, w) in enumerate(punkte))
    teile.append(f'<path d="{flaeche}" fill="#2563eb" opacity="0.08"/>')
    teile.append(f'<path d="{linie}" fill="none" stroke="#2563eb" stroke-width="3.5" '
                 f'stroke-linejoin="round" stroke-linecap="round"/>')

    lx, lw = x(len(punkte) - 1), punkte[-1][1]
    ly = y(lw)
    teile.append(f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="11" fill="#faf9f6"/>')
    teile.append(f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="7.5" fill="#a8781f"/>')

    return (f'<svg viewBox="0 0 {breite} {hoehe}" width="100%" '
            f'xmlns="http://www.w3.org/2000/svg" font-family="Inter Tight, sans-serif">'
            + "".join(teile) + "</svg>")


def main():
    d = hole_daten()
    verlauf, beleihung = d["verlauf"], d["beleihung"]
    reihe = verlauf["reihen"]["10"]
    daten = [(tag(s), w) for s, w in zip(verlauf["datum"], reihe) if w is not None]

    heute = daten[-1][0]
    letzte12 = [p for p in daten if p[0] >= heute - datetime.timedelta(days=365)]
    jetzt = daten[-1][1]

    def wert_vor(tage):
        ziel = heute - datetime.timedelta(days=tage)
        passend = [p for p in daten if p[0] <= ziel]
        return passend[-1][1] if passend else None

    vor_monat = wert_vor(30)
    delta = round(jetzt - vor_monat, 2) if vor_monat else 0.0
    richtung = "gestiegen" if delta > 0 else ("gesunken" if delta < 0 else "unverändert")

    woche = beleihung.get("zeitraum", {})
    stand = tag(beleihung["stand"])

    # Unbeaufsichtigt (Zeitplan auf GitHub) gilt: lieber kein Zins-Update als eins
    # mit alten Zahlen. Lokal bleibt es bei der Warnung, dort schaut ein Mensch drauf.
    if os.environ.get("IG_STRENG"):
        alter_verlauf = (datetime.date.today() - heute).days
        alter_tabelle = (datetime.date.today() - tag(woche.get("bis", beleihung["stand"]))).days
        if d.get("veraltet") or alter_verlauf > 4 or alter_tabelle > 14:
            raise SystemExit(
                f"Zinsdaten zu alt fuer ein automatisches Update: Verlauf {alter_verlauf} Tage, "
                f"Konditionstabelle {alter_tabelle} Tage, veraltet={d.get('veraltet')}. Kein Beitrag.")
    name = f"{heute:%Y-%m-%d}-zinsupdate"
    ziel = os.path.join(os.environ.get("IG_ENTWUERFE") or os.path.join(PROJEKT, "instagram", "entwuerfe"), name)
    os.makedirs(ziel, exist_ok=True)

    def pz(w):
        return f"{w:.2f}".replace(".", ",")

    zeilen = "".join(
        f"""<tr{' class="hebel"' if b == "eq80" else ''}><td>{bez}</td>"""
        f"""<td class="zins">{pz(beleihung['werte']['10'][b])}&nbsp;%</td>"""
        f"""<td>{pz(beleihung['werte']['15'][b])}&nbsp;%</td>"""
        f"""<td>{pz(beleihung['werte']['20'][b])}&nbsp;%</td></tr>"""
        for bez, b in [("bis 70&nbsp;%", "lt70"), ("80&nbsp;%", "eq80"), ("ab 90&nbsp;%", "gt90")])

    QUELLE = (f"Effektiver Jahreszins, Konditionswoche {tag(woche['von']):%d.%m.} bis "
              f"{tag(woche['bis']):%d.%m.%Y}. Quelle: Bauzinsen-Monitor von facts42. "
              f"Kein Angebot und keine Zusage.")

    slides = [
        ("ZINS-UPDATE", "beratung-expose-laptop.jpg", "&rarr;", "", f"""
          <h2>Bauzinsen<br><span class="blau">10 Jahre fest</span></h2>
          <div class="strich" style="margin-bottom:30px"></div>
          <div style="display:flex;align-items:baseline;gap:26px">
            <div class="gross" style="font-size:118px">{pz(jetzt)}&nbsp;%</div>
            <div style="font-size:30px;font-weight:600;color:{'#a8342a' if delta > 0 else '#1a7f4b' if delta < 0 else '#91929c'}">
              {'+' if delta > 0 else ''}{pz(delta)} zum Vormonat</div>
          </div>
          <div class="bildtext" style="margin-top:4px">Stand {heute:%d.%m.%Y}</div>
          <div style="margin-top:22px">{chart_svg(letzte12)}</div>
          <div class="bildtext" style="font-size:26px;margin-top:6px">Entwicklung der letzten zwölf Monate</div>
          <div class="fussnote">Effektiver Jahreszins, 10 Jahre Zinsbindung, 80&nbsp;%
            Beleihungsauslauf. <strong>Konditionen, die Banken aktuell anbieten</strong> &ndash;
            kein Durchschnitt abgeschlossener Vertr&auml;ge. Quelle: Bauzinsen-Monitor von facts42.</div>
        """),

        ("NACH BELEIHUNGSAUSLAUF", "hero-familie-haus.jpg", "&rarr;", "", f"""
          <h2>Was dein Eigenkapital<br><span class="blau">diese Woche wert ist</span></h2>
          <div class="strich" style="margin-bottom:40px"></div>
          <table class="staffel">
            <tr><th>Beleihungsauslauf</th><th>10 J.</th><th>15 J.</th><th>20 J.</th></tr>
            {zeilen}
          </table>
          <p style="margin-top:34px">Zwischen <strong>bis 70&nbsp;%</strong> und
            <strong>ab 90&nbsp;%</strong> liegen bei 10 Jahren
            <strong>{pz(beleihung['werte']['10']['gt90'] - beleihung['werte']['10']['lt70'])} Punkte</strong>.</p>
          <div class="fussnote">{QUELLE}</div>
        """),

        ("WAS JETZT Z&Auml;HLT", "schluesseluebergabe-paar.jpg", "&#9993;", "pfeil--aus", f"""
          <h2>Was du daraus<br><span class="blau">mitnimmst</span></h2>
          <div class="strich" style="margin-bottom:54px"></div>
          <ul class="liste">
            <li><strong>Der Zins ist nur die halbe Miete.</strong> Dein Beleihungsauslauf
              bewegt die Kondition oft st&auml;rker als der Markt in einem Monat.</li>
            <li><strong>Angebote sind befristet.</strong> Was heute gilt, gilt in drei
              Wochen nicht mehr automatisch.</li>
            <li><strong>Vergleichen schl&auml;gt warten.</strong> Mehrere Banken bringen
              in der Regel mehr als die Hoffnung auf fallende Zinsen.</li>
          </ul>
          <p style="margin-top:44px"><strong>Schreib mir eine Nachricht</strong> &ndash;
            wir rechnen deine Kondition unverbindlich durch.</p>
          <div class="fussnote">Aktuelle Zinsen jederzeit auf online-finanzierungsspezialist.de</div>
        """),
    ]

    print(f"=== {name} ===")
    print(f"  10 Jahre: {pz(jetzt)} % (Stand {heute:%d.%m.%Y}), {richtung} um {pz(abs(delta))} Punkte zum Vormonat")
    print(f"  Chartpunkte: {len(letzte12)} aus zwölf Monaten")
    print(f"  Konditionswoche: {tag(woche['von']):%d.%m.} bis {tag(woche['bis']):%d.%m.%Y}\n")
    for i, (pille, foto, pfeil, klasse, inhalt) in enumerate(slides, 1):
        erzeuge("karussell.html", os.path.join(ziel, f"slide-{i}.png"), 1080, 1350, {
            "PILLE": pille, "FOTO": foto, "PFEIL": pfeil,
            "PFEIL_KLASSE": klasse, "INHALT": inhalt,
        })
    # Texte gleich mitschreiben, damit der Wochenbeitrag ein einziger Befehl ist.
    w = beleihung["werte"]
    pfeil_wort = "nach oben" if delta > 0 else ("nach unten" if delta < 0 else "seitwärts")
    delta_satz = (f"{pz(abs(delta))} Punkte {'mehr' if delta > 0 else 'weniger'} als vor einem Monat"
                  if delta else "unverändert gegenüber dem Vormonat")
    spanne = round(w["10"]["gt90"] - w["10"]["lt70"], 2)
    zeitraum = f"{tag(woche['von']):%d.%m.}–{tag(woche['bis']):%d.%m.%Y}"

    ig_text = f"""Diese Woche: {pz(jetzt)} % für 10 Jahre Zinsbindung — {delta_satz}. Und was dein Eigenkapital daran ändert, steht auf Slide 2. 📊

Die Konditionen nach Beleihungsauslauf, Woche {zeitraum}:

🔹 bis 70 %: {pz(w['10']['lt70'])} % (10 J.) · {pz(w['15']['lt70'])} % (15 J.) · {pz(w['20']['lt70'])} % (20 J.)
🔹 80 %: {pz(w['10']['eq80'])} % · {pz(w['15']['eq80'])} % · {pz(w['20']['eq80'])} %
🔹 ab 90 %: {pz(w['10']['gt90'])} % · {pz(w['15']['gt90'])} % · {pz(w['20']['gt90'])} %

📌 Zwischen der besten und der schwächsten Stufe liegen bei 10 Jahren {pz(spanne)} Prozentpunkte. Dein Eigenkapital bewegt die Kondition damit oft stärker als der Markt in einem ganzen Monat.

Was du mitnehmen solltest:

✓ Der Zins ist nur die halbe Miete — der Beleihungsauslauf entscheidet mit.
✓ Angebote sind befristet. Was heute gilt, gilt in drei Wochen nicht automatisch.
✓ Vergleichen schlägt warten. Mehrere Banken bringen meist mehr als die Hoffnung auf fallende Zinsen.

Schreib mir eine Nachricht, dann rechnen wir deine Kondition unverbindlich durch. 🤝

—
Effektiver Jahreszins. Zinsverlauf Stand {heute:%d.%m.%Y}, Konditionen nach Beleihungsauslauf aus der Woche {zeitraum}. Quelle: Bauzinsen-Monitor von facts42. Das sind Konditionen, die Banken aktuell anbieten — kein Durchschnitt tatsächlich abgeschlossener Verträge. Werte sind indikativ und kein Angebot: dein Zinssatz hängt von Bonität, Objekt und Bank ab.

#bauzinsen #baufinanzierung #zinsupdate #eigenkapital #nordschwarzwald
"""

    fb_text = f"""Diese Woche: {pz(jetzt)} % für 10 Jahre Zinsbindung — {delta_satz}.

Die Konditionen nach Beleihungsauslauf, Woche {zeitraum}:

• bis 70 %: {pz(w['10']['lt70'])} % (10 J.) · {pz(w['15']['lt70'])} % (15 J.) · {pz(w['20']['lt70'])} % (20 J.)
• 80 %: {pz(w['10']['eq80'])} % · {pz(w['15']['eq80'])} % · {pz(w['20']['eq80'])} %
• ab 90 %: {pz(w['10']['gt90'])} % · {pz(w['15']['gt90'])} % · {pz(w['20']['gt90'])} %

Zwischen der besten und der schwächsten Stufe liegen bei 10 Jahren {pz(spanne)} Prozentpunkte. Das Eigenkapital bewegt die Kondition damit oft stärker als der Markt in einem ganzen Monat.

Angebote sind befristet, und ein Vergleich über mehrere Banken bringt in der Regel mehr als das Warten auf fallende Zinsen.

Schreiben Sie mir eine Nachricht, dann rechnen wir Ihre Kondition unverbindlich durch.

Immer aktuell auf der Website: https://online-finanzierungsspezialist.de/baufinanzierung-zinsen

—
Effektiver Jahreszins. Zinsverlauf Stand {heute:%d.%m.%Y}, Konditionen nach Beleihungsauslauf aus der Woche {zeitraum}. Quelle: Bauzinsen-Monitor von facts42. Angebotskonditionen, kein Durchschnitt abgeschlossener Verträge. Indikativ, kein Angebot.
"""

    alt_text = f"""# Bildbeschreibungen für Screenreader – eine Zeile je Slide, gleiche Reihenfolge wie die PNG-Dateien.
Liniendiagramm der Bauzinsen für 10 Jahre Zinsbindung über zwölf Monate, aktuell {pz(jetzt)} Prozent, {delta_satz}. Der Verlauf zeigt {pfeil_wort}. Stand {heute:%d.%m.%Y}.
Tabelle der Konditionen nach Beleihungsauslauf: bis 70 Prozent {pz(w['10']['lt70'])} Prozent auf 10 Jahre, {pz(w['15']['lt70'])} auf 15, {pz(w['20']['lt70'])} auf 20. Bei 80 Prozent {pz(w['10']['eq80'])}, {pz(w['15']['eq80'])}, {pz(w['20']['eq80'])}. Ab 90 Prozent {pz(w['10']['gt90'])}, {pz(w['15']['gt90'])}, {pz(w['20']['gt90'])}. Spanne bei 10 Jahren {pz(spanne)} Punkte.
Abschlusskachel mit drei Hinweisen: der Beleihungsauslauf entscheidet mit, Angebote sind befristet, Vergleichen schlägt Warten. Aufforderung, eine Nachricht zu schreiben.
"""
    for datei, inhalt in (("text.md", ig_text), ("text-fb.md", fb_text), ("alt.md", alt_text)):
        with open(os.path.join(ziel, datei), "w", encoding="utf-8") as f:
            f.write(inhalt)
    print("  Texte geschrieben: text.md, text-fb.md, alt.md")
    print("\n  Veroeffentlichen mit:")
    print(f"  python instagram/werkzeuge/posten.py {name}")
    return name, jetzt, delta, stand, beleihung, woche


if __name__ == "__main__":
    main()
