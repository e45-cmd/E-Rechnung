"""Datenhaltung, Eingabeprüfung und Berechnung."""
import itertools
import json
import os
import re
import shutil
import sqlite3
import sys
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

import protokoll

BASIS = Path(__file__).resolve().parent


def datenordner():
    """Ordner „daten“ im Programmordner, falls vorhanden, sonst %APPDATA%: So bleibt ein
    bisheriger Stand erhalten, und eine neu entpackte Version findet die Daten wieder."""
    daneben = BASIS / "daten"
    if daneben.is_dir():
        return daneben
    appdata = Path(os.environ["APPDATA"])
    alt, neu = appdata / "Rechnungsprogramm", appdata / "E-Rechnung"
    if "--selbsttest" in sys.argv:  # der Selbsttest verschiebt nie echte Daten
        return neu
    return uebernehmen(alt, neu)


def uebernehmen(alt, neu):
    """Benennt den Datenordner aus der Zeit vor der Umbenennung um. Geht das nicht sicher,
    wird er unter dem alten Namen weiterverwendet; eine leere Datenbank entsteht so nie."""
    if neu.exists() or not alt.is_dir():
        return neu
    try:
        einstellungen = alt / "einstellungen.json"
        # Selbst gewählte Orte innerhalb des alten Ordners würden sonst ins Leere zeigen
        if einstellungen.is_file() and any(
                Path(wert).is_relative_to(alt)
                for wert in json.loads(einstellungen.read_text("utf-8")).values()):
            return alt
        alt.rename(neu)
    except (OSError, ValueError, TypeError, AttributeError):
        return alt
    return neu


DATEN = datenordner()
# Liegt immer im Standardordner und merkt sich abweichende Speicherorte.
EINSTELLUNGEN = DATEN / "einstellungen.json"

SCHRIFTGROESSEN = ("8", "9", "10", "11", "12", "13", "14")
BAUSTEIN_GROESSEN = ("6", "7", *SCHRIFTGROESSEN, "16", "18", "20")
VORLAGEN_ARTEN = {"rechnung": "Rechnung", "angebot": "Angebot", "storno": "Storno"}
VORLAGE_STANDARD = {
    "art": "rechnung", "name": "Standard", "standard": False, "schrift": "Arial", "schriftgroesse": "10",
    "farbe": "#1F4E79", "rand": "20", "logo": "", "logo_name": "", "logo_position": "links",
    "logo_breite": "45", "kopf_adresse": True, "kopf_ausrichtung": "rechts",
    "absenderzeile": True, "angaben_position": "rechts", "tabellenstil": "linien",
    "spalte_pos": True, "titel": "Rechnung", "einleitung": "", "schlusstext": "",
    "lohnhinweis": "Im Rechnungsbetrag sind Arbeitskosten von {lohn_brutto} enthalten "
                   "(netto {lohn_netto}, darin {lohn_ust} USt).",
    "fusszeile": ["", "", ""], "fusslinie": True, "eigene_firma": False, "firma": {},
    "unterzeile": "", "leistungen": "",  # unter dem Firmennamen bzw. als eigener Baustein
    "textfarbe": "#000000",
    "stile": {},  # Textbereich -> abweichende Gestaltung, siehe TEXTBEREICHE
    "bausteine": [],  # leer: automatische Anordnung; sonst Lage je Baustein in Millimetern
}
# „positionen“ markiert, ab welcher Höhe Einleitung, Positionen und Summen fließen;
# alle anderen Bausteine liegen darüber.
BAUSTEIN_NAMEN = {"logo": "Logo", "kopf": "Firmenname und Anschrift", "absender": "Absenderzeile",
                  "anschrift": "Kundenanschrift", "angaben": "Rechnungsangaben",
                  "titel": "Überschrift und Betreff", "text": "Textfeld",
                  "leistungen": "Leistungsangebot", "kontakt": "Telefon und E-Mail",
                  "positionen": "Beginn der Positionen"}
# Ohne diese Bausteine fehlten der Rechnung Pflichtangaben
BAUSTEINE_PFLICHT = ("kopf", "anschrift", "angaben", "titel", "positionen")
# Mitgelieferte Gestaltung für Angebote und Stornos
VORLAGE_ANGEBOT = {
    **VORLAGE_STANDARD, "art": "angebot", "name": "Angebot", "titel": "Angebot", "farbe": "#1f6f5c",
    "tabellenstil": "gestreift",
    "einleitung": "Sehr geehrte Damen und Herren,\n\nvielen Dank für Ihre Anfrage. Gern bieten wir Ihnen an:",
    "schlusstext": "Bei Fragen zu diesem Angebot sind wir gern für Sie da.\n\nMit freundlichen Grüßen",
}
VORLAGE_STORNO = {
    **VORLAGE_STANDARD, "art": "storno", "name": "Storno", "titel": "Stornorechnung", "farbe": "#8a1c1c",
    "einleitung": "Sehr geehrte Damen und Herren,\n\nwir stornieren die unten genannte Rechnung.",
    "schlusstext": "Mit freundlichen Grüßen",
}
VORLAGEN_VORGABEN = {"rechnung": VORLAGE_STANDARD, "angebot": VORLAGE_ANGEBOT, "storno": VORLAGE_STORNO}
# Die Teile der Rechnung, die nicht als Baustein fest stehen, sondern fließen
TEXTBEREICHE = {"text": "Fließtext (Einleitung, Hinweise, Schluss)", "tabellenkopf": "Tabellenkopf",
                "positionen": "Positionen", "summen": "Summen", "gesamt": "Gesamtbetrag",
                "fusszeile": "Fußzeile"}


def vorlage_vereinheitlicht(v):
    """Früher gab es die Stile „modern“ und „klassisch“; heute gestalten sich alle Vorlagen gleich.
    Aus dem klassischen Titel „Rechnung Nr. …“ wird ein Titel mit Platzhalter."""
    if v.pop("stil", None) == "klassisch" and "{nummer}" not in v["titel"]:
        v["titel"] = f"{v['titel']} Nr. {{nummer}}".strip()
    return v


EINHEITEN = {"Stück": "C62", "Stunde": "HUR", "Tag": "DAY", "Monat": "MON",
             "Pauschal": "LS", "km": "KMT", "kg": "KGM", "m": "MTR", "m²": "MTK"}
SAETZE = ["19", "7", "0"]  # 0 % steht für Reverse Charge (EU)
RC_HINWEIS = "Steuerschuldnerschaft des Leistungsempfängers (Reverse Charge)"
ZAHLUNGSZIELE = (7, 14, 30)  # Tage ab Rechnungsdatum
ANGEBOT_GUELTIG = 30  # Tage
LAENDER = {
    "DE": "Deutschland", "AT": "Österreich", "BE": "Belgien", "BG": "Bulgarien", "CY": "Zypern",
    "CZ": "Tschechien", "DK": "Dänemark", "EE": "Estland", "ES": "Spanien", "FI": "Finnland",
    "FR": "Frankreich", "GR": "Griechenland", "HR": "Kroatien", "HU": "Ungarn", "IE": "Irland",
    "IT": "Italien", "LT": "Litauen", "LU": "Luxemburg", "LV": "Lettland", "MT": "Malta",
    "NL": "Niederlande", "PL": "Polen", "PT": "Portugal", "RO": "Rumänien", "SE": "Schweden",
    "SI": "Slowenien", "SK": "Slowakei",
}
NUMMERNFORMAT = "RE-{JJJJ}-{NNNN}"
STORNOFORMAT = "ST-{JJJJ}-{NNNN}"
ANGEBOTSFORMAT = "AN-{JJJJ}-{NNNN}"
TESTFORMAT = "TEST-{JJJJ}-{NNNN}"  # fest: Testrechnungen zählen getrennt und sind löschbar
TESTHINWEIS = "TESTRECHNUNG – keine gültige Rechnung, bitte nicht bezahlen."
KU_HINWEIS = "Steuerbefreiung nach § 19 UStG (Kleinunternehmer)"

