# E-Rechnung

Kostenloses Programm für Windows, mit dem du Rechnungen schreibst und als **ZUGFeRD** oder
**XRechnung** ausgibst. Alle Daten bleiben auf deinem Rechner: kein Konto, keine Cloud, keine
Werbung.

**[Neueste Version herunterladen](https://github.com/e45-cmd/E-Rechnung/releases/latest)**
(dort `E-Rechnung.zip`)

## Was das Programm kann

- **Rechnungen** mit Live-Vorschau der PDF, Ausgabe als ZUGFeRD-PDF und XRechnung, vor dem
  Festschreiben automatisch geprüft
- **Angebote**, die sich in eine Rechnung umwandeln lassen
- **Kunden- und Artikellisten** mit Suche
- **Eigene Vorlagen** mit Logo, Texten und Fußzeile; Bausteine per Maus anordnen, Schriftgröße
  8 bis 14 und je Baustein abweichend; eigene Vorlagen für Angebot und Storno
- **Testrechnungen** zum Ausprobieren: eigene `TEST-`Nummern, Wasserzeichen, wieder löschbar.
  Echte Rechnungen lassen sich nie löschen, nur stornieren
- **Anlagen je Kunde** (PDF), z. B. eine Freistellungsbescheinigung: in jede Rechnung eingebettet,
  mit Warnung, wenn sie abgelaufen ist oder fehlt
- **Speicherorte** für Datenbank, Rechnungen, Angebote und Stornos getrennt wählbar, Daten kopieren
  oder verschieben
- **Angebote** mit eigenem Nummernkreis, in eine Rechnung umwandelbar; die Rechnung nennt das Angebot
- **Stornorechnungen** mit eigenem Nummernkreis und Bezug auf die Originalrechnung
- **Zahlungsziel** 7, 14, 30 Tage, eigenes Datum oder ohne Zahlungsziel („Zahlbar ohne Abzug.“);
  der Platzhalter `{faellig}` zeigt dann „–“
- **Arbeitskosten (§ 35a EStG)**: Positionen oder Artikel als Lohn-, Fahrt- oder Maschinenkosten
  markieren; die Rechnung weist Netto, USt und Brutto davon aus
- **Zahlungen vermerken** und offene oder überfällige Beträge sehen
- **Fremde E-Rechnungen prüfen** (ZUGFeRD/Factur-X, CII- und UBL-XML)
- **Sicherung** als ZIP-Datei mit Wiederherstellung
- **Änderungsprotokoll** mit Suche und CSV-Export; Eingriffe in die Einträge fallen auf

## Installieren und starten

Du brauchst Windows 10 oder 11 (64 Bit) und Python.

1. **Python 3.14** von [python.org](https://www.python.org/downloads/windows/) installieren und dabei
   *Add python.exe to PATH* anhaken.
2. Die [neueste Version](https://github.com/e45-cmd/E-Rechnung/releases/latest) als
   `E-Rechnung.zip` laden.
3. **Vor dem Entpacken:** Rechtsklick auf die ZIP → *Eigenschaften* → unten **Zulassen** anhaken →
   *OK*. Ohne diesen Schritt blockiert Windows `start.bat`, weil die Datei aus dem Internet stammt.
   Schon entpackt? Ordner löschen, zulassen und neu entpacken.
4. Die ZIP in einen eigenen Ordner entpacken (nicht unter „Programme“, sonst sind keine Updates
   möglich).
5. Im entpackten Ordner `start.bat` doppelklicken. Beim ersten Mal werden die benötigten Pakete aus
   dem Internet geladen (nach `%LOCALAPPDATA%\er-venv`), das dauert etwas. Danach startet das
   Programm sofort.

Für ein Symbol auf dem Desktop: Rechtsklick auf `start.bat` → *Senden an* → *Desktop (Verknüpfung
erstellen)*.

**Smart App Control** (manche Windows-11-Rechner) blockiert Dateien, die Windows nicht kennt. Einige
der benötigten Pakete sind nicht signiert; meldet Windows beim Start eine Blockade, läuft das Programm
auf diesem Rechner unter Umständen nicht.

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

**Fenster.** Entwürfe, Vorlagen, Kunden und Artikel öffnen sich in eigenen Fenstern, die du
minimieren und maximieren kannst. Das Hauptfenster bleibt dabei benutzbar.

**Vorlagen.** Jede Vorlage besteht aus Bausteinen (Logo, Anschriften, Angaben, Überschrift, eigene
Textfelder), die du in der Vorschau ziehst oder über Zahlen und Pfeiltasten einstellst.
Hilfslinien zeigen, womit sie bündig sind. Positionen und Summen folgen ab der gestrichelten Linie.
Solange du nichts verschiebst, richtet sich die Anordnung nach dem Inhalt.

**Gestaltung.** Jeder Baustein und jeder Textbereich (Fließtext, Tabellenkopf, Positionen, Summen,
Gesamtbetrag, Fußzeile) hat eigene Schriftart, Größe, Farbe, Fett, Kursiv, Unterstrichen und
Großbuchstaben, die meisten auch eine eigene Ausrichtung. Zur Wahl stehen die Schriften, die Windows
auf deinem Rechner mitbringt. Die Spalten der Tabelle bleiben fest ausgerichtet.

**Nummernkreise.** Rechnungen, Stornos und Angebote zählen getrennt. Format und nächste laufende
Nummer stellst du je Kreis unter **Einstellungen** → *Nummern und Sicherung* ein.

**Prüfen.** Der Bericht listet auf, welche Regeln geprüft wurden, welche nicht angewendet wurden und
was du selbst ansehen musst. „Bestanden“ heißt: Aufbau und Rechenregeln stimmen, nicht: die Rechnung
ist inhaltlich richtig.

**Währung.** Jeder Artikel hat eine Standardwährung (Vorgabe Euro). Bei der Position lässt sie sich
ändern; sie gilt dann für den ganzen Beleg, denn eine E-Rechnung kennt nur eine Währung. Preise werden
nicht umgerechnet. Weist eine Rechnung in fremder Währung Umsatzsteuer aus, gibst du den Kurs an
(1 EUR = …), damit die Steuer auch in Euro darauf steht. Welcher Kurs gilt, klärst du mit der
Steuerberatung.

**Zahlungen** lassen sich nur vollständig vermerken, keine Teilzahlungen.

## Deine Daten

Datenbank und Rechnungen liegen unter `%APPDATA%\E-Rechnung`. Gibt es im Programmordner einen Ordner
`daten` (so bei früheren Versionen aus dem Quellcode), bleibt er in Gebrauch. Unter **Einstellungen**
→ *Speicherorte* kannst du beides an andere Orte legen. Liegt dort noch keine Datenbank, wählst du
zwischen *Kopieren* (der alte Stand bleibt liegen) und *Verschieben* (die Daten des Programms werden
am alten Ort entfernt, andere Dateien nie).

- **Sichere regelmäßig**: **Einstellungen** → *Nummern und Sicherung* → *Jetzt sichern*. *Wiederherstellen* entpackt
  in einen leeren Ordner und überschreibt nichts.
- Die Datenbank ist **nicht verschlüsselt**.
- Öffne dieselbe Datenbank nie auf zwei Rechnern gleichzeitig (Cloud-Ordner, Netzlaufwerk).
- Ausgestellte Rechnungen musst du 8 Jahre aufbewahren.

## Updates

**Einstellungen** → *Info und Updates* → *Nach Updates suchen*. Gibt es eine neue Version, lädt das Programm sie nach
deiner Zustimmung von GitHub, prüft Prüfsumme und Selbsttest, ersetzt die Programmdateien und
startet neu. Deine Daten und deine Verknüpfung bleiben. Von selbst sucht das Programm nicht nach
Updates. Ein Ordner, den du mit Git geklont hast, wird nicht überschrieben (`git pull`).

## Grenzen

- 19 %, 7 %, Kleinunternehmer oder Reverse Charge. Kunden im Ausland sind nur für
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

Start wie unter [Installieren und starten](#installieren-und-starten). Alles Weitere steht im
[Engineering Guide](docs/ENGINEERING.md).
