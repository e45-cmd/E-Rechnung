"""Datenbank und Rechnungsarchiv als ZIP sichern und wiederherstellen."""
import hashlib
import os
import sqlite3
import tempfile
import zipfile
from datetime import date, datetime
from pathlib import Path, PurePosixPath

from kern import Fehler

ERINNERN_NACH = 14  # Tage


def sichern(speicher, ziel, zeitpunkt=None):
    """Legt im Ordner ziel eine neue ZIP-Datei an und liefert ihren Pfad. Nichts wird überschrieben."""
    ziel, zeitpunkt = Path(ziel).resolve(), zeitpunkt or datetime.now()
    archiv = speicher.archiv.resolve()
    if not ziel.is_dir():
        raise Fehler(f"Der Zielordner ist nicht erreichbar:\n{ziel}")
    for ordner in (archiv, speicher.angebote_ordner.resolve(), speicher.storno_ordner.resolve()):
        if ziel == ordner or ordner in ziel.parents:
            raise Fehler("Die Sicherung darf nicht in einem der Rechnungsordner selbst liegen.")
    speicher.pruefe_ordner()
    datei = ziel / f"E-Rechnung-Sicherung_{zeitpunkt:%Y-%m-%d_%H%M%S}.zip"
    if datei.exists():
        raise Fehler(f"Diese Sicherung gibt es schon:\n{datei}")
    halb = datei.with_name(datei.name + ".tmp")
    try:
        with tempfile.TemporaryDirectory() as t:
            # Sicherungsfunktion von SQLite: liefert auch bei offener Datenbank einen stimmigen Stand
            kopie = sqlite3.connect(Path(t) / "daten.db")
            try:
                speicher.db.backup(kopie)
            finally:
                kopie.close()
            with zipfile.ZipFile(halb, "w", zipfile.ZIP_DEFLATED) as z:
                z.write(Path(t) / "daten.db", "daten.db")
                for name, quelle in sorted(_dateien(speicher).items()):
                    z.write(quelle, name)
        with zipfile.ZipFile(halb) as z:
            if z.testzip() is not None:
                raise Fehler("Die Sicherung ist beschädigt. Bitte erneut versuchen.")
        os.replace(halb, datei)
    except OSError as e:
        raise Fehler(f"Die Sicherung konnte nicht geschrieben werden:\n{e}")
    finally:
        halb.unlink(missing_ok=True)
    with speicher.db:
        speicher.protokollieren("Sicherung erstellt", "Sicherung", datei.name, f"nach {ziel}")
    speicher.einstellung_speichern("sicherung", {"datum": zeitpunkt.date().isoformat(),
                                                 "ordner": str(ziel)})
    return datei


def _dateien(speicher):
    """{Name in der Sicherung: Datei}. Angebote und Stornos aus eigenen Ordnern stehen dort, wo sie
    ohne eigene Ordner lägen, damit die Wiederherstellung sie wiederfindet."""
    paare = [("anlagen", speicher.ordner / "anlagen"), ("archiv", speicher.archiv)]
    paare += [(f"archiv/Angebote/{a['nummer']}", speicher.ordner_von(a))
              for a in speicher.angebote() if a["nummer"]]
    paare += [(f"archiv/{r['nummer']}", speicher.ordner_von(r))
              for r in speicher.rechnungen() if r["nummer"] and r.get("storno_zu")]
    return {f"{praefix}/{d.relative_to(ordner).as_posix()}": d
            for praefix, ordner in paare for d in ordner.rglob("*") if d.is_file()}


def wiederherstellen(datei, ziel):
    """Entpackt eine Sicherung in einen leeren Ordner. Bestehende Daten bleiben unberührt."""
    ziel = Path(ziel)
    if ziel.exists() and any(ziel.iterdir()):
        raise Fehler("Bitte einen leeren Ordner wählen. Vorhandene Daten werden nie überschrieben.")
    try:
        with zipfile.ZipFile(datei) as z:
            namen = [n for n in z.namelist() if not n.endswith("/")]
            if "daten.db" not in namen:
                raise Fehler("Das ist keine Sicherung von E-Rechnung (daten.db fehlt).")
            for name in namen:  # keine Pfade, die aus dem Zielordner hinausführen
                teile = PurePosixPath(name).parts
                if name != "daten.db" and (teile[0] not in ("archiv",
                                                            "anlagen") or ".." in teile or ":" in name
                                           or "\\" in name):
                    raise Fehler(f"Unerwarteter Eintrag in der Sicherung: {name}")
            if z.testzip() is not None:
                raise Fehler("Die Sicherung ist beschädigt.")
            _pruefsummen(z, namen)
            (ziel / "archiv").mkdir(parents=True, exist_ok=True)
            for name in namen:
                neu = ziel / name
                neu.parent.mkdir(parents=True, exist_ok=True)
                neu.write_bytes(z.read(name))
                if name.startswith("archiv/") and neu.name != "sha256.txt":
                    neu.chmod(0o444)
    except (OSError, zipfile.BadZipFile) as e:
        raise Fehler(f"Die Sicherung konnte nicht gelesen werden:\n{e}")


def _pruefsummen(z, namen):
    """Jede archivierte Rechnung muss zu der Prüfsumme passen, die beim Festschreiben entstand."""
    for liste in (n for n in namen if n.endswith("/sha256.txt")):
        for zeile in z.read(liste).decode("utf-8").splitlines():
            summe, _, name = zeile.partition("  ")
            eintrag = liste.removesuffix("sha256.txt") + name
            if eintrag not in namen or hashlib.sha256(z.read(eintrag)).hexdigest() != summe:
                raise Fehler(f"Eine Rechnung in der Sicherung fehlt oder wurde verändert:\n{eintrag}")


def hinweis(speicher, heute=None):
    """Text, wenn eine Sicherung fällig ist, sonst leer."""
    if not any(r["nummer"] and not r.get("test") for r in speicher.rechnungen()):
        return ""  # noch nichts Aufbewahrungspflichtiges
    letzte = speicher.einstellung("sicherung", {}).get("datum")
    if not letzte:
        return "Es gibt noch keine Sicherung deiner Rechnungen."
    tage = ((heute or date.today()) - date.fromisoformat(letzte)).days
    return f"Die letzte Sicherung ist {tage} Tage alt." if tage > ERINNERN_NACH else ""
