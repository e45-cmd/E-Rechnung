# Enthaltene Fremdsoftware

| Paket | Version | Lizenz |
|---|---|---|
| certifi | 2026.11.20 | MPL-2.0 |
| charset-normalizer | 3.5.3 | MIT |
| factur-x | 7.10 | Copyright (c) 2016-2023, Alexis de Lattre <alexis.delattre@akretion.com> |
| fonttools | 4.69.1 | MIT |
| fpdf2 | 2.9.0 | LGPL-3.0-only |
| idna | 3.22 | BSD-3-Clause |
| iso4217 | 1.16.20260101 | Public Domain |
| lxml | 6.2.1 | BSD-3-Clause |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause |
| pillow | 13.0.0 | MIT-CMU |
| pypdf | 7.4.2 | BSD-3-Clause |
| pypdfium2 (mit PDFium) | 5.16.0 | BSD-3-Clause / Apache-2.0; Bestandteile siehe pypdfium2-*.txt |
| python-stdnum | 2.2 | LGPL |
| requests | 2.34.2 | Apache-2.0 |
| saxonche | 13.1.1 | MPL-2.0 (SaxonC-HE) |
| setuptools | 84.2.1 | MIT |
| urllib3 | 2.8.1 | MIT |
| pyinstaller | 6.22.3 | GPLv2-or-later with a special exception which allows to use PyInstaller to build and distribute non-free programs (including commercial ones) |
| XRechnung-Schematron (KoSIT) | 2.6.0 | Apache-2.0 |
| Factur-X-Schema und -Schematron (FeRD/FNFE-MPE, `regeln/factur-x-1.10/`), unverändert | 1.10.0 | Apache-2.0 |
| EN-16931-Regeln für UBL (CEN, `regeln/EN16931-UBL.xsl`), unverändert | 1.3.17 | EUPL-1.2 |
| Python | 3.14.11 | PSF-2.0 (inkl. Hinweise zu OpenSSL u. a.) |
| Tcl/Tk | 9.0 | Tcl/Tk-Lizenz |

## Quellcode
* fpdf2 (LGPL-3.0), python-stdnum (LGPL) und certifi (MPL-2.0): unveränderte Quellpakete
  im Ordner `quellen/` des Repositorys.
* SaxonC-HE (MPL-2.0), unverändert: https://github.com/Saxonica/Saxon-HE
* Die LGPL-Bibliotheken lassen sich austauschen: Version in `requirements.txt` ändern
  bzw. eigene Fassung installieren und `bauen.bat` ausführen.
* PyInstaller (GPL mit Ausnahme) erlaubt die Weitergabe der erzeugten Programme.
* Die Laufzeitbibliothek msvcp140.dll stammt von Microsoft (Visual C++ Redistributable).