TELEFON_FELDER = [("telefon", "Telefon Festnetz"), ("mobil", "Telefon Mobil"), ("fax", "Fax")]
# „*“ heißt: ohne dieses Feld kann nicht gespeichert werden
FIRMA_FELDER = [
    ("name", "Firmenname *"), ("strasse", "Straße und Nr."), ("plz", "PLZ"),
    ("ort", "Ort"), ("ustid", "USt-IdNr. (DE…)"), ("steuernr", "Steuernummer"),
    ("kontakt", "Ansprechperson"), *TELEFON_FELDER, ("email", "E-Mail"),
    ("iban", "IBAN"), ("bic", "BIC"), ("kontoinhaber", "Kontoinhaber"),
]
# Erst zum Festschreiben einer Rechnung nötig (zusätzlich eine Telefon- und Steuernummer)
FIRMA_FUER_RECHNUNG = ("name", "strasse", "plz", "ort", "kontakt", "email", "iban")
KUNDE_FELDER = [
    ("name", "Name *"), ("strasse", "Straße und Nr. *"), ("plz", "PLZ *"),
    ("ort", "Ort *"), ("email", "Rechnungs-E-Mail *"), *TELEFON_FELDER, ("ustid", "USt-IdNr."),
    ("referenz", "Kundennummer / Käuferreferenz"),
]


# Frei erfunden; .example-Adressen sind für Beispiele reserviert und nicht zustellbar.
BEISPIEL_KUNDEN = [
    {"name": "Beispielbau GmbH", "strasse": "Musterstraße 12", "plz": "12345", "ort": "Musterstadt",
     "email": "rechnung@beispielbau.example", "ustid": "DE123456789", "referenz": "K-1001"},
    {"name": "Muster & Partner Steuerberatung PartG", "strasse": "Beispielallee 4", "plz": "54321",
     "ort": "Beispielhausen", "email": "buchhaltung@muster-partner.example", "ustid": "",
     "referenz": "K-1002"},
    {"name": "Testcafé Sonnenschein e. K.", "strasse": "Probeweg 7", "plz": "23456",
     "ort": "Testdorf", "email": "info@testcafe.example", "ustid": "", "referenz": "K-1003"},
]
BEISPIEL_ARTIKEL = [
    {"nummer": "A-100", "text": "Beratung", "einheit": "Stunde", "preis": "95,00", "satz": "19"},
    {"nummer": "A-200", "text": "Anfahrt", "einheit": "Pauschal", "preis": "35,00", "satz": "19"},
    {"nummer": "A-300", "text": "Handbuch (gedruckt)", "einheit": "Stück", "preis": "24,90", "satz": "7"},
]
# Erfundenes Logo, damit die Testvorlage zeigt, wo ein Logo sitzt
BEISPIEL_LOGO = (
    "iVBORw0KGgoAAAANSUhEUgAAAWgAAAB4CAIAAABQJv+tAAACcUlEQVR42u3c0VHrQAyGUTnDW+gtVBJqoROKowBaCBDWv7TnPN8Z"
    "mMvos9ZxfFzvtwL4iYv/AkA4AOEAhAMQDkA4AIQDEA5AOADhAIQDQDgA4QCEAxAOQDgAhAMQDkA4gGQv+b/i18fnI//s9f3NnxPW"
    "ODJfVvxgLEQEhOOvvVAQ2CgcT++FgsDkcCxIhnzAnHAsToZ8QHX/OPbEapz+08HG0XtorR7QYONIu9RbPSA9HJlTqh0QelRpMZyO"
    "LRC0cXS5pFs9ICUcvaZRO+D8cHScQ+2AmvHt2B0IFtXq5t3FJJhhiAhH99nTDlgdjhlTpx3g1YFAcDgmXagtHbAiHPMmTTvAUQUI"
    "C8fUi7OlA2wcQEw4Zl+WLR1QHjkvX+oHRxWgXzh22OSdVsDGAQgH0Csc++zwTitg4wCEAxAOYGw4djv2u80BNg6gPHJul6F8b8DG"
    "AQgHIByAcAAIByAcgHAAwgEIB4BwAM90XO+38qx0eaYYbByAcADCAewdjn2O/W5wgI0DEA6gVzh22OGdU8DGAQgH0DEcszd55xQo"
    "bzkvbznHpSvkqDL1smzdAPc4gLBwzLs4WzdgxcYxadJUAxxVgOBwzLhQWzdg9cbRfepUA845qvSdPdUA9ziAVuHoeOm2bkAteMt5"
    "DXqYWjUg5ajSZRpVA4I2jvzVQzIg9+Zo5nyqBqR/qpI2paoB6UeVqGOLZEC/5zjOnVvVgJYbx1mrh2TAhHAsy4dkwLRw/F9B9ALm"
    "h+NZBdEL2DEcv4iIWIBwAOXjWEA4AOEAEA5AOADhAIQDEA4A4QCEAxAOQDgA4QAQDkA4AOEAhAMQDoCq+gYp56iYVz9XdAAAAABJ"
    "RU5ErkJggg==")


SUCHE_AB = 3  # Zeichen, ab denen ein Auswahlfeld filtert
KUNDE_SUCHFELDER = ("name", "ort", "referenz")
ARTIKEL_SUCHFELDER = ("text", "nummer")


def suchen(eintraege, text, felder):
    """Einträge, bei denen jedes eingegebene Wort in einem der Felder vorkommt. Beginnt das
    erste Feld mit der Eingabe, steht der Eintrag vorn. Kürzere Eingaben filtern nicht."""
    gesucht = text.strip().casefold()
    if len(gesucht) < SUCHE_AB:
        return list(eintraege)
    treffer = [e for e in eintraege
               if all(wort in " ".join(e.get(f, "") for f in felder).casefold()
                      for wort in gesucht.split())]
    return sorted(treffer, key=lambda e: (not e[felder[0]].casefold().startswith(gesucht),
                                          e[felder[0]].casefold()))


# Auswahl in dieser Reihenfolge; nur Währungen mit zwei Nachkommastellen
WAEHRUNGEN = {"EUR": "Euro €", "USD": "US-Dollar $", "CHF": "Franken CHF", "GBP": "Pfund £",
              "DKK": "Dän. Krone DKK", "SEK": "Schwed. Kr. SEK", "NOK": "Norw. Krone NOK",
              "PLN": "Złoty PLN", "CZK": "Tsch. Krone CZK"}


class Fehler(Exception):
    """Fehler mit einer Meldung für die Oberfläche."""


def zahl(text):
    """Liest deutsche Zahlen: 1.234,50 / 1234,5 / 12.5"""
    t = str(text).strip().replace(" ", "").replace("€", "")
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?[1-9]\d{0,2}(\.\d{3})+", t):
        t = t.replace(".", "")
    try:
        wert = Decimal(t)
    except InvalidOperation:
        raise Fehler(f"Keine gültige Zahl: {text!r}")
    if not wert.is_finite():
        raise Fehler(f"Keine gültige Zahl: {text!r}")
    return wert


def datum(text):
    try:
        return datetime.strptime(str(text).strip(), "%d.%m.%Y").date()
    except ValueError:
        raise Fehler(f"Datum bitte als TT.MM.JJJJ angeben: {text!r}")


def rund(wert):
    return wert.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def waehrung(daten):
    """Währungscode eines Belegs oder Artikels; ohne Angabe Euro."""
    return daten.get("waehrung") or "EUR"


def waehrungszeichen(code):
    return "€" if code == "EUR" else code


def waehrung_von_auswahl(beschriftung):
    return next(code for code, text in WAEHRUNGEN.items() if text == beschriftung)


def geld(wert, code="EUR"):
    s = f"{rund(wert):,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".") + " " + waehrungszeichen(code)


def euro(wert):
    return geld(wert)


def kurs(rechnung):
    """Umrechnungskurs „1 EUR = x“. Eigenes Lesen: In „1.083“ trennt der Punkt Nachkommastellen."""
    try:
        wert = Decimal(str(rechnung.get("kurs", "")).strip().replace(",", "."))
    except InvalidOperation:
        wert = Decimal(0)
    if not wert.is_finite() or wert <= 0:
        raise Fehler(f"Umrechnungskurs angeben: 1 EUR = ? {waehrung(rechnung)}")
    return wert


def steuer_in_euro(rechnung, steuer):
    """Die Umsatzsteuer in Euro, wenn ein Beleg in anderer Währung Steuer ausweist, sonst None."""
    if waehrung(rechnung) == "EUR" or not steuer:
        return None
    return rund(steuer / kurs(rechnung))


def berechne(rechnung, kleinunternehmer):
    """Liefert Positionen mit Netto, Steuergruppen und Summen."""
    positionen, basis = [], {}
    for p in rechnung["positionen"]:
        menge, preis = zahl(p["menge"]), zahl(p["preis"])
        satz = Decimal(0) if kleinunternehmer else Decimal(p["satz"])
        netto = rund(menge * preis)
        positionen.append({**p, "menge_d": menge, "preis_d": preis, "satz_d": satz, "netto": netto})
        basis[satz] = basis.get(satz, Decimal(0)) + netto
    gruppen = [{"satz": s, "basis": b, "steuer": rund(b * s / 100)}
               for s, b in sorted(basis.items(), reverse=True)]
    netto = sum((g["basis"] for g in gruppen), Decimal(0))
    steuer = sum((g["steuer"] for g in gruppen), Decimal(0))
    return {"positionen": positionen, "gruppen": gruppen, "netto": netto,
            "steuer": steuer, "brutto": netto + steuer}


