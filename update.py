"""Sucht auf GitHub nach einer neueren Version und ersetzt auf Wunsch die eigene .exe."""
import contextlib
import hashlib
import json
import os
import re
import subprocess
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import NamedTuple

from kern import Fehler
from version import REPO, VERSION

API = f"https://api.github.com/repos/{REPO}/releases/latest"
SEITE = f"https://github.com/{REPO}/releases/"
EXE, SUMME = "E-Rechnung.exe", "E-Rechnung.exe.sha256"  # Dateinamen im Release, siehe build.yml
KOPF = {"User-Agent": "E-Rechnung-Updatepruefung"}


class Neu(NamedTuple):
    version: str
    seite: str
    exe: str = ""  # leer, wenn dem Release die Dateien fehlen
    summe: str = ""


def als_zahlen(version):
    treffer = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", version.strip())
    if not treffer:
        raise Fehler(f"Unerwartete Versionsangabe: {version!r}")
    return tuple(int(t) for t in treffer.groups())


def auswerten(antwort, installiert=VERSION):
    """Neu(...), falls die Antwort eine neuere Version nennt, sonst None."""
    tag, seite = antwort.get("tag_name", ""), antwort.get("html_url", "")
    if als_zahlen(tag) <= als_zahlen(installiert):
        return None
    if not seite.startswith(SEITE):  # nur Seiten des eigenen Repos öffnen
        raise Fehler("Die Antwort verweist auf eine unerwartete Adresse.")
    # nur Dateien aus den Releases des eigenen Repos laden
    dateien = {a.get("name"): a.get("browser_download_url", "") for a in antwort.get("assets", [])}
    exe, summe = (url if url.startswith(SEITE + "download/") else ""
                  for url in (dateien.get(EXE, ""), dateien.get(SUMME, "")))
    return Neu(tag.lstrip("v"), seite, exe, summe)


def suche():
    anfrage = urllib.request.Request(API, headers={**KOPF, "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(anfrage, timeout=8) as antwort:
            daten = json.load(antwort)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise Fehler("Es wurde noch keine Version veröffentlicht.")
        raise Fehler(f"GitHub antwortet mit Fehler {e.code}. Bitte später erneut versuchen.")
    except (OSError, ValueError) as e:
        raise Fehler(f"Update-Prüfung nicht möglich:\n{e}")
    return auswerten(daten)


def lade(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=KOPF), timeout=60) as antwort:
            return antwort.read()
    except OSError as e:
        raise Fehler(f"Herunterladen nicht möglich:\n{e}")


def _umgebung():
    # Sonst hält sich die neu gestartete .exe für einen Teilprozess der alten (PyInstaller)
    return {**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}


def startet(datei):
    """Die neue .exe muss auf diesem Rechner ihren Selbsttest bestehen, bevor sie die alte ersetzt."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as ordner:
        try:
            subprocess.run([str(datei), "--selbsttest", ordner], env=_umgebung(), timeout=300)
            return (Path(ordner) / "selbsttest.txt").read_text("utf-8").startswith("OK ")
        except (OSError, subprocess.SubprocessError):
            return False


def _alt(programm):
    return programm.with_name(programm.stem + "-alt.exe")


def installiere(neu, programm, holen=lade, pruefen=startet):
    """Ersetzt `programm` durch die neue Version. Bei jedem Fehler bleibt die alte, wie sie ist."""
    if not (neu.exe and neu.summe):
        raise Fehler(f"Dem Release fehlen die Programmdateien. Bitte von Hand laden:\n{neu.seite}")
    programm = Path(programm)
    datei = programm.with_name(programm.stem + "-neu.exe")
    try:
        inhalt = holen(neu.exe)
        soll = holen(neu.summe).decode("ascii", "replace").split()
        if not soll or hashlib.sha256(inhalt).hexdigest() != soll[0].lower():
            raise Fehler("Die Prüfsumme des Downloads stimmt nicht. Bitte erneut versuchen.")
        datei.write_bytes(inhalt)
        if not pruefen(datei):
            raise Fehler("Die neue Version startet auf diesem Rechner nicht (z. B. von Smart App Control "
                         "blockiert). Die bisherige Version bleibt erhalten.")
        # Die laufende .exe lässt sich unter Windows umbenennen, aber nicht überschreiben
        programm.replace(_alt(programm))
        try:
            datei.replace(programm)
        except OSError:
            _alt(programm).replace(programm)
            raise
    except OSError as e:
        raise Fehler(f"Das Programm konnte nicht ersetzt werden. Liegt es in einem Ordner ohne "
                     f"Schreibrecht?\n{e}")
    finally:
        with contextlib.suppress(OSError):
            datei.unlink()


def neustart(programm):
    subprocess.Popen([str(programm)], env=_umgebung())


def aufraeumen(programm):
    """Die beim letzten Update beiseitegelegte Version löschen."""
    with contextlib.suppress(OSError):
        _alt(Path(programm)).unlink()
