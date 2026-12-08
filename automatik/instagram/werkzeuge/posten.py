"""
Veroeffentlicht einen freigegebenen Entwurf auf Instagram.

*** DIESES SKRIPT POSTET OEFFENTLICH. *** Es fragt vorher nach.

Ein Entwurf ist ein Ordner unter instagram/entwuerfe/:

    2026-09-15-zins-kw38/
        bild.png        einzelnes Bild  -> Feed-Beitrag oder Story
        slide-1.png     mehrere Bilder  -> Karussell (alphabetisch sortiert)
        slide-2.png
        text.md         Bildtext; erste Zeile "story" macht daraus eine Story

    2026-10-20-reel-leasing/
        video.mp4       -> Reel (z. B. der Export aus HeyGen)
        cover.png       optional: Titelbild fuer Raster und Reels-Tab
        text.md         Bildtext
        text-fb.md      optional: auch als Video auf die Facebook-Seite

Instagram laedt Dateien nicht hoch, es HOLT sie von einer oeffentlichen URL.
Bilder und Videos gehen deshalb kurz in das Repo ig-bilder (siehe hochladen.py
und reel.py) und werden nach dem Posten wieder entfernt.

    python instagram/werkzeuge/posten.py 2026-09-15-zins-kw38
"""
import os
import sys

import requests

# Der Bildtext enthaelt Emojis. Die Windows-Konsole faellt sonst auf cp1252
# zurueck und bricht beim Ausgeben mit UnicodeEncodeError ab.
try:
    sys.stdout.reconfigure(encoding="utf-8")
except (AttributeError, OSError):
    pass

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fb
import hochladen
import ig
import reel

PROJEKT = ig.PROJEKT
ENTWUERFE = os.environ.get("IG_ENTWUERFE") or os.path.join(PROJEKT, "instagram", "entwuerfe")
# --ja: ohne Rueckfrage posten. Nur fuer den Zeitplan auf GitHub (automatik/lauf.py) -
# dort hat der Betreiber das automatische Posten am 08.12.2026 ausdruecklich beauftragt.
OHNE_RUECKFRAGE = "--ja" in sys.argv


def lade_entwurf(name):
    ordner = os.path.join(ENTWUERFE, name)
    if not os.path.isdir(ordner):
        vorhanden = sorted(e for e in os.listdir(ENTWUERFE)
                           if os.path.isdir(os.path.join(ENTWUERFE, e)))
        raise SystemExit(f"Entwurf '{name}' nicht gefunden.\nVorhanden: {', '.join(vorhanden) or 'keiner'}")

    bilder = sorted(f for f in os.listdir(ordner) if f.lower().endswith(".png"))
    if not bilder:
        raise SystemExit(f"Keine PNG-Datei in {ordner}")

    text_pfad = os.path.join(ordner, "text.md")
    if not os.path.exists(text_pfad):
        raise SystemExit(f"text.md fehlt in {ordner}")
    with open(text_pfad, encoding="utf-8") as f:
        roh = f.read().strip()

    story = False
    if roh.lower().startswith("story"):
        story = True
        roh = roh.split("\n", 1)[1].strip() if "\n" in roh else ""

    # Bildbeschreibungen fuer Screenreader: eine nicht-leere Zeile je Bild,
    # in derselben Reihenfolge wie die PNG-Dateien. Fehlt die Datei, erzeugt
    # Instagram selbst eine Beschreibung - bei Textkacheln meist unbrauchbar.
    alt_pfad = os.path.join(ordner, "alt.md")
    alt_texte = []
    if os.path.exists(alt_pfad):
        with open(alt_pfad, encoding="utf-8") as f:
            alt_texte = [z.strip() for z in f if z.strip() and not z.startswith("#")]
        if len(alt_texte) != len(bilder):
            raise SystemExit(
                f"alt.md hat {len(alt_texte)} Beschreibungen, es gibt aber {len(bilder)} Bilder."
            )
    else:
        print(f"  Hinweis: keine alt.md in {ordner} - Beitrag ohne Bildbeschreibungen")

    # Eigene Fassung fuer die Facebook-Seite. Liegt sie vor, geht der Beitrag
    # zusaetzlich dorthin - sonst nur auf Instagram. Bewusst ein eigener Text:
    # Hashtags bringen auf Facebook nichts, Links dafuer schon.
    fb_pfad = os.path.join(ordner, "text-fb.md")
    fb_text = None
    if os.path.exists(fb_pfad):
        with open(fb_pfad, encoding="utf-8") as f:
            fb_text = f.read().strip()

    return bilder, roh, story, alt_texte, fb_text


