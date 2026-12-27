"""Jedes Fenster öffnet sich so, wie es zuletzt stand."""
import ctypes
import json
import re
from ctypes import wintypes

import kern

DATEI = kern.DATEN / "fenster.json"


def _lesen():
    try:
        lagen = json.loads(DATEI.read_text("utf-8"))
        return lagen if isinstance(lagen, dict) else {}
    except (OSError, ValueError):
        return {}


def sichtbar(x, y):
    """Liegt die Titelleiste noch auf einem Bildschirm? (Monitor abgesteckt o. Ä.)"""
    return bool(ctypes.windll.user32.MonitorFromPoint(wintypes.POINT(x + 60, y + 15), 0))


def merken(fenster, name, erstmals):
    """Stellt Position, Größe und „maximiert“ wieder her und speichert beim Schließen den
    zuletzt gesehenen Stand. Ohne gespeicherte Position gilt erstmals (x, y).
    Liefert True, wenn eine gespeicherte Position gilt."""
    gemerkt = True
    try:
        werte = [int(w) for w in _lesen()[name]]
        x, y = werte[:2]
        breite, hoehe, maximiert = (werte[2:] + [0, 0, 0])[:3]  # 0 0: Größe nach Inhalt
        if not sichtbar(x, y):
            raise ValueError
    except (KeyError, TypeError, ValueError):
        (x, y), gemerkt = erstmals, False
        breite, hoehe, maximiert = 0, 0, 0
    groesse = f"{breite}x{hoehe}" if breite > 0 and hoehe > 0 else ""
    fenster.geometry(f"{groesse}+{x}+{y}")
    if maximiert:
        fenster.state("zoomed")
    lage = [x, y, breite, hoehe, maximiert]
    gesehen = []

    def veraendert(ereignis):
        if ereignis.widget is not fenster:
            return
        if fenster.state() == "zoomed":  # die normale Lage bleibt für „Verkleinern“ erhalten
            lage[4] = 1
        elif fenster.state() == "normal":  # minimiert zählt nicht
            b, h, x, y = map(int, re.match(r"(\d+)x(\d+)\+(-?\d+)\+(-?\d+)", fenster.geometry()).groups())
            # Eine Größe nur merken, wenn sie vom Inhalt abweicht, also selbst eingestellt ist.
            # Sonst wüchse das Fenster nach einem Update mit neuen Feldern nicht mit.
            eigene = (b, h) != (fenster.winfo_reqwidth(), fenster.winfo_reqheight())
            lage[:] = [x, y, b if eigene else 0, h if eigene else 0, 0]
        gesehen[:] = [True]

    def geschlossen(ereignis):
        if ereignis.widget is fenster and gesehen:
            try:
                DATEI.parent.mkdir(parents=True, exist_ok=True)
                DATEI.write_text(json.dumps({**_lesen(), name: lage}), encoding="utf-8")
            except OSError:
                pass  # nur Komfort, darf das Schließen nicht stören

    fenster.bind("<Configure>", veraendert, add="+")
    fenster.bind("<Destroy>", geschlossen, add="+")
    return gemerkt
