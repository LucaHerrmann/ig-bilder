"""
Beitraege auf der Facebook-Seite veroeffentlichen.

Anderer Weg als Instagram: Hier laeuft alles ueber graph.facebook.com mit einem
Seiten-Token, den wir uns aus dem Systemnutzer-Token der App "Claude_Ads" holen.
Vorteil gegenueber dem Instagram-Zugang: Ein Systemnutzer-Token laeuft nie ab,
es muss also nichts erneuert werden.

Mehrere Bilder ergeben auf Facebook ein Album. Das entsteht in zwei Schritten:
die Fotos einzeln unveroeffentlicht hochladen, dann einen Beitrag anlegen, der
sie als attached_media einbindet.
"""
import os

import requests
from dotenv import load_dotenv

PROJEKT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ENV_PFAD = os.path.join(PROJEKT, "secrets", ".env")
BASIS = "https://graph.facebook.com/v21.0"

_seiten_token = None


def _env(name):
    load_dotenv(ENV_PFAD)
    wert = os.environ.get(name)
    if not wert:
        raise SystemExit(f"{name} fehlt in secrets/.env - siehe instagram/README.md")
    return wert


def seiten_id():
    return _env("FACEBOOK_PAGE_ID")


def token():
    """Seiten-Token, abgeleitet aus dem Systemnutzer-Token. Wird einmal je Lauf
    geholt und gemerkt."""
    global _seiten_token
    if _seiten_token:
        return _seiten_token
    system = _env("META_ACCESS_TOKEN")
    antwort = requests.get(f"{BASIS}/{seiten_id()}",
                           params={"fields": "access_token,name", "access_token": system},
                           timeout=30).json()
    pruefe(antwort, "Seiten-Token holen")
    _seiten_token = antwort["access_token"]
    if os.environ.get("GITHUB_ACTIONS"):
        print(f"::add-mask::{_seiten_token}")   # Protokolle des oeffentlichen Repos
    return _seiten_token


def pruefe(antwort, was):
    if isinstance(antwort, dict) and "error" in antwort:
        f = antwort["error"]
        raise SystemExit(
            f"{was} fehlgeschlagen:\n"
            f"  {f.get('message')}\n"
            f"  Typ {f.get('type')} | Code {f.get('code')} | Subcode {f.get('error_subcode')}"
        )
    return antwort


def seite():
    """Name und Beitragszahl - fuer die Zugangspruefung."""
    return requests.get(f"{BASIS}/{seiten_id()}",
                        params={"fields": "name,fan_count,link", "access_token": token()},
                        timeout=30).json()


def _foto_hochladen(bild_url):
    """Laedt ein Foto unveroeffentlicht hoch und gibt seine ID zurueck.
    published=false ist wichtig - sonst erscheint jedes Bild als eigener Beitrag."""
    antwort = requests.post(f"{BASIS}/{seiten_id()}/photos",
                            data={"url": bild_url, "published": "false",
                                  "access_token": token()},
                            timeout=60).json()
    return pruefe(antwort, "Foto hochladen")["id"]


def veroeffentliche(bild_urls, text, link=None):
    """Ein Bild ergibt einen Foto-Beitrag, mehrere ein Album.
    Gibt die ID des Beitrags zurueck."""
    if not bild_urls:
        raise SystemExit("Keine Bilder uebergeben.")

    felder = {"message": text, "access_token": token()}
    if link:
        felder["link"] = link

    if len(bild_urls) == 1:
        felder["url"] = bild_urls[0]
        antwort = requests.post(f"{BASIS}/{seiten_id()}/photos", data=felder, timeout=60).json()
        return pruefe(antwort, "Beitrag veroeffentlichen").get("post_id") or antwort["id"]

    for i, u in enumerate(bild_urls):
        felder[f"attached_media[{i}]"] = '{"media_fbid":"%s"}' % _foto_hochladen(u)
    antwort = requests.post(f"{BASIS}/{seiten_id()}/feed", data=felder, timeout=60).json()
    return pruefe(antwort, "Album veroeffentlichen")["id"]


def beitrag_url(beitrag_id):
    nummer = beitrag_id.split("_")[-1]
    return f"https://www.facebook.com/{seiten_id()}/posts/{nummer}"


def video(pfad, text):
    """Laedt ein Video direkt als Datei auf die Seite - anders als bei Instagram
    braucht Facebook dafuer keine oeffentliche URL. Eigener Host fuer Uploads:
    graph-video.facebook.com. Gibt die Video-ID zurueck."""
    with open(pfad, "rb") as f:
        antwort = requests.post(
            f"https://graph-video.facebook.com/v21.0/{seiten_id()}/videos",
            data={"description": text, "access_token": token()},
            files={"source": (os.path.basename(pfad), f, "video/mp4")},
            timeout=600).json()
    return pruefe(antwort, "Video hochladen")["id"]


def video_url(video_id):
    return f"https://www.facebook.com/{seiten_id()}/videos/{video_id}"
