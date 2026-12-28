"""Sucht auf Knopfdruck auf GitHub nach einer neueren Version und installiert sie auf Wunsch:
ZIP aus dem Release laden, Prüfsumme und Selbsttest prüfen, Programmdateien ersetzen."""
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import NamedTuple

from kern import Fehler
from version import REPO, VERSION

API = f"https://api.github.com/repos/{REPO}/releases/latest"
SEITE = f"https://github.com/{REPO}/releases/"
ZIP, SUMME = "E-Rechnung.zip", "E-Rechnung.zip.sha256"  # Dateinamen im Release, siehe build.yml
KOPF = {"User-Agent": "E-Rechnung-Updatepruefung"}
OHNE_FENSTER = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class Neu(NamedTuple):
    version: str
    seite: str
    zip: str = ""  # leer, wenn dem Release die Dateien fehlen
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
    paket, summe = (url if url.startswith(SEITE + "download/") else ""
                    for url in (dateien.get(ZIP, ""), dateien.get(SUMME, "")))
    return Neu(tag.lstrip("v"), seite, paket, summe)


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


def startet(neu, programm):
    """Die neue Version muss auf diesem Rechner ihren Selbsttest bestehen. Braucht sie andere
    Pakete, geschieht das in einer eigenen Wegwerf-Umgebung: die benutzte bleibt unberührt."""
    python = sys.executable
    umgebung = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}

    def aufruf(*befehl, frist=300):
        subprocess.run([str(t) for t in befehl], env=umgebung, timeout=frist, check=True,
                       creationflags=OHNE_FENSTER, capture_output=True)

    with tempfile.TemporaryDirectory(prefix="er", ignore_cleanup_errors=True) as ordner:
        try:
            pakete = "requirements.txt"
            if (neu / pakete).read_bytes().split() != (programm / pakete).read_bytes().split():
                venv = Path(ordner) / "v"
                aufruf(sys.executable, "-m", "venv", venv)
                python = venv / "Scripts" / "python.exe"
                aufruf(python, "-m", "pip", "install", "-q", "-r", neu / pakete, frist=900)
            aufruf(python, neu / "app.py", "--selbsttest", ordner)
            return (Path(ordner) / "selbsttest.txt").read_text("utf-8").startswith("OK ")
        except (OSError, subprocess.SubprocessError):
            return False


def _entpacke(inhalt, ziel, version):
    try:
        with zipfile.ZipFile(io.BytesIO(inhalt)) as paket:
            paket.extractall(ziel)  # zipfile verwirft Pfade, die aus dem Ziel hinausführen
        if f'VERSION = "{version}"' not in (ziel / "version.py").read_text("utf-8"):
            raise Fehler("Das Paket enthält eine andere Version als angekündigt.")
        if not all((ziel / n).is_file() for n in ("app.py", "start.bat", "requirements.txt")):
            raise Fehler("Das Paket ist unvollständig.")
    except (zipfile.BadZipFile, OSError) as e:
        raise Fehler(f"Das Paket ist nicht lesbar:\n{e}")


def _ersetze(neu, programm, sicherung):
    """Kopiert die neuen Dateien über die alten. Geht etwas schief, gilt wieder der alte Stand.
    Der Ordner „daten“ wird nie angefasst."""
    geaendert = []  # (Ziel, Sicherung oder None)
    try:
        for quelle in sorted(neu.rglob("*")):
            teile = quelle.relative_to(neu).parts
            if not quelle.is_file() or teile[0] == "daten" or "__pycache__" in teile:
                continue
            ziel, alt = programm.joinpath(*teile), None
            if ziel.exists():
                alt = sicherung.joinpath(*teile)
                alt.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(ziel, alt)
            ziel.parent.mkdir(parents=True, exist_ok=True)
            geaendert.append((ziel, alt))
            shutil.copyfile(quelle, ziel)
    except OSError:
        for ziel, alt in reversed(geaendert):
            if alt:
                shutil.copyfile(alt, ziel)
            else:
                ziel.unlink(missing_ok=True)
        raise


def installiere(neu, programm, holen=lade, pruefen=startet):
    """Bringt den Programmordner auf die neue Version. Bei jedem Fehler bleibt er, wie er ist."""
    programm = Path(programm)
    if (programm / ".git").exists():
        raise Fehler("Dieser Programmordner ist eine Git-Arbeitskopie und wird nicht überschrieben.\n"
                     "Aktualisiere ihn mit „git pull“.")
    if not (neu.zip and neu.summe):
        raise Fehler(f"Dem Release fehlen die Programmdateien. Bitte von Hand laden:\n{neu.seite}")
    inhalt = holen(neu.zip)
    soll = holen(neu.summe).decode("ascii", "replace").split()
    if not soll or hashlib.sha256(inhalt).hexdigest() != soll[0].lower():
        raise Fehler("Die Prüfsumme des Downloads stimmt nicht. Bitte erneut versuchen.")
    try:
        with tempfile.TemporaryDirectory(prefix="er", ignore_cleanup_errors=True) as ordner:
            entpackt = Path(ordner) / "neu"
            _entpacke(inhalt, entpackt, neu.version)
            if not pruefen(entpackt, programm):
                raise Fehler("Die neue Version läuft auf diesem Rechner nicht (z. B. von Smart App "
                             "Control blockiert). Die bisherige Version bleibt erhalten.")
            _ersetze(entpackt, programm, Path(ordner) / "alt")
    except OSError as e:
        raise Fehler(f"Das Programm konnte nicht aktualisiert werden. Liegt es in einem Ordner ohne "
                     f"Schreibrecht?\n{e}")


def neustart(programm):
    """start.bat richtet bei Bedarf neue Pakete ein und startet das Programm."""
    os.startfile(Path(programm) / "start.bat")
