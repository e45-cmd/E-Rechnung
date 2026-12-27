# PyInstaller-Bauplan für eine einzelne E-Rechnung.exe
import re
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, copy_metadata
from PyInstaller.utils.win32 import versioninfo as vi

datas, binaries, hidden = [("regeln", "regeln"), ("lizenzen", "lizenzen"), ("LICENSE", ".")], [], []
# Alle Pakete mit eigenen Datendateien vollständig mitnehmen
for paket in ("facturx", "fpdf", "saxonche", "iso4217", "stdnum", "pypdfium2", "pypdfium2_raw"):
    d, b, h = collect_all(paket)
    datas, binaries, hidden = datas + d, binaries + b, hidden + h
datas += copy_metadata("factur-x")

# Nicht benötigte Regelwerke weglassen (kleiner, keine überlangen Windows-Pfade)
UNNOETIG = ("cii-extended-ctc-fr", "cii-schematron-fr-ctc", "orderx",
            "BR-FR-Flux2", "EXTENDED-CTC-FR", "ubl-2.1/EN16931-UBL")  # UBL-Schemas bleiben
datas = [(q, z) for q, z in datas if not any(u in q.replace("\\", "/") for u in UNNOETIG)]

a = Analysis(["app.py"], datas=datas, binaries=binaries,
             hiddenimports=hidden + ["saxonche", "selbsttest"])
a.datas = [e for e in a.datas if not any(u in e[0].replace("\\", "/") for u in UNNOETIG)]
pyz = PYZ(a.pure)

# Versionsangabe in den Dateieigenschaften, aus version.py
VERSION = re.search(r'VERSION = "([\d.]+)"', Path(SPECPATH, "version.py").read_text("utf-8")).group(1)
zahlen = (*map(int, VERSION.split(".")), 0)
angaben = {"ProductName": "E-Rechnung", "FileDescription": "E-Rechnung", "ProductVersion": VERSION,
           "FileVersion": VERSION, "OriginalFilename": "E-Rechnung.exe"}
version_info = vi.VSVersionInfo(
    ffi=vi.FixedFileInfo(filevers=zahlen, prodvers=zahlen),
    kids=[vi.StringFileInfo([vi.StringTable("040704B0", [vi.StringStruct(k, w) for k, w in angaben.items()])]),
          vi.VarFileInfo([vi.VarStruct("Translation", [1031, 1200])])])
exe = EXE(pyz, a.scripts, a.binaries, a.datas, name="E-Rechnung", console=False, upx=False,
          version=version_info)
