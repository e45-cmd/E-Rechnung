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
    if ziel == archiv or archiv in ziel.parents:
        raise Fehler("Die Sicherung darf nicht im Rechnungsordner selbst liegen.")
    if not archiv.is_dir():
        raise Fehler(f"Der Rechnungsordner ist nicht erreichbar:\n{archiv}")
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
                for quelle in sorted(d for d in archiv.rglob("*") if d.is_file()):
                    z.write(quelle, "archiv/" + quelle.relative_to(archiv).as_posix())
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
                if name != "daten.db" and (teile[0] != "archiv" or ".." in teile or ":" in name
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
    if not any(r["nummer"] for r in speicher.rechnungen()):
        return ""  # noch nichts Aufbewahrungspflichtiges
    letzte = speicher.einstellung("sicherung", {}).get("datum")
    if not letzte:
        return "Es gibt noch keine Sicherung deiner Rechnungen."
    tage = ((heute or date.today()) - date.fromisoformat(letzte)).days
    return f"Die letzte Sicherung ist {tage} Tage alt." if tage > ERINNERN_NACH else ""
