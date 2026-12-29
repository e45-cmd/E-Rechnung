# Änderungen

Versionsnummern folgen dem Schema `Haupt.Neben.Fehler`.

## 1.4.1 – 29.12.2026

- Alle **Einstellungen stehen untereinander** auf einer Seite, die bei Bedarf rollt, statt in
  Unter-Reitern
- Der Reiter „Einstellungen“ steht **ganz rechts**, hinter „Protokoll“

## 1.4.0 – 29.12.2026

- Die Fenster für Rechnung, Angebot, Storno, Vorlage, Kunde und Artikel lassen sich **minimieren und
  maximieren**
- Das **Hauptfenster bleibt benutzbar**, während sie offen sind; dort Angelegtes steht im offenen
  Entwurf sofort zur Wahl. Ein geöffneter Datensatz lässt sich nicht löschen oder von außen
  festschreiben, und vor dem Beenden fragt jedes Fenster mit ungespeicherten Änderungen nach

## 1.3.0 – 29.12.2026

- **Währungen:** Artikel haben eine Standardwährung; bei der Position lässt sie sich für den ganzen
  Beleg ändern. Rechnungen in fremder Währung mit Umsatzsteuer nennen die Steuer zum angegebenen
  Kurs auch in Euro
- Im Reiter „Prüfen“ heißt der Hinweis jetzt „Wird nicht geprüft:“

## 1.2.0 – 29.12.2026

- **Vorlagen frei gestalten:** je Baustein und Textbereich Schriftart, Größe, Farbe, Fett, Kursiv,
  Unterstrichen, Großbuchstaben und Ausrichtung; dazu eine allgemeine Textfarbe und der Tabellenstil
  „ohne Linien“
- **14 Schriftarten** (die von Windows mitgebrachten) statt 6
- Die Stile „modern“ und „klassisch“ **entfallen**: Alle Vorlagen haben dieselben Möglichkeiten.
  Bisher klassische Vorlagen behalten Schrift, Farben, Texte und selbst angeordnete Bausteine,
  zeigen die Positionen aber als Tabelle; bitte einmal in der Vorschau ansehen
- Ohne Haken „eigene Firmendaten“ sind die Felder einer Vorlage grau und zeigen „Meine Firma“
- Auch für **Storno- und Angebotsnummern** lässt sich die nächste laufende Nummer angeben
- „Speicherorte“ und „Info“ liegen jetzt unter **Einstellungen**
- Beim Ändern der Speicherorte wahlweise **Kopieren oder Verschieben**
- Der **Prüfbericht** nennt, was geprüft wurde, mit welchem Regelstand, und was nicht
- Rückfragen haben **deutsche Knöpfe** (Ja/Nein statt Yes/No)

## 1.1.0 – 29.12.2026

- **Angebote** haben einen einstellbaren Nummernkreis (Vorgabe `AN-{JJJJ}-{NNNN}`); eine Rechnung kann
  sich auf ein Angebot beziehen (oben bei den Angaben, in der E-Rechnung und in der Liste)
- **Testrechnungen**: mit Haken im Entwurf festschreiben; eigene Nummern (`TEST-…`), deutlich
  gekennzeichnet, nicht in den offenen Beträgen und als einzige Rechnungen endgültig löschbar
- Beim Kunden lassen sich **PDF-Anlagen** hinterlegen (z. B. Freistellungsbescheinigung nach § 48b),
  die in ZUGFeRD und XRechnung eingebettet und neben die Rechnung gelegt werden
- Unter „Speicherorte“ eigene Ordner für **Angebote** und **Stornorechnungen** wählbar; Sicherung,
  Wiederherstellung und Umzug nehmen alle mit
- Stornorechnungen haben einen **eigenen Nummernkreis** (Vorgabe `ST-{JJJJ}-{NNNN}`), nennen die
  Originalrechnung oben bei den Angaben und sind in der Liste verknüpft („zu …“, „storniert durch …“)
