# E-Rechnung

Kostenloses Programm für Windows, mit dem du Rechnungen schreibst und als **ZUGFeRD** oder
**XRechnung** ausgibst. Alle Daten bleiben auf deinem Rechner: kein Konto, keine Cloud, keine
Werbung.

**[E-Rechnung.exe herunterladen](https://github.com/e45-cmd/E-Rechnung/releases/latest/download/E-Rechnung.exe)**
· [alle Versionen](https://github.com/e45-cmd/E-Rechnung/releases)

## Was das Programm kann

- **Rechnungen** mit Live-Vorschau der PDF, Ausgabe als ZUGFeRD-PDF und XRechnung, vor dem
  Festschreiben automatisch geprüft
- **Angebote**, die sich in eine Rechnung umwandeln lassen
- **Kunden- und Artikellisten** mit Suche
- **Eigene Vorlagen** mit Logo, Texten und Fußzeile; Bausteine per Maus anordnen
- **Zahlungen vermerken** und offene oder überfällige Beträge sehen
- **Fremde E-Rechnungen prüfen** (ZUGFeRD/Factur-X, CII- und UBL-XML)
- **Sicherung** als ZIP-Datei mit Wiederherstellung

## Installieren

Eine Installation gibt es nicht: Lade `E-Rechnung.exe` herunter, lege sie in einen eigenen Ordner
(z. B. unter „Dokumente“, nicht unter „Programme“, sonst sind keine Updates möglich) und starte sie
mit einem Doppelklick. Du brauchst Windows 10 oder 11 (64 Bit), sonst nichts.

### Windows-Warnung

Die Datei ist **nicht digital signiert**. Deshalb kann Folgendes passieren:

- **SmartScreen** meldet „Der Computer wurde durch Windows geschützt“. Über *Weitere
  Informationen* → *Trotzdem ausführen* startet das Programm.
- **Smart App Control** (manche Windows-11-Rechner) blockiert unsignierte Programme ganz. Eine
  Ausnahme für einzelne Programme gibt es dort nicht.

Ob der Download vollständig und unverändert ist, kannst du mit der Datei `E-Rechnung.exe.sha256`
aus demselben Release vergleichen. In PowerShell, im Ordner mit der Datei:

```powershell
(Get-FileHash E-Rechnung.exe).Hash
```

## Ohne .exe starten

Du kannst das Programm auch direkt aus dem Quellcode ausführen. Gegen **Smart App Control** hilft
das nicht zuverlässig: Auch eine der benötigten Bibliotheken ist unsigniert und kann blockiert
werden.

1. **Python 3.14** von [python.org](https://www.python.org/downloads/windows/) installieren und dabei
   *Add python.exe to PATH* anhaken.
2. Den [Quellcode als ZIP](https://github.com/e45-cmd/E-Rechnung/archive/refs/heads/main.zip)
   herunterladen und in einen eigenen Ordner entpacken.
3. Im entpackten Ordner `start.bat` doppelklicken. Beim ersten Mal werden die benötigten Pakete aus
   dem Internet geladen (nach `%LOCALAPPDATA%\er-venv`), das dauert etwas. Danach startet das
   Programm sofort.

Zwei Unterschiede zur `.exe`:

- **Deine Daten** liegen im Unterordner `daten` des Programmordners, nicht unter `%APPDATA%`.
- **Updates** installierst du selbst: neue ZIP herunterladen, entpacken und den Ordner `daten` aus
  dem alten in den neuen Ordner kopieren. Vorher sichern.

## Erste Schritte

1. Reiter **Meine Firma** ausfüllen (auch Logo und Kleinunternehmer-Schalter). Zum Speichern reicht
   der Firmenname; die übrigen Pflichtangaben werden erst beim Festschreiben verlangt.
2. Reiter **Kunden**: Kunden anlegen. Beim ersten Start sind drei erfundene Beispielkunden, drei
   Beispielartikel und eine Testvorlage neben den Standardvorlagen vorhanden; alles kannst du löschen.
3. **Neue Rechnung**: Kunde wählen, Positionen erfassen, als Entwurf speichern. Rechts siehst du
   die PDF schon beim Bearbeiten.
4. **Festschreiben**: Das Programm vergibt die Nummer, prüft die Rechnung und erzeugt beide Formate.
5. **ZUGFeRD-PDF** oder **XRechnung** speichern und an den Kunden schicken. Den Versand übernimmt
   das Programm nicht.

Festgeschriebene Rechnungen lassen sich nicht mehr ändern. Korrigiert wird über **Stornieren**.

## Gut zu wissen

**Positionen.** Eine Position anklicken, um sie zu ändern; die Reihenfolge änderst du durch Ziehen
oder mit den Pfeilknöpfen. Wiederkehrende Leistungen legst du im Reiter **Artikel** an. In den
Auswahllisten wird ab drei getippten Zeichen gesucht. **Betreff** und **Freitext** (ersetzt die
Einleitung der Vorlage) stehen auch in der E-Rechnung. Bei mehrzeiligen Beschreibungen ist die
erste Zeile in der E-Rechnung die Bezeichnung.

**0 % Umsatzsteuer** bedeutet Reverse Charge (Leistungen an Unternehmen im EU-Ausland): Trage beim
Kunden Land und USt-IdNr. ein. Warenlieferungen sind damit nicht abgedeckt.

**Vorlagen.** Jede Vorlage besteht aus Bausteinen (Logo, Anschriften, Angaben, Überschrift, eigene
Textfelder), die du in der Vorschau ziehst oder über Zahlen und Pfeiltasten einstellst.
Hilfslinien zeigen, womit sie bündig sind. Positionen und Summen folgen ab der gestrichelten Linie.
Solange du nichts verschiebst, richtet sich die Anordnung nach Stil und Inhalt.

**Angebote** erhalten eigene Nummern (AN-JJJJ-NNNN). Das Format der Rechnungsnummern und die nächste
laufende Nummer stellst du im Reiter **Einstellungen** ein.

**Zahlungen** lassen sich nur vollständig vermerken, keine Teilzahlungen.

## Deine Daten

Datenbank und Rechnungen liegen unter `%APPDATA%\E-Rechnung`, oder in einem Ordner `daten` neben
der `.exe`, falls du einen anlegst (beim Start aus dem Quellcode: immer im Ordner `daten`). Im Reiter **Speicherorte** kannst du beides an andere Orte
legen; liegt dort noch keine Datenbank, werden die Daten kopiert und der alte Stand bleibt liegen.

- **Sichere regelmäßig**: Reiter **Einstellungen** → *Jetzt sichern*. *Wiederherstellen* entpackt
  in einen leeren Ordner und überschreibt nichts.
- Die Datenbank ist **nicht verschlüsselt**.
- Öffne dieselbe Datenbank nie auf zwei Rechnern gleichzeitig (Cloud-Ordner, Netzlaufwerk).
- Ausgestellte Rechnungen musst du 8 Jahre aufbewahren.

## Updates

Reiter **Info** → *Nach Updates suchen*. Gibt es eine neue Version, lädt das Programm sie nach
deiner Zustimmung von GitHub, prüft Prüfsumme und Start und ersetzt sich selbst. Deine Daten bleiben
unverändert. Von selbst sucht das Programm nicht nach Updates.

## Grenzen

- Nur Euro; 19 %, 7 %, Kleinunternehmer oder Reverse Charge. Kunden im Ausland sind nur für
  Leistungen mit Reverse Charge in der EU gedacht, nicht für Warenlieferungen oder Drittländer.
- Keine Rabatte, Skonto, Abschlagsrechnungen oder Leistungszeiträume.
- **Nicht GoBD-zertifiziert.** Schreibschutz und Prüfsummen ersetzen kein revisionssicheres Archiv.
- Das ZUGFeRD-PDF nutzt das Profil EN 16931 (den vollen Umfang der EU-Norm). Andere Profile werden
  nicht erzeugt, aber von „Prüfen“ gelesen.
- Geprüft wird gegen XML-Schema und Regeln aus Factur-X 1.10 (ZUGFeRD 2.6.0) sowie die KoSIT-Regeln
  2.6.0 (XRechnung). Die inhaltliche
  Richtigkeit und bei fremden Dateien das PDF/A-Format werden nicht geprüft.
- Am 28.12.2026 wurden Testrechnungen mit dem offiziellen KoSIT-Validator und die PDF-Dateien mit
  veraPDF (PDF/A-3B) ohne Beanstandung geprüft.

Das Programm ist **keine Steuer- oder Rechtsberatung** und kommt ohne Gewährleistung. Ob deine
Rechnungen und dein Ablauf die Anforderungen erfüllen, klärst du mit deiner Steuerberatung.

## Probleme und Wünsche

Melde sie unter [Issues](https://github.com/e45-cmd/E-Rechnung/issues). Schicke dabei keine echten
Kunden- oder Rechnungsdaten mit.

## Lizenz

Freie Software unter der [Apache-Lizenz 2.0](LICENSE). Verwendete Fremdsoftware:
[lizenzen/DRITTANBIETER.md](lizenzen/DRITTANBIETER.md), Quellpakete in `quellen/`.

## Für Entwickler

Zum Start aus dem Quellcode siehe [Ohne .exe starten](#ohne-exe-starten). Alles Weitere steht im
[Engineering Guide](docs/ENGINEERING.md).