def arbeitskosten(rechnung, kleinunternehmer):
    """Summen der als Arbeitskosten markierten Positionen (§ 35a EStG), sonst None."""
    lohn = [p for p in rechnung["positionen"] if p.get("arbeit")]
    if not lohn:
        return None
    s = berechne({"positionen": lohn}, kleinunternehmer)
    return {"netto": s["netto"], "ust": s["steuer"], "brutto": s["brutto"]}


def lohnhinweis(rechnung, vorlage):
    """Der Hinweis zu den Arbeitskosten, leer wenn keiner auf die Rechnung gehört."""
    ku = rechnung["kleinunternehmer"]
    lohn = arbeitskosten(rechnung, ku)
    if not lohn or rechnung.get("art") == "angebot" or not rechnung.get("lohnhinweis", True):
        return ""
    text = vorlage.get("lohnhinweis", VORLAGE_STANDARD["lohnhinweis"])
    if ku and text == VORLAGE_STANDARD["lohnhinweis"]:  # ohne Umsatzsteuer gibt es nichts aufzuteilen
        text = "Im Rechnungsbetrag sind Arbeitskosten von {lohn_brutto} enthalten."
    for name, wert in lohn.items():
        text = text.replace(f"{{lohn_{name}}}", geld(wert, waehrung(rechnung)))
    return text.strip()


def iban_gueltig(text):
    """Prüfziffer nach ISO 13616 (Modulo 97)."""
    t = text.replace(" ", "").upper()
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", t):
        return False
    return int("".join(str(int(c, 36)) for c in t[4:] + t[:4])) % 97 == 1


def telefon(firma):
    """Die Nummer für die E-Rechnung: Festnetz, ersatzweise Mobil."""
    return firma.get("telefon", "").strip() or firma.get("mobil", "").strip()


def _reverse_charge_fehlt(firma, kunde):
    fehlt = []
    if not firma.get("ustid", "").strip():
        fehlt.append("Reverse Charge: eigene USt-IdNr.")
    land = kunde.get("land") or "DE"
    ustid = kunde.get("ustid", "").replace(" ", "").upper()
    if land == "DE":
        fehlt.append("Reverse Charge (0 %): beim Kunden ein anderes EU-Land als Deutschland wählen")
    elif not ustid.startswith("EL" if land == "GR" else land):
        fehlt.append(f"Reverse Charge: USt-IdNr. des Kunden passend zum Land ({LAENDER.get(land, land)})")
    return fehlt


def faellig_am(rechnungsdatum, tage):
    return f"{datum(rechnungsdatum) + timedelta(days=tage):%d.%m.%Y}"


def zahlungsziel(rechnungsdatum, faellig):
    """Das vordefinierte Zahlungsziel, dem die beiden Daten entsprechen, sonst None."""
    try:
        tage = (datum(faellig) - datum(rechnungsdatum)).days
    except Fehler:
        return None
    return tage if tage in ZAHLUNGSZIELE else None


def einzeilig(text):
    """Mehrzeilige Beschreibung für Listen und Auswahlfelder."""
    return " / ".join(z.strip() for z in text.splitlines() if z.strip())


def rechnungsstatus(rechnung, bezahlt_am, stornierte, heute=None):
    """stornierte: {Rechnungsnummer: Nummer des festgeschriebenen Stornos}, siehe stornierte_nummern."""
    if not rechnung["nummer"]:
        return "Entwurf (Test)" if rechnung.get("test") else "Entwurf"
    if rechnung.get("test"):  # zählt nie als offen oder überfällig
        if rechnung.get("storno_zu"):
            return f"Test, zu {rechnung['storno_zu']['nummer']}"
        ersatz = stornierte.get(rechnung["nummer"]) if stornierte else None
        return f"Test, storniert durch {ersatz}" if ersatz else "Test"
    if rechnung.get("storno_zu"):
        return f"zu {rechnung['storno_zu']['nummer']}"
    if rechnung["nummer"] in stornierte:
        return f"storniert durch {stornierte[rechnung['nummer']]}"
    if bezahlt_am:
        return f"bezahlt am {bezahlt_am}"
    faellig = rechnung["faellig"]  # leer: ohne Zahlungsziel, also nie überfällig
    return "überfällig" if faellig and datum(faellig) < (heute or date.today()) else "offen"


def stornierte_nummern(rechnungen):
    """{stornierte Rechnung: ihr Storno}"""
    return {r["storno_zu"]["nummer"]: r["nummer"]
            for r in rechnungen if r["nummer"] and r.get("storno_zu")}


def pruefe(rechnung, firma, kunde):
    """Verständliche Prüfung vor der XML-Erzeugung."""
    fehlt = [f"Firma: {t.rstrip(' *')}" for k, t in FIRMA_FELDER
             if k in FIRMA_FUER_RECHNUNG and not firma.get(k, "").strip()]
    if not telefon(firma):
        fehlt.append("Firma: Telefon (Festnetz oder Mobil)")
    fehlt += [f"Kunde: {t.rstrip(' *')}" for k, t in KUNDE_FELDER
              if t.endswith("*") and not kunde.get(k, "").strip()]
    if not firma.get("ustid", "").strip() and not firma.get("steuernr", "").strip():
        fehlt.append("Firma: USt-IdNr. oder Steuernummer")
    if firma.get("iban", "").strip() and not iban_gueltig(firma["iban"]):
        fehlt.append("Firma: IBAN ist ungültig (Prüfziffer stimmt nicht)")
    if not rechnung["positionen"]:
        fehlt.append("Mindestens eine Position")
    if (waehrung(rechnung) != "EUR"
            and not rechnung.get("kleinunternehmer", firma.get("kleinunternehmer"))
            and any(str(p.get("satz", "0")) != "0" for p in rechnung["positionen"])):
        try:
            kurs(rechnung)
        except Fehler as e:
            fehlt.append(f"{e} (die Umsatzsteuer muss auch in Euro auf der Rechnung stehen)")
    for i, p in enumerate(rechnung["positionen"], 1):
        if not p["text"].strip():
            fehlt.append(f"Position {i}: Beschreibung")
        if zahl(p["preis"]) < 0:
            fehlt.append(f"Position {i}: Preis darf nicht negativ sein (Menge negativ angeben)")
        for feld in ("menge", "preis"):
            if -zahl(p[feld]).as_tuple().exponent > 4:
                fehlt.append(f"Position {i}: {feld} mit höchstens 4 Nachkommastellen")
    if not rechnung.get("kleinunternehmer") and any(p["satz"] == "0" for p in rechnung["positionen"]):
        fehlt += _reverse_charge_fehlt(firma, kunde)
    if fehlt:
        raise Fehler("Bitte ergänzen oder korrigieren:\n• " + "\n• ".join(fehlt))
    datum(rechnung["datum"])
    datum(rechnung["leistungsdatum"])
    if rechnung["faellig"]:  # leer: ohne Zahlungsziel
        datum(rechnung["faellig"])


