"""Dateien, die beim Kunden hinterlegt sind und an jede Rechnung gehängt werden.

Die Kopien im Datenordner heißen nach ihrer Prüfsumme und werden nie verändert oder gelöscht."""
import hashlib
from pathlib import Path

from kern import Fehler, datum

ORDNER = "anlagen"


def pfad(speicher, anlage):
    return speicher.ordner / ORDNER / anlage["datei"]


def uebernehmen(speicher, liste):
    """Kopiert neu gewählte Dateien („quelle“) in den Datenordner und liefert die Einträge,
    wie sie beim Kunden gespeichert werden."""
    fertig = []
    for a in liste:
        a = dict(a)
        a["titel"] = a.get("titel", "").strip() or Path(a["name"]).stem
        a["gueltig_bis"] = a.get("gueltig_bis", "").strip()
        if a["gueltig_bis"]:
            datum(a["gueltig_bis"])
        quelle = a.pop("quelle", None)
        if quelle:
            try:
                inhalt = Path(quelle).read_bytes()
            except OSError as e:
                raise Fehler(f"Die Datei konnte nicht gelesen werden:\n{e}")
            if not inhalt.startswith(b"%PDF"):
                raise Fehler(f"Anhängen lassen sich nur PDF-Dateien:\n{quelle}")
            a["datei"] = hashlib.sha256(inhalt).hexdigest()[:16] + ".pdf"
            ziel = pfad(speicher, a)
            if not ziel.is_file():
                ziel.parent.mkdir(parents=True, exist_ok=True)
                ziel.write_bytes(inhalt)
        fertig.append(a)
    return fertig


def fuer(rechnung, kunde):
    """Was an diese Rechnung gehängt werden soll: alles vom Kunden außer dem Abgewählten."""
    ohne = set(rechnung.get("ohne_anlagen", []))
    return [a for a in (kunde or {}).get("anlagen", []) if a["datei"] not in ohne]


def _inhalt(speicher, anlage):
    """Die Datei, oder None, wenn sie fehlt oder nicht mehr zu ihrer Prüfsumme passt."""
    try:
        inhalt = pfad(speicher, anlage).read_bytes()
    except OSError:
        return None
    return inhalt if anlage["datei"].startswith(hashlib.sha256(inhalt).hexdigest()[:16]) else None


def warnungen(speicher, rechnung, kunde):
    meldungen = []
    for a in fuer(rechnung, kunde):
        if _inhalt(speicher, a) is None:
            meldungen.append(f"„{a['titel']}“ fehlt und wird nicht angehängt.")
        elif a["gueltig_bis"] and datum(a["gueltig_bis"]) < datum(rechnung["datum"]):
            meldungen.append(f"„{a['titel']}“ war nur bis {a['gueltig_bis']} gültig.")
    return meldungen


def laden(speicher, rechnung, kunde, belegt=()):
    """[(Dateiname, Eintrag, Inhalt)] der vorhandenen Anlagen; die Namen sind eindeutig und
    stoßen nicht mit den belegten zusammen."""
    vergeben = {n.casefold() for n in (*belegt, "sha256.txt")}
    geladen = []
    for a in fuer(rechnung, kunde):
        inhalt = _inhalt(speicher, a)
        if inhalt is None:
            continue
        stamm = Path(a["name"]).stem or "Anlage"
        name, nummer = f"{stamm}.pdf", 2
        while name.casefold() in vergeben:
            name, nummer = f"{stamm}_{nummer}.pdf", nummer + 1
        vergeben.add(name.casefold())
        geladen.append((name, a, inhalt))
    return geladen
