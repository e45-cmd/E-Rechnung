# Engineering Guide

Wie wir an E-Rechnung entwickeln. Hier stehen nur Regeln, die gelten sollen. Was noch fehlt,
steht unter [Offene Punkte](#offene-punkte). Passt eine Regel nicht mehr, ändern wir sie hier.

## 1. Grundsätze

Diese Regeln gehen jedem Wunsch nach Tempo oder Komfort vor.

1. **Festgeschriebene Rechnungen sind unveränderlich.** Korrekturen laufen über ein Storno.
   Archivdateien werden nie überschrieben, Rechnungsnummern nie doppelt vergeben.
   Einzige Ausnahme: ausdrücklich als Test festgeschriebene Rechnungen (eigene `TEST-`Nummern)
   lassen sich mit Begründung im Protokoll löschen; ihre Nummern bleiben verbraucht.
2. **Keine ungültige E-Rechnung.** Festschreiben gelingt nur, wenn XML-Schema und
   Geschäftsregeln bestehen. Sonst bleibt der Entwurf ohne Nummer.
3. **Vorhandene Daten bleiben lesbar.** Jede Änderung muss mit der bestehenden Datenbank
   funktionieren. Am alten Speicherort wird nichts gelöscht.
4. **Keine echten Daten im Repo.** Tests, Beispiele und Screenshots verwenden erfundene Daten
   (`.example`-Adressen). Vorlagen-PDFs dienen nur dem Layout.
5. **Nichts verlässt den Rechner**, außer der Update-Prüfung auf Knopfdruck. Heruntergeladen wird
   ein Update erst nach Zustimmung, nur aus den Releases dieses Repos; es ersetzt die Programmdateien
   nur, wenn Prüfsumme und Selbsttest stimmen, und fasst `daten/` nie an.
6. **Rechtliches wird benannt, nicht vermutet.** Bei steuerlichen Fragen halten wir fest, was
   das Programm abdeckt und was nicht, und verweisen auf die Steuerberatung.

## 2. Aufbau

| Schicht | Dateien | Darf |
|---|---|---|
| Fachlogik | `kern.py` (Daten, Prüfung, Rechnen), `erechnung.py` (XML, Festschreiben), `pdf.py`, `pruefung.py`, `regelwerk.py` (Prüfregeln auswerten), `protokoll.py`, `anlagen.py`, `angebot.py`, `sicherung.py`, `update.py` | **kein** tkinter importieren |
| Gemeinsame Bausteine der Oberfläche | `dialoge.py`, `auswahlfeld.py`, `datumsfeld.py`, `vorschau.py`, `fensterlage.py` | keine Fachregeln enthalten |
| Reiter und Dialoge | `app.py`, `artikel.py`, `vorlagen.py`, `pruefreiter.py`, `speicherort.py`, `baukasten.py`, `angebotsreiter.py`, `einstellungsreiter.py`, `protokollreiter.py`, `rechnungsdialog.py`, `testdialog.py`, `meldung.py`, `formatfelder.py`, `kundendialog.py`, `info.py` | Fachlogik aufrufen, nicht nachbauen |

* Eine Regel (z. B. „Kundennummer ist einmalig“) gehört in die Fachlogik, nicht in den Dialog.
* Jede Änderung an Daten schreibt in derselben Transaktion einen Eintrag ins Änderungsprotokoll
  (`Speicher.protokollieren`).
* Neue Reiter und größere Dialoge kommen in eine eigene Datei. `app.py` ist mit rund 600 Zeilen
  an der Grenze; beim nächsten größeren Umbau des Rechnungsdialogs zieht er aus.
* Jedes Modul beginnt mit einem Satz, wofür es da ist.

## 3. Code

* **Deutsch** in Oberfläche, Bezeichnern, Kommentaren und Commit-Nachrichten.
* So einfach wie möglich: erst vorhandene Bausteine und die Standardbibliothek nutzen.
  Keine Abstraktion für einen Fall, den es noch nicht gibt.
* Kommentare erklären das **Warum**, nicht das Was.
* Zeilen bis etwa 110 Zeichen.
* Geld und Mengen immer als `Decimal`, nie als `float`. Eingaben über `kern.zahl`, Daten über
  `kern.datum`.
* Fehler, die der Nutzer beheben kann, als `kern.Fehler` mit einem verständlichen Satz:
  was ist los und was ist zu tun.
* Fremde Dateien sind nicht vertrauenswürdig: XML ohne DTD einlesen, nichts daraus ausführen.
* SQL nur mit Platzhaltern (`?`).

## 4. Daten

* Datensätze liegen als JSON in SQLite. **Neue Felder sind optional**: beim Lesen immer mit
  Vorgabe (`.get`, bei Vorlagen über `VORLAGE_STANDARD`).
* Felder nicht umbenennen oder umdeuten. Geht es nicht anders, braucht es eine Umstellung
  mit Test auf Daten im alten Stand, und der alte Stand bleibt erhalten.
* Eine festgeschriebene Rechnung speichert Firma, Kunde und Vorlage mit. Spätere Änderungen
  an den Stammdaten wirken nicht zurück.
* Die Oberfläche merkt sich Komfortdaten (Fensterlage) getrennt von den Geschäftsdaten.
  Ein Fehler darin darf das Programm nie stören.

## 5. Bedienung

Gleiches verhält sich überall gleich.

* Listen: Doppelklick bearbeitet, Rechtsklick öffnet ein Menü.
* Auswahl aus Stammdaten: `Auswahlfeld` (aufklappen, scrollen, ab drei Zeichen suchen).
* Datumsfelder: `Datumsfeld` (tippen oder Kalender).
* Vor dem Löschen kommt eine Rückfrage, die den Namen nennt.
* Eingaben gehen nie stillschweigend verloren.
* Fenster merken sich Position und Größe.
* Alles muss auf **1366 × 768** bedienbar sein; Speichern-Knöpfe bleiben sichtbar.

## 6. Tests

| Ebene | Womit | Deckt ab |
|---|---|---|
| Unit-Tests | `test_rechnung.py` | Rechnen, Prüfen, Speichern, XML und PDF |
| Saxon-Vergleich | `test_regelwerk.py` | `regelwerk.py` meldet dasselbe wie Saxon (läuft im Build) |
| Oberflächentests | `test_oberflaeche.py` | Bedienung: Positionen, Auswahlfeld, Vorschau, Fensterlage, Menüs |
| Selbsttest | `app.py --selbsttest <Ordner>` | Pakete vorhanden, Festschreiben und Oberfläche laufen (auch im Build) |
| Sichtprüfung | Programm mit Testdaten ansehen | Layout, Bedienung, PDF-Bild |

* Jede neue Regel in der Fachlogik und jede neue Bedienfunktion bekommt einen Test, der ohne
  sie fehlschlägt. Im Zweifel einmal absichtlich kaputt machen und nachsehen.
* Jeder behobene Fehler bekommt, wo möglich, einen Test, der ihn wiederfinden würde.
* Tests arbeiten nur in temporären Ordnern und fassen `daten/` und `%APPDATA%` nicht an.
* Prüfungen der Oberfläche dürfen keine feste Bildschirmgröße voraussetzen (der Build-Rechner
  hat 1024 × 768).
* Änderungen am PDF werden angesehen, nicht nur über den Text geprüft.

```powershell
& "$env:LOCALAPPDATA\er-venv\Scripts\python.exe" -m unittest test_rechnung test_oberflaeche test_regelwerk
```

```powershell
& "$env:LOCALAPPDATA\er-venv\Scripts\python.exe" app.py --selbsttest "$env:TEMP\er-selbsttest"
```

Das Ergebnis des Selbsttests steht in `selbsttest.txt` im angegebenen Ordner und beginnt mit `OK`.

## 7. Arbeitsablauf

1. **Verstehen:** Was soll sich für den Nutzer ändern? Bei echter Mehrdeutigkeit fragen.
2. **Umsetzen:** eine Sache je Commit, ohne nebenbei Unverlangtes umzubauen.
3. **Prüfen:** siehe Tests.
4. **Berichten:** was geändert wurde, wie es geprüft wurde, was **nicht** geprüft wurde.
5. **Commit und Push** erst, wenn der Nutzer zustimmt.
6. **Build ansehen:** Nach jedem Push muss GitHub Actions grün sein. Ein roter Build wird
   sofort behoben, vor allem anderen.

### Fertig ist eine Änderung, wenn

- [ ] Unit-Tests, Oberflächentests und Selbsttest laufen
- [ ] die Oberfläche bzw. das PDF angesehen wurde
- [ ] vorhandene Daten weiter funktionieren
- [ ] die README den neuen Stand beschreibt, falls sich die Bedienung ändert
- [ ] der Build auf GitHub grün ist

### Git

* Wir arbeiten direkt auf `main`, solange nur eine Person mit Claude entwickelt. Kommt jemand
  dazu oder gibt es Releases mit Nutzern, wechseln wir auf Branches mit Pull Request.
* Commit-Nachricht: erste Zeile sagt, was sich ändert; bei Bedarf darunter, warum.
* Kein Force-Push, keine umgeschriebene Historie ohne ausdrückliche Entscheidung.
* Commits tragen die anonyme GitHub-Adresse (`…@users.noreply.github.com`), nie eine private.
* Zugangsdaten, Datenbanken und erzeugte Rechnungen werden nie eingecheckt.

## 8. Abhängigkeiten und Sicherheit

* Ein neues Paket nur, wenn es deutlich mehr spart als es kostet, und **nur nach Zustimmung**.
* Feste Versionen in `requirements.txt`; nur für Tests in `requirements-test.txt`.
* Keine Pakete mit wenig verbreiteten, unsignierten DLLs: Smart App Control blockiert sie (so
  geschehen mit `saxonche`, 29.12.2026). Die Prüfregeln wertet deshalb `regelwerk.py` mit
  `elementpath` aus.
* Mit jedem Paket kommen Lizenztext (`lizenzen/`), Eintrag in `lizenzen/DRITTANBIETER.md`
  und `lizenzen_sammeln.py`. Bei LGPL/MPL zusätzlich das Quellpaket in `quellen/`.
  Keine Lizenz, die sich nicht mit der Weitergabe unter Apache-2.0 verträgt.
* Neue Pakete muss der Selbsttest benutzen.
* Dependabot-Warnungen: innerhalb einer Woche ansehen. Festhalten, ob die betroffene Funktion
  benutzt wird. Gibt es eine Korrektur, Version anheben, testen, hochladen.
* Regelwerke (`regeln/`: XRechnung und Factur-X) werden mindestens halbjährlich auf neue Fassungen geprüft.

## 9. Versionen und Releases

* Versionsnummer in `version.py`, Schema `Haupt.Neben.Fehler`:
  Haupt bei unverträglichen Änderungen, Neben bei neuen Funktionen, Fehler bei Korrekturen.
* Jede Änderung, die Anwender bemerken, kommt in `CHANGELOG.md` unter die kommende Version.
  Veröffentlichte Versionen werden nicht ersetzt; eine Korrektur bekommt eine neue Nummer.
* Release: `version.py` anheben, im Änderungsprotokoll Datum eintragen, committen, Tag `vX.Y.Z` pushen (`git tag v1.0.0`,
  `git push origin v1.0.0`). GitHub Actions testet und legt einen **Entwurf** mit ZIP und Prüfsumme an;
  veröffentlicht wird von Hand.
* Ausgeliefert wird nur der Quellcode (ZIP des Releases, Start mit `start.bat`), keine `.exe`
  (Entscheidung vom 28.12.2026).
* Die Dateinamen im Release (`E-Rechnung.zip`, `E-Rechnung.zip.sha256`) nicht ändern: Verteilte
  Programme suchen genau diese. Dasselbe gilt für `--selbsttest`, das `OK` am Anfang von
  `selbsttest.txt` und `start.bat`.
* Die README richtet sich an Anwender; alles zur Entwicklung steht hier.
* Vor einem Release die Datenbank sichern und das Update mit einer Kopie echter Daten
  ausprobieren (lokal, nie im Repo).

## Offene Punkte

| Punkt | Warum wichtig |
|---|---|
| KoSIT-Validator und veraPDF nach Änderungen an XML, PDF oder Regeln wiederholen (zuletzt 28.12.2026, ohne Befund) | Läuft nicht im Build; braucht Java und beide Werkzeuge |
| Dependabot: Pillow ≤ 13.0.0, `ImageMath` (mittel), noch ohne Korrektur (27.12.2026) | `ImageMath` wird nicht benutzt; bei neuer Pillow-Version anheben |
| `regelwerk.py` ist nur für die Testdateien mit Saxon verglichen | Nach jedem Update der Regelwerke muss `test_regelwerk.py` im Build bestehen |
