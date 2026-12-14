"""
Unbeaufsichtigter Posting-Lauf auf GitHub Actions (.github/workflows/posten.yml).

Seit 08.12.2026 auf ausdruecklichen Auftrag des Betreibers: Instagram und Facebook
werden ohne Rueckfrage bespielt, damit es auch bei ausgeschaltetem Laptop laeuft.

    python automatik/lauf.py thema   Montag:     naechsten Beitrag aus warteschlange/ posten
    python automatik/lauf.py zins    Donnerstag: Zins-Update aus den Live-Daten bauen und posten
    python automatik/lauf.py probe   alles pruefen, nichts veroeffentlichen

Die Werkzeuge unter automatik/instagram/werkzeuge/ sind Kopien aus dem Projekt
(instagram/werkzeuge/), abgeglichen mit automatik_sync.py. Hier nicht von Hand aendern.

Zugangsdaten kommen aus den Repository-Secrets:
    INSTAGRAM_ACCESS_TOKEN   eigene Kopie, unabhaengig vom Token auf dem Laptop
    META_ACCESS_TOKEN        Systemnutzer Claude_Ads (Facebook-Seite)
    FACEBOOK_PAGE_ID
    GH_PAT                   optional: darf Secrets dieses Repos schreiben. Dann
                             verlaengert der Lauf den Instagram-Token selbst.
"""
import base64
import datetime
import os
import shutil
import subprocess
import sys

import requests

try:
    sys.stdout.reconfigure(encoding="utf-8")
except (AttributeError, OSError):
    pass

HIER = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HIER)
WERKZEUGE = os.path.join(HIER, "instagram", "werkzeuge")
WARTESCHLANGE = os.path.join(HIER, "warteschlange")
ZINS = os.path.join(HIER, "zins")
VEROEFFENTLICHT = os.path.join(HIER, "veroeffentlicht")
TOKEN_STAND = os.path.join(HIER, "token-stand.txt")
REPO_NAME = os.environ.get("GITHUB_REPOSITORY", "LucaHerrmann/ig-bilder")
VORRAT_WARNUNG = 3          # weniger Themen in der Warteschlange -> Hinweis
TOKEN_WARNUNG_TAGE = 45     # Token gilt 60 Tage

os.environ["IG_HOSTING"] = REPO
sys.path.insert(0, WERKZEUGE)
import ig       # noqa: E402  (braucht IG_HOSTING nicht, aber denselben Pfad)
import fb       # noqa: E402


def hinweis(text):
    print(f"::warning::{text}")


def git(*args):
    subprocess.run(["git", "-C", REPO, "-c", "user.name=Jan-Luca Herrmann",
                    "-c", "user.email=Luca.Herrmann@hypofact.de", *args], check=True)


def festhalten(nachricht):
    git("add", "-A", "automatik")
    if subprocess.run(["git", "-C", REPO, "diff", "--cached", "--quiet"]).returncode:
        git("commit", "-q", "-m", nachricht)
        git("pull", "--rebase", "--quiet", "origin", "main")
        git("push", "-q", "origin", "main")


# --- Token ------------------------------------------------------------------

def secret_schreiben(name, wert, pat):
    """Repository-Secret ueber die GitHub-API setzen (verschluesselt mit dem
    oeffentlichen Schluessel des Repos, wie es die API verlangt)."""
    from nacl import encoding, public
    kopf = {"Authorization": f"Bearer {pat}", "Accept": "application/vnd.github+json"}
    basis = f"https://api.github.com/repos/{REPO_NAME}/actions/secrets"
    schluessel = requests.get(f"{basis}/public-key", headers=kopf, timeout=30)
    schluessel.raise_for_status()
    k = schluessel.json()
    box = public.SealedBox(public.PublicKey(k["key"].encode(), encoding.Base64Encoder()))
    verschluesselt = base64.b64encode(box.encrypt(wert.encode())).decode()
    antwort = requests.put(f"{basis}/{name}", headers=kopf, timeout=30,
                           json={"encrypted_value": verschluesselt, "key_id": k["key_id"]})
    antwort.raise_for_status()


