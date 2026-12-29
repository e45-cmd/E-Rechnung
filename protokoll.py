"""Änderungsprotokoll: nur anhängen, über Prüfsummen verkettet.

Eingetragen wird in derselben Transaktion wie die Änderung (der Aufrufer hält „with db“)."""
import csv
import getpass
import hashlib
import json
from datetime import datetime

SPALTEN = ("zeit", "benutzer", "aktion", "art", "objekt", "text")
TITEL = ("Zeit", "Benutzer", "Aktion", "Art", "Objekt", "Beschreibung")
TABELLE = """CREATE TABLE IF NOT EXISTS protokoll(
    id INTEGER PRIMARY KEY AUTOINCREMENT, zeit TEXT, benutzer TEXT, aktion TEXT, art TEXT,
    objekt TEXT, text TEXT, summe TEXT);"""


def _benutzer():
    try:
        return getpass.getuser()
    except (OSError, KeyError, ImportError):
        return "unbekannt"


def _summe(vorher, werte):
    return hashlib.sha256(json.dumps([vorher, *werte], ensure_ascii=False).encode()).hexdigest()


def _letzte(db):
    r = db.execute("SELECT id, summe FROM protokoll ORDER BY id DESC LIMIT 1").fetchone()
    return r or (0, "")


def eintragen(db, aktion, art, objekt="", text=""):
    werte = [f"{datetime.now():%Y-%m-%d %H:%M:%S}", _benutzer(), aktion, art, str(objekt), text]
    summe = _summe(_letzte(db)[1], werte)
    nummer = db.execute(f"INSERT INTO protokoll({', '.join(SPALTEN)}, summe) VALUES(?,?,?,?,?,?,?)",
                        (*werte, summe)).lastrowid
    # Der Stand hält das Ende fest: fehlen die letzten Einträge, fällt auch das auf
    db.execute("INSERT OR REPLACE INTO einstellungen VALUES('protokollstand', ?)",
               (json.dumps([nummer, summe]),))


def eintraege(db, suche=""):
    """Neueste zuerst; suche: jedes Wort muss in einer Spalte vorkommen."""
    worte = suche.casefold().split()
    alle = db.execute(f"SELECT {', '.join(SPALTEN)} FROM protokoll ORDER BY id DESC").fetchall()
    return [z for z in alle if all(w in " ".join(z).casefold() for w in worte)]


def pruefen(db):
    """None, wenn die Kette stimmt, sonst eine verständliche Meldung."""
    vorher, erwartet = "", 1
    for nummer, *werte, summe in db.execute(
            f"SELECT id, {', '.join(SPALTEN)}, summe FROM protokoll ORDER BY id"):
        if nummer != erwartet:
            return f"Vor dem Eintrag {nummer} ({werte[0]}) fehlt mindestens ein Eintrag."
        if _summe(vorher, werte) != summe:
            return f"Der Eintrag {nummer} vom {werte[0]} wurde nachträglich verändert."
        vorher, erwartet = summe, nummer + 1
    stand = db.execute("SELECT j FROM einstellungen WHERE name='protokollstand'").fetchone()
    if stand and json.loads(stand[0]) != [erwartet - 1, vorher]:
        return "Am Ende des Protokolls fehlen Einträge."
    return None


def als_csv(db, ziel, suche=""):
    """Für Excel: Semikolon und BOM; Werte, die als Formel gälten, werden entschärft."""
    with open(ziel, "w", newline="", encoding="utf-8-sig") as datei:
        tabelle = csv.writer(datei, delimiter=";")
        tabelle.writerow(TITEL)
        for zeile in reversed(eintraege(db, suche)):
            tabelle.writerow(["'" + w if w[:1] in ("=", "+", "-", "@") else w for w in zeile])
