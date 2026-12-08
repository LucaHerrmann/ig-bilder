"""
Rendert eine HTML-Vorlage zu einer fertigen Instagram-Kachel (PNG).

Kein Pillow, kein Node, kein ImageMagick - gerendert wird mit dem Chrome,
der ohnehin auf dem Rechner liegt. Vorteil gegenueber gezeichneten Bildern:
Die Kachel benutzt exakt die CSS-Farben und Webfonts der Website, und das
Layout laesst sich durch Anfassen von CSS aendern.

Aufruf:
    python instagram/werkzeuge/rendern.py story-zins.html story.png 1080 1920
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

PROJEKT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
VORLAGEN = os.path.join(PROJEKT, "instagram", "vorlagen")

CHROME_KANDIDATEN = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]


def finde_browser():
    for pfad in [os.environ.get("CHROME_PFAD", "")] + CHROME_KANDIDATEN:
        if pfad and os.path.exists(pfad):
            return pfad
    # Linux (GitHub Actions): Chrome liegt im Suchpfad
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        if shutil.which(name):
            return shutil.which(name)
    raise SystemExit("Kein Chrome oder Edge gefunden - Pfad in CHROME_KANDIDATEN ergaenzen.")


def fuelle(vorlage_name, werte):
    """Ersetzt {{PLATZHALTER}} und legt die gefuellte Datei neben die Vorlage,
    damit die relativen Verweise auf basis.css und logo.svg weiter stimmen."""
    quelle = os.path.join(VORLAGEN, vorlage_name)
    with open(quelle, encoding="utf-8") as f:
        html = f.read()

    for schluessel, wert in werte.items():
        html = html.replace("{{" + schluessel + "}}", str(wert))

    offen = [t.split("}}")[0] for t in html.split("{{")[1:]]
    if offen:
        raise SystemExit(f"Nicht gefuellte Platzhalter: {', '.join(sorted(set(offen)))}")

    ziel = os.path.join(VORLAGEN, f"_gefuellt_{os.getpid()}_{vorlage_name}")
    with open(ziel, "w", encoding="utf-8") as f:
        f.write(html)
    return ziel


def rendern(html_pfad, png_pfad, breite, hoehe):
    os.makedirs(os.path.dirname(os.path.abspath(png_pfad)), exist_ok=True)
    profil = tempfile.mkdtemp(prefix="ig-render-")
    befehl = [
        finde_browser(),
        "--headless=new",
        "--disable-gpu",
        "--hide-scrollbars",
        "--force-device-scale-factor=1",
        # Zeit fuer die Google Fonts. Ohne das rendert Chrome mit Ersatzschrift.
        "--virtual-time-budget=6000",
        f"--user-data-dir={profil}",
        f"--window-size={breite},{hoehe}",
        f"--screenshot={os.path.abspath(png_pfad)}",
        pathlib.Path(os.path.abspath(html_pfad)).as_uri(),
    ]
    if os.name != "nt":
        befehl.insert(1, "--no-sandbox")   # GitHub-Runner: ohne diese Option startet Chrome dort nicht
    ergebnis = subprocess.run(befehl, capture_output=True, text=True)
    if not os.path.exists(png_pfad):
        raise SystemExit(f"Chrome hat kein Bild erzeugt.\n{ergebnis.stderr[:800]}")
    return png_pfad


def erzeuge(vorlage_name, png_pfad, breite, hoehe, werte):
    gefuellt = fuelle(vorlage_name, werte)
    try:
        rendern(gefuellt, png_pfad, breite, hoehe)
    finally:
        os.remove(gefuellt)
    groesse = os.path.getsize(png_pfad) / 1024
    print(f"  {os.path.basename(png_pfad)}  {breite}x{hoehe}  {groesse:.0f} kB")
    return png_pfad


if __name__ == "__main__":
    if len(sys.argv) < 5:
        raise SystemExit(__doc__)
    vorlage, ziel, b, h = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    werte = json.loads(sys.argv[5]) if len(sys.argv) > 5 else {}
    erzeuge(vorlage, ziel, b, h, werte)