def token_pflegen():
    """Mit GH_PAT: Token verlaengern und als Secret zurueckschreiben - dann braucht
    es den Laptop nie. Ohne GH_PAT: der Laptop schiebt seinen Token montags hoch
    (wartung.py); hier wird nur das Alter geprueft."""
    pat = os.environ.get("GH_PAT")
    if pat:
        alt = ig.token()
        antwort = ig.hole("refresh_access_token", grant_type="ig_refresh_token", access_token=alt)
        if "error" in antwort:
            hinweis(f"Token-Verlaengerung fehlgeschlagen: {antwort['error'].get('message')}")
        else:
            neu = antwort["access_token"]
            print(f"::add-mask::{neu}")
            secret_schreiben("INSTAGRAM_ACCESS_TOKEN", neu, pat)
            os.environ["INSTAGRAM_ACCESS_TOKEN"] = neu
            with open(TOKEN_STAND, "w", encoding="utf-8") as f:
                f.write(f"{datetime.date.today():%Y-%m-%d} GitHub Actions\n")
            print("  Instagram-Token verlaengert und als Secret gespeichert")
            return
    if os.path.exists(TOKEN_STAND):
        with open(TOKEN_STAND, encoding="utf-8") as f:
            stand = datetime.date.fromisoformat(f.read().split()[0])
        alter = (datetime.date.today() - stand).days
        print(f"  Instagram-Token zuletzt erneuert am {stand:%d.%m.%Y} ({alter} Tage)")
        if alter > TOKEN_WARNUNG_TAGE:
            hinweis(f"Instagram-Token ist {alter} Tage alt und laeuft nach 60 Tagen ab. "
                    "Laptop einschalten (Montag) oder GH_PAT einrichten.")


def zugang_pruefen():
    konto = ig.pruefe(ig.hole("me", fields="username,account_type"), "Instagram-Konto")
    print(f"  Instagram: @{konto['username']} ({konto['account_type']})")
    seite = fb.pruefe(fb.seite(), "Facebook-Seite")
    print(f"  Facebook:  {seite.get('name')}")


# --- Beitraege ----------------------------------------------------------------

def warteschlange():
    if not os.path.isdir(WARTESCHLANGE):
        return []
    return sorted(e for e in os.listdir(WARTESCHLANGE)
                  if os.path.isdir(os.path.join(WARTESCHLANGE, e)) and not e.startswith("_"))


def zins_bauen():
    os.makedirs(ZINS, exist_ok=True)
    umgebung = dict(os.environ, IG_ENTWUERFE=ZINS, IG_STRENG="1")
    subprocess.run([sys.executable, os.path.join(WERKZEUGE, "entwurf_zinsupdate.py")],
                   env=umgebung, check=True)
    return ZINS, sorted(os.listdir(ZINS))[-1]


def posten(ordner, name):
    umgebung = dict(os.environ, IG_ENTWUERFE=ordner)
    code = subprocess.run([sys.executable, os.path.join(WERKZEUGE, "posten.py"), name, "--ja"],
                          env=umgebung).returncode
    if code not in (0, 3):
        # Unklar, ob Instagram schon veroeffentlicht hat. Den Beitrag deshalb aus dem
        # Weg raeumen, damit ihn kein spaeterer Lauf ein zweites Mal postet.
        if ordner == WARTESCHLANGE:
            os.rename(os.path.join(ordner, name), os.path.join(ordner, f"_fehler-{name}"))
            festhalten(f"Fehlgeschlagen, zurueckgestellt: {name}")
        raise SystemExit(f"posten.py ist mit Code {code} abgebrochen - siehe Ausgabe oben. "
                         f"Im Profil pruefen, ob der Beitrag trotzdem erschienen ist.")
    return code


