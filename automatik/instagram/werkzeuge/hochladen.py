"""
Legt die Kacheln eines Entwurfs oeffentlich ab, damit Instagram sie abholen kann,
und liefert die URLs zurueck.

Hintergrund: Instagram laedt Bilder nicht hoch, es HOLT sie - genau einmal, im
Moment des Postens. Danach liegt das Bild auf Instagrams Servern. Diese Ablage
ist deshalb eine kurze Durchreiche, kein Archiv. Bewusst ein eigenes Repo und
nicht die Website: So loest kein Instagram-Bild je einen Deploy der Live-Seite aus.

    python instagram/werkzeuge/hochladen.py 2026-09-15-bauzinsen-beleihungsauslauf
    python instagram/werkzeuge/hochladen.py <entwurf> --aufraeumen
"""
import os
import shutil
import subprocess
import sys

PROJEKT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# Auf GitHub Actions ist das Repo ig-bilder selbst die Ablage und die Warteschlange
# liegt woanders - beides kommt dann aus der Umgebung (siehe automatik/lauf.py).
HOSTING = os.environ.get("IG_HOSTING") or os.path.join(PROJEKT, "instagram", "hosting")
ENTWUERFE = os.environ.get("IG_ENTWUERFE") or os.path.join(PROJEKT, "instagram", "entwuerfe")

KONTO = "LucaHerrmann"
REPO = "ig-bilder"
# raw.githubusercontent liefert die Datei sofort nach dem Push aus und setzt
# fuer PNG den richtigen Content-Type. GitHub Pages braeuchte erst einen Build.
BASIS_URL = f"https://raw.githubusercontent.com/{KONTO}/{REPO}/main/bilder"

GIT_NAME = "Jan-Luca Herrmann"
GIT_MAIL = "Luca.Herrmann@hypofact.de"


def git(*args, pruefen=True):
    ergebnis = subprocess.run(
        ["git", "-C", HOSTING, "-c", f"user.name={GIT_NAME}", "-c", f"user.email={GIT_MAIL}", *args],
        capture_output=True, text=True,
    )
    if pruefen and ergebnis.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} fehlgeschlagen:\n{ergebnis.stderr.strip()}")
    return ergebnis.stdout.strip()


def pushen():
    """Lokal und GitHub Actions schreiben ins selbe Repo - vorher den fremden
    Stand holen, sonst lehnt GitHub den Push ab."""
    git("pull", "--rebase", "--quiet", "origin", "main")
    git("push", "origin", "main")


def pruefe_hosting():
    if not os.path.isdir(os.path.join(HOSTING, ".git")):
        raise SystemExit(
            f"Die Bildablage fehlt: {HOSTING}\n"
            f"Einmalig anzulegen - siehe instagram/README.md, Abschnitt 'Bildablage'."
        )


def hochladen(entwurf):
    """Kopiert die PNG des Entwurfs ins Hosting-Repo, schiebt sie zu GitHub und
    gibt die oeffentlichen URLs in derselben Reihenfolge zurueck."""
    pruefe_hosting()
    quelle = os.path.join(ENTWUERFE, entwurf)
    if not os.path.isdir(quelle):
        raise SystemExit(f"Entwurf nicht gefunden: {quelle}")

    bilder = sorted(f for f in os.listdir(quelle) if f.lower().endswith(".png"))
    if not bilder:
        raise SystemExit(f"Keine PNG-Datei in {quelle}")

    ziel = os.path.join(HOSTING, "bilder", entwurf)
    os.makedirs(ziel, exist_ok=True)
    for b in bilder:
        shutil.copy2(os.path.join(quelle, b), os.path.join(ziel, b))

    git("add", "-A")
    if git("status", "--porcelain"):
        git("commit", "-m", f"Kacheln fuer {entwurf}")
        pushen()
        print(f"  {len(bilder)} Bild(er) hochgeladen")
    else:
        print("  unveraendert - nichts zu pushen")

    return [f"{BASIS_URL}/{entwurf}/{b}" for b in bilder]


def aufraeumen(entwurf):
    """Entfernt die Bilder wieder. Erst nach dem Posten aufrufen - Instagram hat
    das Bild dann bereits kopiert, der Beitrag bleibt unberuehrt."""
    pruefe_hosting()
    ziel = os.path.join(HOSTING, "bilder", entwurf)
    if not os.path.isdir(ziel):
        print("  nichts aufzuraeumen")
        return
    shutil.rmtree(ziel)
    git("add", "-A")
    if git("status", "--porcelain"):
        git("commit", "-m", f"Kacheln fuer {entwurf} entfernt")
        pushen()
        print("  Bilder entfernt")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    name = sys.argv[1]
    if "--aufraeumen" in sys.argv:
        aufraeumen(name)
    else:
        for u in hochladen(name):
            print(f"  {u}")