def einstellungen_lesen(datei=EINSTELLUNGEN):
    try:
        return json.loads(Path(datei).read_text("utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        raise Fehler(f"Die Einstellungen sind nicht lesbar:\n{datei}\n{e}")


def orte(datei=EINSTELLUNGEN):
    """Ordner der Datenbank und des Rechnungsarchivs. Ein selbst gewählter Ort muss
    erreichbar sein, sonst entstünde unbemerkt eine leere Datenbank (doppelte Nummern)."""
    e = einstellungen_lesen(datei)
    ordner = Path(e.get("datenbank") or DATEN)
    if e.get("datenbank") and not (ordner / "daten.db").is_file():
        raise Fehler(f"Die Datenbank wurde nicht gefunden:\n{ordner / 'daten.db'}")
    archiv = Path(e.get("archiv") or ordner / "archiv")
    if e.get("archiv") and not archiv.is_dir():
        raise Fehler(f"Der Rechnungsordner wurde nicht gefunden:\n{archiv}")
    return ordner, archiv


ZUSATZORTE = {"angebote": "Angebotsordner", "stornos": "Stornoordner"}


def zusatzorte(datei=EINSTELLUNGEN):
    """Eigene Ordner für Angebote und Stornos, je None, solange sie am Standardort liegen."""
    e = einstellungen_lesen(datei)
    for schluessel, name in ZUSATZORTE.items():
        if e.get(schluessel) and not Path(e[schluessel]).is_dir():
            raise Fehler(f"Der {name} wurde nicht gefunden:\n{e[schluessel]}")
    return tuple(Path(e[s]) if e.get(s) else None for s in ZUSATZORTE)


def orte_speichern(ordner, archiv, datei=EINSTELLUNGEN, angebote=None, stornos=None):
    """Merkt nur Abweichungen vom Standard."""
    ordner, archiv, datei = Path(ordner).resolve(), Path(archiv).resolve(), Path(datei)
    e = {}
    if ordner != DATEN.resolve():
        e["datenbank"] = str(ordner)
    if archiv != ordner / "archiv":
        e["archiv"] = str(archiv)
    if angebote and Path(angebote).resolve() != archiv / "Angebote":
        e["angebote"] = str(Path(angebote).resolve())
    if stornos and Path(stornos).resolve() != archiv:
        e["stornos"] = str(Path(stornos).resolve())
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_text(json.dumps(e, indent=2), encoding="utf-8")


def _archiv_kopieren(paare):
    """paare: (Quellordner, Zielordner). Kopiert fehlende Dateien. Vorhandene, abweichende
    Dateien brechen alles ab, bevor etwas geschrieben ist. Jede Datei gehört zum genauesten
    Quellordner. Liefert alle (alt, neu), die jetzt an einem anderen Ort liegen."""
    offen, umgezogen, vergeben = {}, [], set()
    for quelle, ziel in sorted(paare, key=lambda p: len(p[0].parts), reverse=True):
        if not quelle.is_dir():
            continue
        if quelle != ziel and (quelle in ziel.parents or ziel in quelle.parents):
            raise Fehler("Ein neuer Ordner darf nicht im bisherigen liegen (und umgekehrt).")
        for datei in (d for d in quelle.rglob("*") if d.is_file()):
            if datei in vergeben:
                continue
            vergeben.add(datei)
            if quelle == ziel:
                continue
            neu = ziel / datei.relative_to(quelle)
            if not neu.exists():
                offen[neu] = datei
            elif neu.read_bytes() != datei.read_bytes():
                raise Fehler(f"Im Zielordner liegt bereits eine andere Datei:\n{neu}\n"
                             "Es wurde nichts geändert.")
            umgezogen.append((datei, neu))
    for neu, datei in offen.items():
        neu.parent.mkdir(parents=True, exist_ok=True)
        halb = neu.with_name(neu.name + ".tmp")
        shutil.copyfile(datei, halb)
        os.replace(halb, neu)
        if neu.name != "sha256.txt":
            neu.chmod(0o444)
    return umgezogen


def _alte_dateien_entfernen(speicher, umgezogen):
    """Entfernt am alten Ort nur, was das Programm selbst angelegt hat und was am neuen Ort
    nachweislich gleich vorliegt. Liefert, was sich nicht entfernen ließ."""
    nummern = {b["nummer"] for b in speicher.rechnungen() + speicher.angebote() if b["nummer"]}
    anlagen = speicher.ordner.resolve() / "anlagen"
    reste, ordner = [], set()
    for alt, neu in umgezogen:
        eigen = alt.parent.name in nummern or anlagen in alt.parents
        if not eigen or alt.resolve() == neu.resolve():
            continue
        try:
            if alt.read_bytes() != neu.read_bytes():
                reste.append(alt)
                continue
            alt.chmod(0o666)
            alt.unlink()
            ordner.update((alt.parent, alt.parent.parent))
        except OSError:
            reste.append(alt)
    wurzeln = {p.resolve() for p in (speicher.ordner, speicher.archiv)}
    for leer in sorted(ordner - wurzeln, key=lambda p: len(p.parts), reverse=True):
        try:
            leer.rmdir()  # nur, wenn wirklich leer
        except OSError:
            pass
    return reste


def _belegordner_loeschen(ordner):
    """Entfernt genau die beim Festschreiben abgelegten Dateien; Fremdes bleibt liegen."""
    liste = ordner / "sha256.txt"
    try:
        if not liste.is_file():
            return
        namen = [z.partition("  ")[2] for z in liste.read_text(encoding="utf-8").splitlines()]
        for datei in [*(ordner / n for n in namen if n and Path(n).name == n), liste]:
            if datei.is_file():
                datei.chmod(0o666)
                datei.unlink()
        if not any(ordner.iterdir()):
            ordner.rmdir()
    except OSError as e:
        raise Fehler(f"Gelöscht, aber nicht alle Dateien ließen sich entfernen (noch geöffnet?):\n"
                     f"{ordner}\n{e}")


def umziehen(speicher, ordner, archiv, datei=EINSTELLUNGEN, angebote=None, stornos=None,
             verschieben=False):
    """Wechselt die Speicherorte und liefert den neuen Speicher. Liegt am Ziel noch keine
    Datenbank, werden Datenbank und Rechnungen dorthin kopiert; sonst wird die vorhandene
    geöffnet. Am alten Ort wird nur beim Verschieben etwas entfernt, und erst, wenn alles
    am neuen Ort liegt; was sich nicht entfernen ließ, steht in „reste“ des neuen Speichers.
    angebote/stornos: None = Standardort."""
    ordner, archiv = Path(ordner).resolve(), Path(archiv).resolve()
    angebote = Path(angebote).resolve() if angebote else archiv / "Angebote"
    stornos = Path(stornos).resolve() if stornos else archiv
    gleich = ordner == speicher.ordner.resolve()
    vorhanden = (ordner / "daten.db").is_file()
    umgezogen = []
    if gleich or not vorhanden:
        speicher.pruefe_ordner()
        paare = [(speicher.ordner.resolve() / "anlagen", ordner / "anlagen"),
                 (speicher.archiv.resolve(), archiv),
                 (speicher.angebote_ordner.resolve(), angebote)]
        paare += [(speicher.ordner_von(r).resolve(), stornos / r["nummer"])
                  for r in speicher.rechnungen() if r["nummer"] and r.get("storno_zu")]
        umgezogen = _archiv_kopieren(paare)
    if not gleich and not vorhanden:
        ordner.mkdir(parents=True, exist_ok=True)
        kopie = sqlite3.connect(ordner / "daten.db")
        try:
            speicher.db.backup(kopie)
        finally:
            kopie.close()
    neu = Speicher(ordner, archiv, angebote, stornos)
    if neu.alle_orte() != speicher.alle_orte():
        with neu.db:
            art = "verschoben" if verschieben else "kopiert" if not vorhanden else "gewechselt"
            neu.protokollieren("Speicherorte geändert", "Einstellung", "Speicherorte",
                               f"Daten {art}: {ordner}; Rechnungen: {archiv}; Angebote: {angebote}; "
                               f"Stornos: {stornos}")
    orte_speichern(ordner, archiv, datei, angebote, stornos)
    neu.reste = []
    if verschieben and (gleich or not vorhanden):
        if not gleich and neu.db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise Fehler("Die kopierte Datenbank ist beschädigt. Der alte Ort blieb unverändert.")
        neu.reste = _alte_dateien_entfernen(speicher, umgezogen)
        if not gleich:
            alte_datenbank = speicher.ordner.resolve() / "daten.db"
            speicher.db.close()
            try:
                alte_datenbank.unlink()
            except OSError:
                neu.reste.append(alte_datenbank)
    return neu


class Speicher:
    def __init__(self, ordner=None, archiv=None, angebote=None, stornos=None):
        if ordner is None:
            ordner, archiv = orte()
            angebote, stornos = zusatzorte()
        self.ordner = Path(ordner)
        self.archiv = Path(archiv or self.ordner / "archiv")
        self.angebote_ordner = Path(angebote or self.archiv / "Angebote")
        self.storno_ordner = Path(stornos or self.archiv)
        self.ordner.mkdir(parents=True, exist_ok=True)
        self.archiv.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.ordner / "daten.db")
        self.db.executescript(protokoll.TABELLE + """
            CREATE TABLE IF NOT EXISTS firma(id INTEGER PRIMARY KEY, j TEXT);
            CREATE TABLE IF NOT EXISTS kunden(id INTEGER PRIMARY KEY, j TEXT);
            CREATE TABLE IF NOT EXISTS rechnungen(
                id INTEGER PRIMARY KEY, nummer TEXT UNIQUE, j TEXT);
            CREATE TABLE IF NOT EXISTS vorlagen(id INTEGER PRIMARY KEY, j TEXT);
            CREATE TABLE IF NOT EXISTS artikel(id INTEGER PRIMARY KEY, j TEXT);
            CREATE TABLE IF NOT EXISTS einstellungen(name TEXT PRIMARY KEY, j TEXT);
            CREATE TABLE IF NOT EXISTS zahlungen(rechnung_id INTEGER PRIMARY KEY, datum TEXT);
            CREATE TABLE IF NOT EXISTS angebote(id INTEGER PRIMARY KEY, nummer TEXT UNIQUE, j TEXT);
        """)

    def alle_orte(self):
        orte = (self.ordner, self.archiv, self.angebote_ordner, self.storno_ordner)
        return tuple(p.resolve() for p in orte)

    def ordner_von(self, beleg):
        """Der Ordner mit den Dateien einer festgeschriebenen Rechnung, eines Stornos oder Angebots."""
        basis = (self.angebote_ordner if beleg.get("art") == "angebot"
                 else self.storno_ordner if beleg.get("storno_zu") else self.archiv)
        return basis / beleg["nummer"]

    def pruefe_ordner(self, beleg=None):
        """Wirft einen Fehler, wenn der Ordner für diesen Beleg (ohne: irgendeiner) nicht erreichbar ist."""
        angebote = self.angebote_ordner
        if angebote == self.archiv / "Angebote":  # entsteht erst mit dem ersten Angebot
            angebote = self.archiv
        noetig = {"Rechnungsordner": self.archiv, "Angebotsordner": angebote,
                  "Stornoordner": self.storno_ordner}
        if beleg is not None:
            name = ("Angebotsordner" if beleg.get("art") == "angebot"
                    else "Stornoordner" if beleg.get("storno_zu") else "Rechnungsordner")
            noetig = {name: noetig[name]}
        for name, pfad in noetig.items():
            if not pfad.is_dir():
                raise Fehler(f"Der {name} ist nicht erreichbar:\n{pfad}")

    def einstellung(self, name, vorgabe=None):
        r = self.db.execute("SELECT j FROM einstellungen WHERE name=?", (name,)).fetchone()
        return json.loads(r[0]) if r else vorgabe

    def protokollieren(self, aktion, art, objekt="", text=""):
        """Nur innerhalb von „with self.db“ aufrufen: Änderung und Eintrag gelten gemeinsam."""
        protokoll.eintragen(self.db, aktion, art, objekt, text)

    def einstellung_speichern(self, name, wert):
        with self.db:
            kreise = {"nummernkreis": ("Rechnungsnummern", NUMMERNFORMAT),
                      "stornokreis": ("Stornonummern", STORNOFORMAT),
                      "angebotskreis": ("Angebotsnummern", ANGEBOTSFORMAT)}
            if name in kreise:
                titel, vorgabe = kreise[name]
                alt, neu = ((x.get("format", vorgabe), x.get("start", 1))
                            for x in (self.einstellung(name, {}), wert))
                if alt != neu:
                    self.protokollieren("Nummernkreis geändert", "Einstellung", titel,
                                        f"Format {neu[0]}, mindestens {neu[1]}")
            self.db.execute("INSERT OR REPLACE INTO einstellungen VALUES(?,?)", (name, json.dumps(wert)))

    def firma(self):
        r = self.db.execute("SELECT j FROM firma WHERE id=1").fetchone()
        return json.loads(r[0]) if r else {"kleinunternehmer": False}

    def firma_speichern(self, f):
        with self.db:
            if f != self.firma():
                self.protokollieren("Firmendaten geändert", "Stammdaten", "Meine Firma", f.get("name", ""))
            self.db.execute("INSERT OR REPLACE INTO firma VALUES(1,?)", (json.dumps(f),))

    def vorlagen(self):
        liste = [vorlage_vereinheitlicht({**VORLAGE_STANDARD, **json.loads(j), "id": i})
                 for i, j in self.db.execute("SELECT id,j FROM vorlagen")]
        return sorted(liste, key=lambda v: v["name"].lower())

    def vorlage(self, vid=None, art="rechnung"):
        """Gewählte Vorlage dieser Art, sonst deren Standardvorlage. Ohne beides: bei Rechnungen
        die eingebaute, bei Angebot und Storno None."""
        alle = [v for v in self.vorlagen() if v["art"] == art]
        for treffer in ([v for v in alle if v["id"] == vid], [v for v in alle if v["standard"]]):
            if treffer:
                return treffer[0]
        return dict(VORLAGE_STANDARD) if art == "rechnung" else None

    def vorlage_speichern(self, v):
        daten = {x: y for x, y in v.items() if x != "id"}
        bisher = next((a for a in self.vorlagen() if a["id"] == v.get("id")), None)
        with self.db:
            if bisher != {**VORLAGE_STANDARD, **v}:
                self.protokollieren("Vorlage geändert" if v.get("id") else "Vorlage angelegt",
                                    "Vorlage", daten["name"])
            if daten["standard"]:
                for andere in self.vorlagen():
                    if (andere["id"] != v.get("id") and andere["standard"]
                            and andere["art"] == daten.get("art", "rechnung")):
                        andere["standard"] = False
                        aid = andere.pop("id")
                        self.db.execute("UPDATE vorlagen SET j=? WHERE id=?", (json.dumps(andere), aid))
            if v.get("id"):
                self.db.execute("UPDATE vorlagen SET j=? WHERE id=?", (json.dumps(daten), v["id"]))
                return v["id"]
            return self.db.execute("INSERT INTO vorlagen(j) VALUES(?)", (json.dumps(daten),)).lastrowid

    def vorlage_loeschen(self, vid):
        namen = [v["name"] for v in self.vorlagen() if v["id"] == vid]
        with self.db:
            for name in namen:
                self.protokollieren("Vorlage gelöscht", "Vorlage", name)
            self.db.execute("DELETE FROM vorlagen WHERE id=?", (vid,))

    def absender_und_vorlage(self, rechnung):
        """Firmendaten und Vorlage, mit denen diese Rechnung ausgestellt wird.
        Ein Storno übernimmt beides vom Original."""
        storno = rechnung.get("storno_zu") or {}
        vid = rechnung.get("vorlage_id")
        if storno.get("firma"):  # die Absenderdaten bleiben die des Originals
            original = {**VORLAGE_STANDARD, **(storno.get("vorlage") or {})}
            eigene = self.vorlage(vid, "storno")
            if eigene:
                return storno["firma"], {**eigene, "logo": eigene["logo"] or original["logo"]}
            return storno["firma"], original
        v = (rechnung.get("art") == "angebot" and self.vorlage(vid, "angebot")) or self.vorlage(vid)
        return (v["firma"] if v["eigene_firma"] else self.firma()), v

    def artikel(self):
        liste = [{**json.loads(j), "id": i} for i, j in self.db.execute("SELECT id,j FROM artikel")]
        return sorted(liste, key=lambda a: a["text"].lower())

    def artikel_speichern(self, a):
        if not a["text"].strip():
            raise Fehler("Bitte eine Beschreibung angeben.")
        preis = zahl(a["preis"])
        if preis < 0 or -preis.as_tuple().exponent > 4:
            raise Fehler("Der Preis darf nicht negativ sein und höchstens 4 Nachkommastellen haben.")
        if waehrung(a) not in WAEHRUNGEN:
            raise Fehler(f"Unbekannte Währung: {a['waehrung']}")
        daten = json.dumps({x: y for x, y in a.items() if x != "id"})
        bisher = next((x for x in self.artikel() if x["id"] == a.get("id")), None)
        with self.db:
            if bisher != a:
                self.protokollieren("Artikel geändert" if a.get("id") else "Artikel angelegt",
                                    "Artikel", a.get("nummer") or einzeilig(a["text"]))
            if a.get("id"):
                self.db.execute("UPDATE artikel SET j=? WHERE id=?", (daten, a["id"]))
                return a["id"]
            return self.db.execute("INSERT INTO artikel(j) VALUES(?)", (daten,)).lastrowid

    def artikel_loeschen(self, aid):
        weg = [a for a in self.artikel() if a["id"] == aid]
        with self.db:
            for a in weg:
                self.protokollieren("Artikel gelöscht", "Artikel", a.get("nummer") or einzeilig(a["text"]))
            self.db.execute("DELETE FROM artikel WHERE id=?", (aid,))

    def kunden(self):
        liste = [{**json.loads(j), "id": i} for i, j in self.db.execute("SELECT id,j FROM kunden")]
        return sorted(liste, key=lambda k: k["name"].lower())

    def kunde(self, kid):
        r = self.db.execute("SELECT j FROM kunden WHERE id=?", (kid,)).fetchone()
        if not r:
            raise Fehler("Kunde nicht gefunden.")
        return {**json.loads(r[0]), "id": kid}

    def beispieldaten(self):
        """Für eine neu angelegte Datenbank: erfundene Kunden, Artikel und Vorlagen."""
        for k in BEISPIEL_KUNDEN:
            self.kunde_speichern(dict(k))
        self.vorlage_speichern({**VORLAGE_STANDARD, "standard": True,
                                "einleitung": "Sehr geehrte Damen und Herren,",
                                "schlusstext": "Vielen Dank für Ihren Auftrag."})
        self.vorlage_speichern({**VORLAGE_ANGEBOT, "standard": True})
        self.vorlage_speichern({**VORLAGE_STORNO, "standard": True})
        self.vorlage_speichern({**VORLAGE_STANDARD, "name": "Testvorlage", "farbe": "#0b6e4f",
                                "tabellenstil": "gestreift", "logo": BEISPIEL_LOGO, "logo_name": "beispiel.png",
                                "einleitung": "Guten Tag,\nfür unsere Leistungen berechnen wir:",
                                "schlusstext": "Vielen Dank, {kunde}!"})
        for a in BEISPIEL_ARTIKEL:
            self.artikel_speichern(dict(a))
        with self.db:  # die Beispiele sind keine Änderung des Nutzers
            self.db.execute("DELETE FROM protokoll")
            self.db.execute("DELETE FROM einstellungen WHERE name='protokollstand'")
            self.db.execute("DELETE FROM sqlite_sequence WHERE name='protokoll'")

    def kunde_loeschen(self, kid):
        if any(r["kunde_id"] == kid for r in self.rechnungen() + self.angebote()):
            raise Fehler("Zu diesem Kunden gibt es Rechnungen, Angebote oder Entwürfe. "
                         "Er kann nicht gelöscht werden.")
        name = self.kunde(kid)["name"]
        with self.db:
            self.protokollieren("Kunde gelöscht", "Kunde", name)
            self.db.execute("DELETE FROM kunden WHERE id=?", (kid,))

    def kunde_speichern(self, k):
        nummer = k.get("referenz", "").strip().casefold()
        if nummer:
            for andere in self.kunden():
                if andere["id"] != k.get("id") and andere.get("referenz", "").strip().casefold() == nummer:
                    raise Fehler(f"Die Kundennummer {k['referenz'].strip()} ist schon vergeben "
                                 f"an „{andere['name']}“.")
        daten = json.dumps({x: y for x, y in k.items() if x != "id"})
        bisher = next((a for a in self.kunden() if a["id"] == k.get("id")), None)
        with self.db:
            if bisher != k:
                self.protokollieren("Kunde geändert" if k.get("id") else "Kunde angelegt",
                                    "Kunde", k.get("name", ""))
            if k.get("id"):
                self.db.execute("UPDATE kunden SET j=? WHERE id=?", (daten, k["id"]))
                return k["id"]
            return self.db.execute("INSERT INTO kunden(j) VALUES(?)", (daten,)).lastrowid

    def rechnungen(self):
        return [{**json.loads(j), "id": i, "nummer": n} for i, n, j in
                self.db.execute("SELECT id,nummer,j FROM rechnungen ORDER BY id DESC")]

    def rechnung(self, rid):
        r = self.db.execute("SELECT nummer,j FROM rechnungen WHERE id=?", (rid,)).fetchone()
        if not r:
            raise Fehler("Rechnung nicht gefunden.")
        return {**json.loads(r[1]), "id": rid, "nummer": r[0]}

    def rechnung_speichern(self, r):
        """Speichert einen Entwurf. Festgeschriebene Rechnungen sind unveränderlich."""
        if r.get("id") and self.rechnung(r["id"])["nummer"]:
            raise Fehler("Festgeschriebene Rechnungen können nicht geändert werden.")
        daten = json.dumps({x: y for x, y in r.items() if x not in ("id", "nummer")})
        bisher = r.get("id") and self.db.execute("SELECT j FROM rechnungen WHERE id=?",
                                                 (r["id"],)).fetchone()[0]
        with self.db:
            nummer = r.get("id")
            if nummer:
                self.db.execute("UPDATE rechnungen SET j=? WHERE id=?", (daten, nummer))
                if json.loads(bisher) == json.loads(daten):
                    return nummer
            else:
                nummer = self.db.execute("INSERT INTO rechnungen(j) VALUES(?)", (daten,)).lastrowid
            self.protokollieren("Entwurf geändert" if r.get("id") else "Entwurf angelegt",
                                "Rechnung", f"Entwurf {nummer}", f"Datum {r.get('datum', '')}")
            return nummer

    def entwurf_loeschen(self, rid):
        with self.db:
            if self.db.execute("SELECT 1 FROM rechnungen WHERE id=? AND nummer IS NULL", (rid,)).fetchone():
                self.protokollieren("Entwurf gelöscht", "Rechnung", f"Entwurf {rid}")
            self.db.execute("DELETE FROM rechnungen WHERE id=? AND nummer IS NULL", (rid,))

    def zahlungen(self):
        """{Rechnungs-ID: bezahlt am}. Getrennt gespeichert: Die Rechnung selbst bleibt unverändert."""
        return dict(self.db.execute("SELECT rechnung_id, datum FROM zahlungen"))

    def zahlung_speichern(self, rid, bezahlt_am):
        """bezahlt_am leer nimmt die Zahlung zurück."""
        r = self.rechnung(rid)
        # Zurücknehmen geht immer, auch wenn die Rechnung inzwischen storniert ist
        if bezahlt_am and (not r["nummer"] or r.get("storno_zu")
                           or r["nummer"] in stornierte_nummern(self.rechnungen())):
            raise Fehler("Nur festgeschriebene, nicht stornierte Rechnungen können bezahlt werden.")
        bisher = self.zahlungen().get(rid)
        with self.db:
            if (bezahlt_am or None) != bisher:
                self.protokollieren("Zahlung vermerkt" if bezahlt_am else "Zahlung zurückgenommen",
                                    "Rechnung", r["nummer"], f"bezahlt am {bezahlt_am or bisher}")
            if bezahlt_am:
                datum(bezahlt_am)
                self.db.execute("INSERT OR REPLACE INTO zahlungen VALUES(?,?)", (rid, bezahlt_am))
            else:
                self.db.execute("DELETE FROM zahlungen WHERE rechnung_id=?", (rid,))

    def angebote(self):
        return [{**json.loads(j), "id": i, "nummer": n} for i, n, j in
                self.db.execute("SELECT id,nummer,j FROM angebote ORDER BY id DESC")]

    def angebot(self, aid):
        r = self.db.execute("SELECT nummer,j FROM angebote WHERE id=?", (aid,)).fetchone()
        if not r:
            raise Fehler("Angebot nicht gefunden.")
        return {**json.loads(r[1]), "id": aid, "nummer": r[0]}

    def angebot_speichern(self, a):
        if a.get("id") and self.angebot(a["id"])["nummer"]:
            raise Fehler("Erstellte Angebote können nicht geändert werden. Bitte duplizieren.")
        daten = json.dumps({x: y for x, y in a.items() if x not in ("id", "nummer")})
        bisher = a.get("id") and self.db.execute("SELECT j FROM angebote WHERE id=?",
                                                 (a["id"],)).fetchone()[0]
        with self.db:
            nummer = a.get("id")
            if nummer:
                self.db.execute("UPDATE angebote SET j=? WHERE id=?", (daten, nummer))
                if json.loads(bisher) == json.loads(daten):
                    return nummer
            else:
                nummer = self.db.execute("INSERT INTO angebote(j) VALUES(?)", (daten,)).lastrowid
            self.protokollieren("Entwurf geändert" if a.get("id") else "Entwurf angelegt",
                                "Angebot", f"Entwurf {nummer}", f"Datum {a.get('datum', '')}")
            return nummer

    def angebot_loeschen(self, aid):
        with self.db:
            if self.db.execute("SELECT 1 FROM angebote WHERE id=? AND nummer IS NULL", (aid,)).fetchone():
                self.protokollieren("Entwurf gelöscht", "Angebot", f"Entwurf {aid}")
            self.db.execute("DELETE FROM angebote WHERE id=? AND nummer IS NULL", (aid,))

    def angebotsformat(self):
        return self.einstellung("angebotskreis", {}).get("format", ANGEBOTSFORMAT)

    def naechste_angebotsnummer(self, jahr, kreis=None):
        """Wie bei Rechnungen: höchste vergebene Nummer plus eins, mindestens die Startnummer."""
        kreis = kreis or self.einstellung("angebotskreis", {})
        format = kreis.get("format", ANGEBOTSFORMAT)
        return _folgenummer((n for (n,) in self.db.execute(
            "SELECT nummer FROM angebote WHERE nummer IS NOT NULL")), format, jahr,
            _startnummer(kreis, format, jahr))

    def nummernformate(self):
        """(Format der Rechnungsnummern, Format der Stornonummern)"""
        return (self.einstellung("nummernkreis", {}).get("format", NUMMERNFORMAT),
                self.einstellung("stornokreis", {}).get("format", STORNOFORMAT))

    def naechste_testnummer(self, jahr):
        """Auch nach dem Löschen wird keine Testnummer erneut vergeben."""
        davor = f"TEST-{jahr}-"
        vorhanden = [int(r["nummer"][len(davor):]) for r in self.rechnungen()
                     if r["nummer"] and r["nummer"].startswith(davor)]
        bisher = self.einstellung("testzaehler", {}).get(str(jahr), 0)
        return f"{davor}{max([bisher, *vorhanden]) + 1:04d}"

    def test_verbund(self, rid):
        """Die Testrechnung samt Storno bzw. Original: sie lassen sich nur zusammen löschen."""
        r = self.rechnung(rid)
        if not r["nummer"] or not r.get("test"):
            raise Fehler("Nur festgeschriebene Testrechnungen lassen sich löschen. Echte Rechnungen "
                         "sind aufbewahrungspflichtig und werden storniert.")
        original = (r.get("storno_zu") or {}).get("nummer", r["nummer"])
        return [x for x in self.rechnungen()
                if x["nummer"] == original or (x.get("storno_zu") or {}).get("nummer") == original]

    def test_loeschen(self, rid, bestaetigung, grund):
        betroffen = self.test_verbund(rid)
        nummer, grund = self.rechnung(rid)["nummer"], grund.strip()
        if bestaetigung.strip() != nummer:
            raise Fehler(f"Zur Bestätigung bitte genau {nummer} eintippen.")
        if not grund:
            raise Fehler("Bitte eine Begründung angeben.")
        if any(x["nummer"] and not x.get("test") for x in betroffen):
            raise Fehler("Zu dieser Testrechnung gehört eine echte Rechnung. Nichts wurde gelöscht.")
        ordner = []
        for x in betroffen:
            if x["nummer"]:
                self.pruefe_ordner(x)
                ordner.append(self.ordner_von(x))
        with self.db:
            for x in betroffen:
                self.protokollieren("endgültig entfernt", "Testrechnung" if x["nummer"] else "Rechnung",
                                    x["nummer"] or f"Entwurf {x['id']}", f"Begründung: {grund}")
                self.db.execute("DELETE FROM zahlungen WHERE rechnung_id=?", (x["id"],))
                self.db.execute("DELETE FROM rechnungen WHERE id=?", (x["id"],))
        for pfad in ordner:
            _belegordner_loeschen(pfad)

    def nummernkreise_speichern(self, kreis, storno, angebot=None):
        """storno und angebot: Kreis wie bei Rechnungen, oder nur das Format."""
        angebot = angebot or self.einstellung("angebotskreis", {"format": ANGEBOTSFORMAT})
        storno, angebot = ({"format": x} if isinstance(x, str) else x for x in (storno, angebot))
        formate = (kreis["format"], storno["format"], angebot["format"])
        for format in formate:
            if formate_ueberschneiden(format, TESTFORMAT):
                raise Fehler(f"Das Format {format} könnte Nummern erzeugen, die für Testrechnungen "
                             "reserviert sind (TEST-…).")
        if any(formate_ueberschneiden(a, b) for a, b in itertools.combinations(formate, 2)):
            raise Fehler("Rechnungs-, Storno- und Angebotsnummern könnten gleich werden. Bitte die "
                         "Formate unterscheidbar wählen, zum Beispiel durch ein anderes Kürzel.")
        self.einstellung_speichern("nummernkreis", kreis)
        self.einstellung_speichern("stornokreis", storno)
        self.einstellung_speichern("angebotskreis", angebot)

    def naechste_nummer(self, jahr, kreis=None, storno=False):
        """Höchste vergebene Nummer im Format plus eins, mindestens die eingestellte Startnummer."""
        kreis = kreis or self.einstellung("stornokreis" if storno else "nummernkreis", {})
        format = kreis.get("format", STORNOFORMAT if storno else NUMMERNFORMAT)
        return _folgenummer((n for (n,) in self.db.execute(
            "SELECT nummer FROM rechnungen WHERE nummer IS NOT NULL")), format, jahr,
            _startnummer(kreis, format, jahr))


FANG = 2  # Millimeter, ab denen ein Baustein an einer Kante einrastet


def _kanten(bausteine, i, hoehen):
    """Senkrechte und waagerechte Linien, an denen sich Baustein i ausrichten kann."""
    x, y = [20, 105, 190], []  # Seitenränder und Seitenmitte
    for n, a in enumerate(bausteine):
        if n != i and a["typ"] != "positionen":
            x += [a["x"], a["x"] + a["b"] / 2, a["x"] + a["b"]]
            y += [a["y"], a["y"] + max(hoehen.get(n, 6), 6)]
    return x, y


def _einrasten(wert, anker, ziele):
    """Verschiebt wert so, dass einer seiner Anker auf dem nächstgelegenen Ziel liegt."""
    nah = [(abs(z - wert - o), z - o) for o in anker for z in ziele if abs(z - wert - o) <= FANG]
    return round(min(nah)[1], 1) if nah else round(wert)


def _buendig(wert, anker, ziele):
    return sorted({z for z in ziele for o in anker if abs(wert + o - z) <= 0.5})


def baustein_setzen(bausteine, i, x, y, einrasten=True, hoehen=None):
    """Verschiebt einen Baustein und hält ihn auf der Seite und auf seiner Seite der Positionslinie.
    Liefert die Linien (senkrechte x, waagerechte y), mit denen er nun bündig ist."""
    b, andere, hoehen = bausteine[i], [a for n, a in enumerate(bausteine) if n != i], hoehen or {}
    if b["typ"] == "positionen":
        oberster = max((a["y"] for a in andere), default=0) + 5
        b["y"] = min(max(round(y), oberster, 30), 230)
        return [], []
    ziele_x, ziele_y = _kanten(bausteine, i, hoehen)
    anker_x, anker_y = (0, b["b"] / 2, b["b"]), (0, max(hoehen.get(i, 6), 6))
    x = _einrasten(x, anker_x, ziele_x) if einrasten else round(x)
    y = _einrasten(y, anker_y, ziele_y) if einrasten else round(y)
    linie = next((a["y"] for a in andere if a["typ"] == "positionen"), 230)
    b["x"] = min(max(x, 0), 210 - b["b"])
    b["y"] = min(max(y, 5), linie - 5)
    return _buendig(b["x"], anker_x, ziele_x), _buendig(b["y"], anker_y, ziele_y)


def baustein_hoehe(bausteine, i, hoehe, hoehen, minimum):
    """Ändert die Höhe, nie unter die des Inhalts; die Unterkante rastet ein."""
    b = bausteine[i]
    ziele = _kanten(bausteine, i, hoehen)[1]
    b["h"] = min(max(_einrasten(hoehe, (b["y"],), ziele), round(minimum, 1), 4), 200)
    return [], _buendig(b["y"], (b["h"],), ziele)


def baustein_breite(bausteine, i, breite):
    """Ändert die Breite; der rechte Rand rastet ein. Liefert die Linien wie baustein_setzen."""
    b, ziele = bausteine[i], _kanten(bausteine, i, {})[0]
    b["b"] = min(max(_einrasten(breite, (b["x"],), ziele), 15), 210 - b["x"])
    return _buendig(b["x"], (b["b"],), ziele), []


def vorlagen_auswahl(vorlagen, art="rechnung"):
    """{Anzeigetext: ID} für die Auswahl im Entwurf, die Standardvorlage zuerst. Die ID None
    heißt „jeweils die Standardvorlage“. Ohne eigene Vorlagen dieser Art gilt das bisherige
    Verhalten: Angebote nehmen Rechnungsvorlagen, Stornos die der Originalrechnung."""
    eigene = [v for v in vorlagen if v["art"] == art]
    if art == "angebot" and not eigene:
        art, eigene = "rechnung", [v for v in vorlagen if v["art"] == "rechnung"]
    vorlagen = eigene
    standard = next((v for v in vorlagen if v["standard"]), None)
    ohne = {"rechnung": "Eingebaut (Standardvorlage)", "angebot": "Wie Rechnungen",
            "storno": "Wie Originalrechnung"}[art]
    auswahl = {f"{standard['name']} (Standardvorlage)" if standard else ohne: None}
    for v in vorlagen:
        if v is not standard:
            text, nummer = v["name"], 2
            while text in auswahl:
                text, nummer = f"{v['name']} ({nummer})", nummer + 1
            auswahl[text] = v["id"]
    return auswahl


def nummernmuster(format):
    """Prüft das Format und liefert (davor, Stellen, danach) rund um die laufende Nummer."""
    teile = re.split(r"\{(N+)\}", format)
    rest = "".join(teile[::2]).replace("{JJJJ}", "").replace("{JJ}", "")
    # Die Nummer wird auch Ordner- und Dateiname, deshalb nur unkritische Zeichen
    if len(teile) != 3 or not re.fullmatch(r"[A-Za-z0-9_.-]*", rest) or format.startswith(".") \
            or format.endswith(".") or len(format) > 40:
        raise Fehler("Das Nummernformat braucht genau einmal {N…} für die laufende Nummer. Außerdem "
                     "sind {JJJJ}, {JJ}, Buchstaben, Ziffern, Punkt, Binde- und Unterstrich erlaubt.")
    return teile[0], len(teile[1]), teile[2]


def _zeichenfolge(format):
    """Das Format als Folge aus festen Zeichen, Ziffern (None) und „beliebig viele Ziffern“ ("*")."""
    davor, stellen, danach = nummernmuster(format)

    def fest(teil):
        folge = []
        for stueck in re.split(r"(\{JJJJ\}|\{JJ\})", teil):
            folge += [None] * (len(stueck) - 2) if stueck in ("{JJJJ}", "{JJ}") else list(stueck)
        return folge

    return [*fest(davor), *[None] * stellen, "*", *fest(danach)]


def formate_ueberschneiden(erstes, zweites):
    """Können die beiden Formate jemals dieselbe Nummer erzeugen?"""
    a, b = _zeichenfolge(erstes), _zeichenfolge(zweites)

    def passt(x, y):
        x, y = (None if z == "*" else z for z in (x, y))
        return x == y or (x is None and y.isdigit()) or (y is None and x.isdigit())

    offen, gesehen = [(0, 0)], set()
    while offen:
        i, j = stand = offen.pop()
        if stand in gesehen:
            continue
        gesehen.add(stand)
        if i == len(a) and j == len(b):
            return True
        if i < len(a) and a[i] == "*":
            offen.append((i + 1, j))
        if j < len(b) and b[j] == "*":
            offen.append((i, j + 1))
        if i < len(a) and j < len(b) and passt(a[i], b[j]):
            offen.append((i if a[i] == "*" else i + 1, j if b[j] == "*" else j + 1))
    return False


def _folgenummer(vergeben, format, jahr, start=1):
    """Höchste vergebene Nummer in diesem Format plus eins, mindestens start."""
    davor, stellen, danach = (t.replace("{JJJJ}", f"{jahr:04d}").replace("{JJ}", f"{jahr % 100:02d}")
                              if isinstance(t, str) else t for t in nummernmuster(format))
    muster = re.compile(re.escape(davor) + r"(\d+)" + re.escape(danach))
    hoechste = max((int(m[1]) for n in vergeben if (m := muster.fullmatch(n))), default=0)
    return f"{davor}{max(hoechste + 1, start):0{stellen}d}{danach}"


def _startnummer(kreis, format, jahr):
    """Die eingestellte Startnummer gilt nur in ihrem Jahr; ohne Jahr im Format immer."""
    return kreis.get("start", 1) if "{JJ" not in format or kreis.get("jahr") == jahr else 1


def neue_rechnung(kunde_id=None):
    heute = date.today()
    return {"kunde_id": kunde_id, "datum": f"{heute:%d.%m.%Y}",
            "leistungsdatum": f"{heute:%d.%m.%Y}",
            "faellig": f"{heute + timedelta(days=14):%d.%m.%Y}",
            "notiz": "", "betreff": "", "freitext": "", "positionen": [], "storno_zu": None, "vorlage_id": None}


def neues_angebot(kunde_id=None):
    """Wie eine Rechnung aufgebaut; „faellig“ heißt hier „gültig bis“."""
    a = neue_rechnung(kunde_id)
    a.update(art="angebot", faellig=faellig_am(a["datum"], ANGEBOT_GUELTIG),
             notiz="Wir freuen uns auf Ihren Auftrag.")
    return a


def duplikat(original):
    """Neuer Entwurf mit gleichem Inhalt, neuem Datum und gleicher Frist."""
    if original.get("storno_zu"):
        raise Fehler("Ein Storno kann nicht dupliziert werden.")
    neu = (neues_angebot if original.get("art") == "angebot" else neue_rechnung)(original["kunde_id"])
    for feld in ("betreff", "freitext", "notiz", "vorlage_id"):
        neu[feld] = original.get(feld, neu[feld])
    for feld in ("lohnhinweis", "ohne_anlagen", "waehrung"):  # der Kurs gilt nur für seinen Tag
        if feld in original:
            neu[feld] = original[feld]
    neu["positionen"] = [{k: p[k] for k in ("text", "menge", "preis", "einheit", "satz", "arbeit") if k in p}
                         for p in original["positionen"]]
    if not original["faellig"]:
        neu["faellig"] = ""
    elif (tage := (datum(original["faellig"]) - datum(original["datum"])).days) >= 0:
        neu["faellig"] = faellig_am(neu["datum"], tage)
    return neu


def rechnung_aktionen(rechnung, rechnungen, bezahlt):
    """Was mit dieser Rechnung gerade möglich ist. rechnungen: alle; bezahlt: liegt eine Zahlung vor?"""
    storno = bool(rechnung.get("storno_zu"))
    if not rechnung["nummer"]:
        aktionen = {"oeffnen", "loeschen", "festschreiben"}
    else:
        aktionen = {"oeffnen", "export", "ordner"}
        if rechnung.get("test"):
            aktionen.add("testloeschen")
        elif not storno and rechnung["nummer"] not in stornierte_nummern(rechnungen):
            aktionen.add("bezahlt")
        # auch ein Storno-Entwurf zählt: es gibt je Rechnung nur ein Storno
        if not storno and not any((r.get("storno_zu") or {}).get("nummer") == rechnung["nummer"]
                                  for r in rechnungen):
            aktionen.add("stornieren")
    if not storno:
        aktionen.add("duplizieren")
    if bezahlt:
        aktionen.add("zuruecknehmen")
    return aktionen


def pruefe_storno(storno, rechnungen):
    """Ein Storno muss die Originalrechnung genau aufheben."""
    nummer = storno["storno_zu"]["nummer"]
    original = next((r for r in rechnungen if r["nummer"] == nummer), None)
    if original is None:
        raise Fehler(f"Die stornierte Rechnung {nummer} wurde nicht gefunden.")
    if nummer in stornierte_nummern(rechnungen):
        raise Fehler(f"{nummer} ist bereits storniert.")
    soll = storno_entwurf(original)
    felder = ("kunde_id", "leistungsdatum", "positionen", "kleinunternehmer", "waehrung", "kurs")
    abweichend = any(storno.get(f) != soll.get(f) for f in felder)
    if bool(storno.get("test")) != bool(soll.get("test")) or abweichend:
        raise Fehler(f"Der Storno-Entwurf weicht von {nummer} ab (Kunde, Leistungsdatum oder "
                     "Positionen).\nBitte den Entwurf löschen und erneut „Stornieren“ wählen.")


def storno_entwurf(original):
    """Stornorechnung: gleiche Positionen mit umgekehrter Menge."""
    r = neue_rechnung(original["kunde_id"])
    r["leistungsdatum"] = original["leistungsdatum"]
    r["betreff"] = original.get("betreff", "")
    r["faellig"] = r["datum"]
    r["positionen"] = [{**p, "menge": str(-zahl(p["menge"])).replace(".", ",")}
                       for p in original["positionen"]]
    if original.get("test"):
        r["test"] = True
    r["storno_zu"] = {"nummer": original["nummer"], "datum": original["datum"],
                      "firma": original.get("firma"), "vorlage": original.get("vorlage")}
    r["vorlage_id"] = original.get("vorlage_id")
    if "lohnhinweis" in original:
        r["lohnhinweis"] = original["lohnhinweis"]
    r["kleinunternehmer"] = original["kleinunternehmer"]
    for feld in ("waehrung", "kurs"):  # der Storno hebt in derselben Währung zum selben Kurs auf
        if feld in original:
            r[feld] = original[feld]
    r["notiz"] = f"Storno der Rechnung {original['nummer']} vom {original['datum']}."
    return r
