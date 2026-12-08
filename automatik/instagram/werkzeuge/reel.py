"""
Reels: Video vorbereiten und oeffentlich bereitstellen.

Warum es so gebaut ist:

- Instagram nimmt Videos beim Instagram-Login-Weg nur per `video_url` an. Das direkte
  Hochladen ("resumable upload") gibt es laut Meta-Doku nur mit Facebook-Login.
  Das Video muss also kurz oeffentlich erreichbar sein - wie die Kacheln auch.
- Die Kacheln laufen ueber raw.githubusercontent.com. Fuer Videos taugt das nicht:
  GitHub liefert MP4 dort als `application/octet-stream` aus, nicht als Video.
  jsDelivr zeigt auf dasselbe Repo und liefert korrekt `video/mp4`.
- jsDelivr bedient GitHub-Dateien nur bis 20 MB. Schon das 720p-Probevideo aus
  HeyGen hatte 19,8 MB. Deshalb wird jedes Video vorher mit FFmpeg neu kodiert:
  H.264, AAC 48 kHz, "faststart" - Instagram-konform und meist unter 10 MB
  (Probevideo: 19,8 -> 7,4 MB ohne sichtbaren Verlust).
- Die URL zeigt auf den Commit-Hash, nicht auf `main`. Ein Hash ist unveraenderlich,
  jsDelivr kann also nichts Veraltetes aus dem Cache liefern.

Hinweis: Nach dem Posten wird das Video aus dem Repo entfernt, bleibt aber in der
Git-Historie. Bei einem Reel pro Woche sind das grob 400 MB im Jahr - weit unter
den Grenzen von GitHub, sollte aber irgendwann einmal bereinigt werden.
"""
import json
import os
import shutil
import subprocess

import hochladen

ENTWUERFE = hochladen.ENTWUERFE
HOSTING = hochladen.HOSTING
KONTO, REPO = hochladen.KONTO, hochladen.REPO

GRENZE_MB = 18          # Abstand zur 20-MB-Grenze von jsDelivr
QUELLNAME = "video.mp4"
ZIELNAME = "reel.mp4"

KI_HINWEIS = "🤖 Dieses Video wurde mit einem KI-Avatar erstellt."


def ist_reel(entwurf):
    return os.path.exists(os.path.join(ENTWUERFE, entwurf, QUELLNAME))


def _ffmpeg():
    pfad = shutil.which("ffmpeg")
    if not pfad:
        raise SystemExit("FFmpeg nicht gefunden - wird fuer Reels gebraucht.")
    return pfad


def eckdaten(datei):
    """Dauer, Breite, Hoehe - zur Pruefung gegen die Reels-Vorgaben."""
    ausgabe = subprocess.run(
        [shutil.which("ffprobe") or "ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height:format=duration", "-of", "json", datei],
        capture_output=True, text=True).stdout
    d = json.loads(ausgabe or "{}")
    s = (d.get("streams") or [{}])[0]
    return float(d.get("format", {}).get("duration", 0)), s.get("width", 0), s.get("height", 0)


def vorbereiten(entwurf):
    """Kodiert video.mp4 Instagram-konform nach reel.mp4 im Entwurfsordner."""
    ordner = os.path.join(ENTWUERFE, entwurf)
    quelle, ziel = os.path.join(ordner, QUELLNAME), os.path.join(ordner, ZIELNAME)

    dauer, b, h = eckdaten(quelle)
    if not 3 <= dauer <= 900:
        raise SystemExit(f"Reels muessen 3 Sekunden bis 15 Minuten lang sein - Video hat {dauer:.0f} s.")
    if h and abs(b / h - 9 / 16) > 0.02:
        print(f"  Hinweis: Video ist {b}x{h}, nicht 9:16 - Instagram schneidet es zu.")

    for crf in (23, 26, 29):
        subprocess.run(
            [_ffmpeg(), "-v", "error", "-y", "-i", quelle,
             "-vf", "scale='min(1080,iw)':-2",
             "-c:v", "libx264", "-preset", "medium", "-crf", str(crf),
             "-maxrate", "3500k", "-bufsize", "7000k", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "128k", "-ar", "48000",
             "-movflags", "+faststart", ziel],
            check=True)
        mb = os.path.getsize(ziel) / 1048576
        if mb <= GRENZE_MB:
            break
    else:
        raise SystemExit(f"Video bleibt mit {mb:.1f} MB ueber {GRENZE_MB} MB - bitte kuerzer exportieren.")

    print(f"  Video vorbereitet: {dauer:.0f} s, {os.path.getsize(quelle)/1048576:.1f} MB -> "
          f"{mb:.1f} MB (CRF {crf})")
    return ziel


def bereitstellen(entwurf):
    """Legt reel.mp4 (und ggf. cover.png) ins Hosting-Repo, pusht und liefert die
    jsDelivr-URLs, festgenagelt auf den Commit."""
    hochladen.pruefe_hosting()
    ordner = os.path.join(ENTWUERFE, entwurf)
    ziel = os.path.join(HOSTING, "bilder", entwurf)
    os.makedirs(ziel, exist_ok=True)

    dateien = [ZIELNAME] + (["cover.png"] if os.path.exists(os.path.join(ordner, "cover.png")) else [])
    for d in dateien:
        shutil.copy2(os.path.join(ordner, d), os.path.join(ziel, d))

    hochladen.git("add", "-A")
    if hochladen.git("status", "--porcelain"):
        hochladen.git("commit", "-m", f"Reel fuer {entwurf}")
        hochladen.git("push", "origin", "main")
    sha = hochladen.git("rev-parse", "HEAD")

    basis = f"https://cdn.jsdelivr.net/gh/{KONTO}/{REPO}@{sha}/bilder/{entwurf}"
    video_url = f"{basis}/{ZIELNAME}"
    cover_url = f"{basis}/cover.png" if "cover.png" in dateien else None
    print(f"  bereitgestellt ueber jsDelivr (Commit {sha[:7]})")
    return video_url, cover_url


def mit_ki_hinweis(text):
    """Setzt den KI-Hinweis vor die Fusszeile ("—"), falls er noch fehlt.
    Grund: Art. 50 KI-Verordnung verlangt seit 02.08.2026 die Kennzeichnung
    KI-erzeugter Darstellungen von Personen. Das Label "KI-Info" laesst sich ueber
    die API nicht setzen - der Hinweis im Text gilt unabhaengig davon."""
    if not text or "KI-Avatar" in text or "KI erstellt" in text:
        return text
    zeilen = text.split("\n")
    for i, z in enumerate(zeilen):
        if z.strip() == "—":
            zeilen.insert(i, KI_HINWEIS + "\n")
            return "\n".join(zeilen)
    return text.rstrip() + "\n\n" + KI_HINWEIS
