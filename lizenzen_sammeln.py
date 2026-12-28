"""Sammelt Lizenztexte und LGPL/MPL-Quellpakete. Aufruf mit dem Python der Bau-Umgebung."""
import importlib.metadata as md
import json
import shutil
import sys
import urllib.request
from pathlib import Path

WURZEL = Path(__file__).resolve().parent
ZIEL, QUELLEN = WURZEL / "lizenzen", WURZEL / "quellen"
PAKETE = ["certifi", "charset-normalizer", "factur-x", "fonttools", "fpdf2", "idna", "iso4217",
          "lxml", "packaging", "pillow", "pypdf", "pypdfium2", "python-stdnum", "requests", "saxonche",
          "setuptools", "urllib3", "pyinstaller"]
MIT_QUELLE = ["fpdf2", "python-stdnum", "certifi"]  # LGPL bzw. MPL
TEXTE = {"Apache-2.0.txt": "https://www.apache.org/licenses/LICENSE-2.0.txt",
         "GPL-3.0.txt": "https://www.gnu.org/licenses/gpl-3.0.txt",
         "MPL-2.0.txt": "https://www.mozilla.org/media/MPL/2.0/index.txt",
         "EUPL-1.2.txt": "https://raw.githubusercontent.com/ConnectingEurope/eInvoicing-EN16931/master/LICENSE.txt"}


def lade(url):
    anfrage = urllib.request.Request(url, headers={"User-Agent": "lizenzen-sammeln"})
    with urllib.request.urlopen(anfrage, timeout=60) as a:
        return a.read()


ZIEL.mkdir(exist_ok=True)
QUELLEN.mkdir(exist_ok=True)
for name, url in TEXTE.items():
    (ZIEL / name).write_bytes(lade(url))

tabelle = []
for name in PAKETE:
    dist = md.distribution(name)
    meta = dist.metadata
    lizenz = meta.get("License-Expression") or (meta.get("License") or "").split("\n")[0]
    if name == "saxonche":
        lizenz = "MPL-2.0 (SaxonC-HE)"
    if name == "pypdfium2":
        lizenz = "BSD-3-Clause / Apache-2.0; Bestandteile siehe pypdfium2-*.txt"
        for datei in dist.files or []:
            if "licenses" in datei.parts and datei.parts[0].endswith(".dist-info"):
                teil = "-".join(datei.parts[datei.parts.index("licenses") + 1:])
                (ZIEL / f"pypdfium2-{teil.removesuffix('.txt')}.txt").write_bytes(
                    Path(dist.locate_file(datei)).read_bytes())
    if name == "factur-x":
        lizenz = lizenz or "BSD (siehe Lizenzdatei)"
    tabelle.append(f"| {name} | {dist.version} | {lizenz} |")
    for datei in dist.files or []:
        kurz = datei.name.upper()
        if ".dist-info" in str(datei) and kurz.startswith(("LICEN", "COPYING", "NOTICE")):
            (ZIEL / f"{name}-{datei.name.removesuffix('.txt')}.txt").write_bytes(Path(dist.locate_file(datei)).read_bytes())
    if name in MIT_QUELLE:
        info = json.loads(lade(f"https://pypi.org/pypi/{name}/{dist.version}/json"))
        sdist = next(u for u in info["urls"] if u["packagetype"] == "sdist")
        (QUELLEN / sdist["filename"]).write_bytes(lade(sdist["url"]))

basis = Path(sys.base_prefix)
shutil.copyfile(basis / "LICENSE.txt", ZIEL / "Python-LICENSE.txt")
tk = next(basis.glob("tcl/tk*/demos/license.terms"))
shutil.copyfile(tk, ZIEL / "TclTk-license.terms.txt")

(ZIEL / "DRITTANBIETER.md").write_text(f"""# Enthaltene Fremdsoftware

| Paket | Version | Lizenz |
|---|---|---|
{chr(10).join(tabelle)}
| XRechnung-Schematron (KoSIT) | 2.6.0 | Apache-2.0 |
| Factur-X-Schema und -Schematron (FeRD/FNFE-MPE, `regeln/factur-x-1.10/`), unverändert | 1.10.0 | Apache-2.0 |
| EN-16931-Regeln für UBL (CEN, `regeln/EN16931-UBL.xsl`), unverändert | 1.3.17 | EUPL-1.2 |
| Python | {sys.version.split()[0]} | PSF-2.0 (inkl. Hinweise zu OpenSSL u. a.) |
| Tcl/Tk | 9.0 | Tcl/Tk-Lizenz |

## Quellcode
* fpdf2 (LGPL-3.0), python-stdnum (LGPL) und certifi (MPL-2.0): unveränderte Quellpakete
  im Ordner `quellen/` des Repositorys.
* SaxonC-HE (MPL-2.0), unverändert: https://github.com/Saxonica/Saxon-HE
* Die LGPL-Bibliotheken lassen sich austauschen: Version in `requirements.txt` ändern
  bzw. eigene Fassung installieren und `bauen.bat` ausführen.
* PyInstaller (GPL mit Ausnahme) erlaubt die Weitergabe der erzeugten Programme.
* Die Laufzeitbibliothek msvcp140.dll stammt von Microsoft (Visual C++ Redistributable).
""", encoding="utf-8")
