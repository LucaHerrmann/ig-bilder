"""
Gemeinsame Bausteine fuer den Instagram-Zugang.

Verwendet die "Instagram API mit Instagram-Login": Das Instagram-Konto
autorisiert die App direkt, ohne Facebook-Seite und ohne Business-Portfolio.
Host ist deshalb graph.instagram.com - NICHT graph.facebook.com.
Siehe instagram/README.md, Abschnitt "Warum nicht ueber Facebook".
"""
import datetime
import os
import time

import requests
from dotenv import load_dotenv

PROJEKT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ENV_PFAD = os.path.join(PROJEKT, "secrets", ".env")
BASIS = "https://graph.instagram.com"


def token():
    load_dotenv(ENV_PFAD)
    wert = os.environ.get("INSTAGRAM_ACCESS_TOKEN")
    if not wert:
        raise SystemExit(
            "INSTAGRAM_ACCESS_TOKEN fehlt in secrets/.env.\n"
            "Einrichtung: instagram/README.md"
        )
    return wert


def hole(pfad, **params):
    params["access_token"] = params.get("access_token") or token()
    antwort = requests.get(f"{BASIS}/{pfad.lstrip('/')}", params=params, timeout=30)
    return antwort.json()


def sende(pfad, **params):
    params["access_token"] = params.get("access_token") or token()
    antwort = requests.post(f"{BASIS}/{pfad.lstrip('/')}", data=params, timeout=60)
    return antwort.json()


def pruefe(antwort, was):
    """Bricht mit lesbarer Meldung ab, statt einen KeyError zu werfen."""
    if isinstance(antwort, dict) and "error" in antwort:
        f = antwort["error"]
        raise SystemExit(
            f"{was} fehlgeschlagen:\n"
            f"  {f.get('message')}\n"
            f"  Typ {f.get('type')} | Code {f.get('code')} | Subcode {f.get('error_subcode')}"
        )
    return antwort


# --- Beitraege veroeffentlichen -------------------------------------------
# Instagram laedt Bilder nicht hoch, es HOLT sie von einer oeffentlichen URL.
# Die Kacheln liegen deshalb unter Website/ und werden mitdeployt.

def container(bild_url, caption=None, story=False, karussell_teil=False, alt=None):
    felder = {"image_url": bild_url}
    if story:
        felder["media_type"] = "STORIES"
    if karussell_teil:
        felder["is_carousel_item"] = "true"
    if caption and not karussell_teil:
        felder["caption"] = caption
    # Bildbeschreibung fuer Screenreader. Instagram erzeugt sonst automatisch
    # eine, die bei Textkacheln regelmaessig nichtssagend ausfaellt.
    if alt:
        felder["alt_text"] = alt[:1000]
    return pruefe(sende("me/media", **felder), "Container anlegen")["id"]


def karussell(bild_urls, caption, alt_texte=None):
    if not 2 <= len(bild_urls) <= 10:
        raise SystemExit(f"Karussell braucht 2 bis 10 Bilder, bekommen: {len(bild_urls)}")
    alt_texte = alt_texte or [None] * len(bild_urls)
    kinder = [container(u, karussell_teil=True, alt=a)
              for u, a in zip(bild_urls, alt_texte)]
    for k in kinder:
        warte_auf_fertig(k)
    antwort = sende("me/media", media_type="CAROUSEL",
                    children=",".join(kinder), caption=caption)
    return pruefe(antwort, "Karussell-Container anlegen")["id"]


def warte_auf_fertig(container_id, sekunden=90):
    """Instagram laedt das Bild asynchron. Vor dem Veroeffentlichen muss der
    Container FINISHED sein, sonst schlaegt media_publish fehl."""
    ende = time.time() + sekunden
    while time.time() < ende:
        stand = hole(container_id, fields="status_code,status")
        code = stand.get("status_code")
        if code == "FINISHED":
            return True
        if code == "ERROR":
            raise SystemExit(f"Instagram lehnt die Datei ab: {stand.get('status')}")
        time.sleep(3 if sekunden <= 90 else 10)
    raise SystemExit(f"Container {container_id} wurde nicht fertig (Zeitueberschreitung).")


def veroeffentliche(container_id, sekunden=90):
    warte_auf_fertig(container_id, sekunden)
    antwort = sende("me/media_publish", creation_id=container_id)
    return pruefe(antwort, "Veroeffentlichen")["id"]


def reel(video_url, caption, cover_url=None):
    """Reel-Container. share_to_feed=true: erscheint im Feed UND im Reels-Tab -
    sonst sehen ihn Follower im Raster nicht. Videos verarbeitet Instagram
    deutlich langsamer als Bilder, deshalb beim Veroeffentlichen laenger warten
    (veroeffentliche(cid, sekunden=600))."""
    felder = {"media_type": "REELS", "video_url": video_url,
              "caption": caption, "share_to_feed": "true"}
    if cover_url:
        felder["cover_url"] = cover_url
    return pruefe(sende("me/media", **felder), "Reel-Container anlegen")["id"]


# --- Token frisch halten ---------------------------------------------------

def erneuere_token():
    """Verlaengert den 60-Tage-Token um weitere 60 Tage und schreibt ihn
    zurueck in secrets/.env. Muss vor Ablauf laufen, sonst ist der Zugang weg."""
    alt = token()
    antwort = hole("refresh_access_token", grant_type="ig_refresh_token", access_token=alt)
    pruefe(antwort, "Token erneuern")
    neu = antwort["access_token"]
    tage = int(antwort.get("expires_in", 0)) // 86400

    with open(ENV_PFAD, encoding="utf-8") as f:
        zeilen = f.readlines()
    gefunden = False
    for i, z in enumerate(zeilen):
        if z.startswith("INSTAGRAM_ACCESS_TOKEN="):
            zeilen[i] = f"INSTAGRAM_ACCESS_TOKEN={neu}\n"
            gefunden = True
    if not gefunden:
        zeilen.append(f"INSTAGRAM_ACCESS_TOKEN={neu}\n")
    with open(ENV_PFAD, "w", encoding="utf-8") as f:
        f.writelines(zeilen)

    laeuft_ab = datetime.date.today() + datetime.timedelta(days=tage)
    print(f"Token erneuert, gueltig bis {laeuft_ab.strftime('%d.%m.%Y')} ({tage} Tage).")
    return neu


# --- Zins-Updates im Profil ------------------------------------------------
# Jede Woche soll genau EIN Zins-Update sichtbar sein: das neue wird angeheftet,
# das alte archiviert. Archivieren geht nur in der App - aber archivierte
# Beitraege fallen aus /me/media heraus, deshalb laesst sich pruefen, ob es
# erledigt ist. Erkennungsmerkmal ist der feste Anfang des Bildtexts, den
# entwurf_zinsupdate.py schreibt ("Diese Woche: 4,40 % fuer 10 Jahre ...").

import re as _re

_ZINS_MUSTER = _re.compile(r"^Diese Woche: [\d,]+ % f\u00fcr 10 Jahre")


def zins_beitraege(anzahl=25):
    """Sichtbare Zins-Updates, neuester zuerst."""
    d = hole("me/media", fields="id,timestamp,permalink,caption", limit=anzahl)
    if "error" in d:
        return None
    return [m for m in d.get("data", []) if _ZINS_MUSTER.match(m.get("caption") or "")]