def ablegen(ordner, name):
    """Nach dem Posten: Texte als Nachweis aufheben, Bilder weg (die liegen jetzt bei
    Instagram und Facebook). Aus der Warteschlange entfernt, damit nichts doppelt kommt."""
    ziel = os.path.join(VEROEFFENTLICHT, name)
    os.makedirs(ziel, exist_ok=True)
    quelle = os.path.join(ordner, name)
    for datei in os.listdir(quelle):
        if datei.endswith(".md"):
            shutil.copy2(os.path.join(quelle, datei), os.path.join(ziel, datei))
    with open(os.path.join(ziel, "veroeffentlicht.txt"), "w", encoding="utf-8") as f:
        f.write(f"{datetime.datetime.now():%Y-%m-%d %H:%M} durch GitHub Actions\n")
    shutil.rmtree(quelle)


def thema_kuerzlich(tage=3):
    """Name eines Themenbeitrags, der in den letzten `tage` Tagen veroeffentlicht wurde,
    sonst None. Schuetzt vor Doppelposts, wenn GitHub einen Zeitplan-Lauf stark
    verspaetet startet und der Beitrag inzwischen von Hand angestossen wurde."""
    if not os.path.isdir(VEROEFFENTLICHT):
        return None
    grenze = datetime.datetime.now() - datetime.timedelta(days=tage)
    for name in os.listdir(VEROEFFENTLICHT):
        if name.endswith("zinsupdate"):
            continue
        nachweis = os.path.join(VEROEFFENTLICHT, name, "veroeffentlicht.txt")
        try:
            with open(nachweis, encoding="utf-8") as f:
                zeit = datetime.datetime.strptime(f.read()[:16], "%Y-%m-%d %H:%M")
        except (OSError, ValueError):
            continue
        if zeit >= grenze:
            return name
    return None


def main():
    modus = sys.argv[1] if len(sys.argv) > 1 else "probe"
    if modus not in ("thema", "zins", "probe"):
        raise SystemExit(__doc__)
    print(f"=== Lauf: {modus} ({datetime.datetime.now():%d.%m.%Y %H:%M}) ===")

    token_pflegen()
    zugang_pruefen()
    vorrat = warteschlange()
    print(f"  Warteschlange: {len(vorrat)} Beitrag/Beitraege" + (f", naechster: {vorrat[0]}" if vorrat else ""))
    if len(vorrat) < VORRAT_WARNUNG:
        hinweis(f"Nur noch {len(vorrat)} Themenbeitraege in der Warteschlange - nachfuellen.")

    if modus == "probe":
        ordner, name = zins_bauen()
        print(f"\n  Probe: Zins-Update {name} gebaut, nichts veroeffentlicht.")
        shutil.rmtree(ZINS, ignore_errors=True)
        festhalten("Probelauf: Token-Stand")
        return

    if modus == "thema":
        if not vorrat:
            raise SystemExit("Warteschlange leer - kein Themenbeitrag heute. Bitte nachfuellen.")
        frisch = thema_kuerzlich()
        if frisch:
            print(f"  Themenbeitrag {frisch} kam erst in den letzten 3 Tagen - "
                  f"kein zweiter (z. B. verspaeteter Zeitplan nach Lauf von Hand).")
            return
        ordner, name = WARTESCHLANGE, vorrat[0]
    else:
        ordner, name = zins_bauen()

    if os.path.isdir(os.path.join(VEROEFFENTLICHT, name)):
        print(f"  {name} ist bereits veroeffentlicht - nichts zu tun.")
        shutil.rmtree(ZINS, ignore_errors=True)
        return
    code = posten(ordner, name)
    ablegen(ordner, name)
    shutil.rmtree(ZINS, ignore_errors=True)
    festhalten(f"Veroeffentlicht: {name}")
    if code == 3:
        raise SystemExit("Instagram veroeffentlicht, Facebook fehlgeschlagen - Facebook von Hand nachholen.")


if __name__ == "__main__":
    main()