- **Eigene Vorlagen für Angebot und Storno**, je mit eigener Standardvorlage; neue Vorlagen
  dieser Art kommen fertig gestaltet
- **Textgröße** je Baustein in der Vorlage; die allgemeine Schriftgröße reicht jetzt von 8 bis 14
- **Arbeitskosten** nach § 35a EStG je Position oder Artikel markieren; Hinweis mit Netto, USt
  und Brutto auf der Rechnung, Text je Vorlage änderbar
- Rechnungen **ohne Zahlungsziel**: kein Fälligkeitsdatum, nie „überfällig“
- Reiter **Protokoll**: hält fest, wer wann was angelegt, geändert, gelöscht, festgeschrieben,
  storniert, bezahlt oder gesichert hat; mit Suche und CSV-Export. Nachträgliche Eingriffe in die
  Einträge werden gemeldet

## 1.0.3 – 29.12.2026

- Das Programm startet auch dort wieder, wo Smart App Control die bisherige Prüfbibliothek blockiert:
  Die Prüfregeln wertet jetzt reines Python aus. Wer deshalb nicht starten kann, lädt die neue
  `E-Rechnung.zip` einmal von Hand

## 1.0.2 – 28.12.2026

- **Wechsel von einer früheren Version einmal von Hand:** `E-Rechnung.zip` laden, vor dem
  Entpacken in den Eigenschaften „Zulassen“ anhaken, dann `start.bat` starten
- Es gibt keine `.exe` mehr: Das Programm startet mit `start.bat`. „Nach Updates suchen“ lädt die
  neue Version weiterhin aus den GitHub-Releases und installiert sie
- Daten liegen unter `%APPDATA%\E-Rechnung`, außer im Programmordner gibt es schon `daten`
- Ein Storno-Entwurf lässt Kunde und Positionen nicht mehr ändern und wird beim Festschreiben
  gegen die Originalrechnung geprüft
- Knöpfe und Rechtsklickmenüs sind nur aktiv, wenn sie zur gewählten Zeile passen
- Fenster fragen vor dem Verwerfen von Eingaben; Esc schließt sie
- Zahlungen lassen sich auch nach einem Storno zurücknehmen
- Nach dem Wiederherstellen zeigt „Speicherorte“ die neuen Ordner
- ZUGFeRD-PDF: Die XML-Datei ist als „Alternative“ eingebettet, wie in Deutschland vorgeschrieben.
  Bereits festgeschriebene Rechnungen bleiben unverändert
- Angaben aus der XML-Datei, die eine Vorlage nicht zeigt, stehen jetzt am Ende der Rechnung;
  bei mehreren Steuersätzen zusätzlich die Steuer gesamt, im klassischen Stil auch „1 Stunde“
- Platzhalter im Freitext werden auch in der XML-Datei ersetzt; die Steuernummer steht dort nur,
  wenn es keine USt-IdNr. gibt
- Geprüft wird nach Factur-X 1.10 (ZUGFeRD 2.6.0); „Prüfen“ prüft alle Profile auch gegen die
  Geschäftsregeln und meldet eine falsch eingebettete XML-Datei

## 1.0.1 – 28.12.2026

Keine Änderungen am Programm. Diese Version dient dazu, das Update zu erproben.

## 1.0.0 – 27.12.2026

Erste Version.

- Rechnungen als ZUGFeRD-PDF und XRechnung, mit Prüfung vor dem Festschreiben und Storno
- Angebote, die sich in Rechnungen umwandeln lassen
- Kunden- und Artikellisten mit Suche
- Vorlagen mit Logo und frei anzuordnenden Bausteinen, mit Live-Vorschau
- Zahlungsvermerke, Sicherung und Wiederherstellung, einstellbare Rechnungsnummern
- Prüfen fremder E-Rechnungen
- Update aus dem Programm heraus