def pruefe_erreichbar(urls):
    """Ein Bild, das Instagram nicht laden kann, laesst den Container mit einer
    nichtssagenden Meldung scheitern. Lieber vorher selbst nachsehen."""
    for u in urls:
        try:
            antwort = requests.head(u, timeout=15, allow_redirects=True)
        except requests.RequestException as f:
            raise SystemExit(f"Bild nicht erreichbar: {u}\n  {f}")
        if antwort.status_code != 200:
            raise SystemExit(
                f"Bild nicht erreichbar: {u}\n"
                f"  HTTP {antwort.status_code} - liegt es auf der Website und ist der Deploy durch?"
            )
    print(f"  {len(urls)} Bild(er) oeffentlich erreichbar")


def lies(ordner, datei):
    pfad = os.path.join(ordner, datei)
    if not os.path.exists(pfad):
        return None
    with open(pfad, encoding="utf-8") as f:
        return f.read().strip()


def posten_reel(name, bestaetigt=False):
    """Reel auf Instagram und - mit text-fb.md - als Video auf die Facebook-Seite.
    Reihenfolge wie bei Bildern: erst Instagram, dann Facebook, dann aufraeumen."""
    ordner = os.path.join(ENTWUERFE, name)
    caption = lies(ordner, "text.md")
    if not caption:
        raise SystemExit(f"text.md fehlt in {ordner}")
    caption = reel.mit_ki_hinweis(caption)
    fb_text = lies(ordner, "text-fb.md")
    fb_text = reel.mit_ki_hinweis(fb_text) if fb_text else None
    auch_facebook = bool(fb_text) and "--nur-instagram" not in sys.argv

    print(f"\n=== Reel {name} ===")
    pfad = reel.vorbereiten(name)
    konto = ig.pruefe(ig.hole("me", fields="username"), "Konto abfragen")
    ziele = [f"Instagram @{konto['username']}"] + (["Facebook-Seite"] if auch_facebook else [])
    vorschau = caption if len(caption) <= 300 else caption[:300] + " ..."
    print(f"  Bildtext  {vorschau}")
    print(f"\n  Ziel: {' und '.join(ziele)}")
    print("  KI-Hinweis steht im Text. Das Label 'KI-Info' laesst sich per API nicht setzen.")
    if not bestaetigt:
        print(f"\n  *** Das veroeffentlicht oeffentlich auf {len(ziele)} Kanal/Kanaelen. ***")
        if input("  Zum Bestaetigen 'posten' eingeben: ").strip().lower() != "posten":
            raise SystemExit("  Abgebrochen - nichts veroeffentlicht, nichts hochgeladen.")

    print("\n  Video bereitstellen ...")
    video_url, cover_url = reel.bereitstellen(name)
    pruefe_erreichbar([video_url])

    print("\n  Instagram: Reel anlegen, Verarbeitung dauert einige Minuten ...")
    cid = ig.reel(video_url, caption, cover_url)
    bid = ig.veroeffentliche(cid, sekunden=600)
    link = ig.hole(bid, fields="permalink").get("permalink", bid)
    print(f"  Instagram: veroeffentlicht - {link}")

    if auch_facebook:
        print("\n  Facebook: Video hochladen ...")
        try:
            print(f"  Facebook: {fb.video_url(fb.video(pfad, fb_text))}")
        except SystemExit as f:
            print(f"  Facebook FEHLGESCHLAGEN: {f}")
            print("  Das Reel auf Instagram steht bereits. Facebook spaeter nachholen.")

    print("\n  Ablage aufraeumen ...")
    hochladen.aufraeumen(name)
    print("\n  In der App noch erledigen: Label 'KI-Info' am Reel setzen (Bearbeiten).")


def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    name = sys.argv[1]
    if reel.ist_reel(name):
        return posten_reel(name)
    bilder, caption, story, alt_texte, fb_text = lade_entwurf(name)
    # Stories gibt es auf der Facebook-Seite nicht - die bleiben Instagram vorbehalten.
    auch_facebook = bool(fb_text) and not story and "--nur-instagram" not in sys.argv

    art = "Story" if story else ("Karussell" if len(bilder) > 1 else "Feed-Beitrag")
    print(f"\n=== Entwurf {name} ===")
    print(f"  Art       {art}")
    print(f"  Bilder    {', '.join(bilder)}")
    if caption:
        vorschau = caption if len(caption) <= 300 else caption[:300] + " ..."
        print(f"  Bildtext  {vorschau}")

    konto = ig.pruefe(ig.hole("me", fields="username"), "Konto abfragen")
    ziele = [f"Instagram @{konto['username']}"]
    if auch_facebook:
        s = fb.pruefe(fb.seite(), "Seite abfragen")
        ziele.append(f"Facebook-Seite '{s.get('name')}'")
        vorschau = fb_text if len(fb_text) <= 300 else fb_text[:300] + " ..."
        print(f"  FB-Text   {vorschau}")
    elif story and fb_text:
        print("  Hinweis: text-fb.md vorhanden, aber Stories gibt es auf Seiten nicht.")

    print(f"\n  Ziel: {' und '.join(ziele)}")
    print(f"\n  *** Das veroeffentlicht oeffentlich auf {len(ziele)} Kanal/Kanaelen. ***")
    if OHNE_RUECKFRAGE:
        print("  --ja: keine Rueckfrage (Zeitplan)")
    elif input("  Zum Bestaetigen 'posten' eingeben: ").strip().lower() != "posten":
        raise SystemExit("  Abgebrochen - nichts veroeffentlicht, nichts hochgeladen.")

    # Erst nach der Bestaetigung hochladen - ein Abbruch soll nichts hinterlassen.
    print("\n  Bilder bereitstellen ...")
    urls = hochladen.hochladen(name)
    pruefe_erreichbar(urls)

    print("\n  Container anlegen ...")
    if len(urls) > 1:
        if story:
            raise SystemExit("Stories nehmen nur ein Bild - mehrere PNG gefunden.")
        cid = ig.karussell(urls, caption, alt_texte)
    else:
        cid = ig.container(urls[0], caption=caption, story=story,
                           alt=alt_texte[0] if alt_texte else None)

    print("  Instagram laedt das Bild ...")
    beitrag_id = ig.veroeffentliche(cid)
    print(f"\n  Instagram: veroeffentlicht, Beitrags-ID {beitrag_id}")
    if story:
        print("  Die Story ist 24 Stunden sichtbar.")

    # Facebook zuletzt - und vor dem Aufraeumen, denn auch Facebook holt die
    # Bilder erst von der oeffentlichen URL. Ein Fehler hier darf den bereits
    # veroeffentlichten Instagram-Beitrag nicht mehr umwerfen.
    fb_fehler = False
    if auch_facebook:
        print("\n  Facebook: Beitrag anlegen ...")
        try:
            fb_id = fb.veroeffentliche(urls, fb_text)
            print(f"  Facebook: veroeffentlicht - {fb.beitrag_url(fb_id)}")
        except SystemExit as f:
            fb_fehler = True
            print(f"  Facebook FEHLGESCHLAGEN: {f}")
            print("  Der Instagram-Beitrag steht bereits. Facebook spaeter nachholen.")

    # Beide haben die Bilder jetzt kopiert - die Durchreiche wird nicht mehr
    # gebraucht. Die Beitraege bleiben davon unberuehrt.
    print("\n  Bildablage aufraeumen ...")
    hochladen.aufraeumen(name)
    if fb_fehler:
        # Exitcode 3 = Instagram steht, Facebook fehlt. Der Zeitplan meldet das,
        # postet Instagram aber nicht noch einmal.
        sys.exit(3)


if __name__ == "__main__":
    main()
