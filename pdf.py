"""Sichtbare Rechnung als PDF/A-3, gestaltet nach einer Vorlage."""
import base64
import io
import os
from pathlib import Path

from fpdf import FPDF
from fpdf.enums import PDFResourceType, TableBordersLayout
from fpdf.fonts import FontFace
from PIL import Image

from kern import (KU_HINWEIS, LAENDER, RC_HINWEIS, Fehler, berechne, euro, geld, lohnhinweis,
                  steuer_in_euro, telefon, waehrung, waehrungszeichen)

# Schriften, die Windows mitbringt: (normal, fett, kursiv, fett-kursiv)
SCHRIFTEN = {
    "Arial": ("arial", "arialbd", "ariali", "arialbi"),
    "Calibri": ("calibri", "calibrib", "calibrii", "calibriz"),
    "Candara": ("Candara", "Candarab", "Candarai", "Candaraz"),
    "Consolas": ("consola", "consolab", "consolai", "consolaz"),
    "Constantia": ("constan", "constanb", "constani", "constanz"),
    "Corbel": ("corbel", "corbelb", "corbeli", "corbelz"),
    "Courier New": ("cour", "courbd", "couri", "courbi"),
    "Georgia": ("georgia", "georgiab", "georgiai", "georgiaz"),
    "Palatino Linotype": ("pala", "palab", "palai", "palabi"),
    "Segoe UI": ("segoeui", "segoeuib", "segoeuii", "segoeuiz"),
    "Tahoma": ("tahoma", "tahomabd", "tahoma", "tahomabd"),  # ohne eigene Kursive
    "Times New Roman": ("times", "timesbd", "timesi", "timesbi"),
    "Trebuchet MS": ("trebuc", "trebucbd", "trebucit", "trebucbi"),
    "Verdana": ("verdana", "verdanab", "verdanai", "verdanaz")}
AUSRICHTUNGEN = {"links": "L", "mitte": "C", "rechts": "R", "blocksatz": "J"}


def _schriftdateien(name):
    ordner = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    dateien = [ordner / f"{d}.ttf" for d in SCHRIFTEN.get(name, ())]
    return dateien if dateien and all(d.exists() for d in dateien) else []


def vorhandene_schriften():
    return [name for name in SCHRIFTEN if _schriftdateien(name)]


def _rgb(farbe):
    farbe = farbe.lstrip("#")
    return tuple(int(farbe[i:i + 2], 16) for i in (0, 2, 4))


def _stil(standard, fmt):
    """Fett, kursiv, unterstrichen als Kürzel „BIU“; fehlt eine Angabe, gilt der Standard."""
    return "".join(kurz for kurz, feld in (("B", "fett"), ("I", "kursiv"), ("U", "unterstrichen"))
                   if fmt.get(feld, kurz in standard))


def lade_logo(pfad):
    """Liest ein Bild, verkleinert es und liefert PNG als Base64."""
    try:
        bild = Image.open(pfad)
        bild.load()
    except Exception as e:
        raise Fehler(f"Das Logo konnte nicht gelesen werden: {e}")
    transparent = bild.mode in ("RGBA", "LA") or "transparency" in bild.info
    bild = bild.convert("RGBA" if transparent else "RGB")
    bild.thumbnail((1200, 600))
    puffer = io.BytesIO()
    bild.save(puffer, "PNG", optimize=True)
    return base64.b64encode(puffer.getvalue()).decode("ascii")


def fusszeile_automatisch(firma):
    bank = f"IBAN {firma['iban']}" if firma.get("iban") else ""
    if firma.get("bic"):
        bank += f"\nBIC {firma['bic']}"
    erreichbar = [f"{titel} {firma[feld]}" for feld, titel in
                  (("telefon", "Tel."), ("mobil", "Mobil"), ("fax", "Fax")) if firma.get(feld)]
    return [f"{firma.get('name', '')}\n{firma.get('strasse', '')}\n{firma.get('plz', '')} {firma.get('ort', '')}",
            "\n".join([*erreichbar, firma.get("email", "")]), bank]


def platzhalter(text, rechnung, kunde, betrag):
    """Setzt {nummer}, {betrag} usw. ein – im PDF und im XML gleich."""
    for k, wert in (("{nummer}", rechnung["nummer"]), ("{datum}", rechnung["datum"]),
                    ("{faellig}", rechnung["faellig"] or "–"), ("{betrag}", betrag),
                    ("{kunde}", kunde["name"])):
        text = text.replace(k, wert)
    return text.strip()


class _PDF(FPDF):
    def __init__(self, *args, **kwargs):
        self.gedruckt = []  # alle gesetzten Texte, siehe _ergaenzen
        super().__init__(*args, **kwargs)

    def cell(self, *args, **kwargs):
        self.gedruckt.append(str(kwargs.get("text", args[2] if len(args) > 2 else "")))
        return super().cell(*args, **kwargs)

    def multi_cell(self, *args, **kwargs):
        self.gedruckt.append(str(kwargs.get("text", args[2] if len(args) > 2 else "")))
        return super().multi_cell(*args, **kwargs)

    test = False
    familien = {}  # Schriftart -> angemeldete Familie
    fuss_format = {}

    def familie(self, fmt):
        return self.familien.get(fmt.get("schrift"), "Text")

    def header(self):
        if self.test:  # Wasserzeichen unter dem Inhalt, auf jeder Seite
            self.set_text_color(240, 190, 190)
            with self.rotation(45, 105, 148):
                for text, groesse, y in (("TEST", 120, 148), ("keine gültige Rechnung", 34, 168)):
                    self.set_font("Text", "B", groesse)
                    self.text(105 - self.get_string_width(text) / 2, y, text)

    def fuss_schrift(self):
        """Schriftart und -größe der Fußzeile; liefert die Zeilenhöhe."""
        groesse = float(self.fuss_format.get("groesse") or 8)
        self.set_font(self.familie(self.fuss_format), _stil("", self.fuss_format), groesse)
        return groesse * 0.45

    def fuss_text(self, text):
        return text.upper() if self.fuss_format.get("grossbuchstaben") else text

    def footer(self):
        zeile = self.fuss_schrift()
        farbe = self.fuss_format.get("farbe")
        self.set_text_color(*(_rgb(farbe) if farbe else (90, 90, 90)))
        breite = self.epw / len(self.spalten)
        oben = self.h - self.fuss_hoehe
        if self.fuss_linie:
            self.set_draw_color(*self.akzent)
            self.line(self.l_margin, oben - 1.5, self.w - self.r_margin, oben - 1.5)
        ausrichtung = ["L", "C", "R"] if len(self.spalten) > 1 else ["C"]
        gewaehlt = AUSRICHTUNGEN.get(self.fuss_format.get("ausrichtung"))
        for i, text in enumerate(self.spalten):
            self.set_xy(self.l_margin + i * breite, oben)
            self.multi_cell(breite, zeile, self.fuss_text(text), align=gewaehlt or ausrichtung[i])
        self.set_font("Text", "", 8)
        self.set_text_color(90)
        self.set_xy(self.l_margin, self.h - 7)
        self.cell(0, 4, f"Seite {self.page_no()} von {{nb}}", align="R")
        self.set_text_color(0)


def baue_pdf(rechnung, firma, kunde, v, info=None):
    """info (für den Editor): erhält „bausteine“ (die verwendete Anordnung), „hoehen“ (Höhe jedes
    Kastens) und „inhalte“ (Höhe seines Inhalts), jeweils in Millimetern."""
    s = berechne(rechnung, rechnung["kleinunternehmer"])
    ku, storno = rechnung["kleinunternehmer"], bool(rechnung.get("storno_zu"))
    angebot = rechnung.get("art") == "angebot"
    eigene_art = v.get("art") == ("angebot" if angebot else "storno" if storno else "rechnung")
    if angebot and not eigene_art:  # der Schlusstext einer Rechnungsvorlage passt nicht
        v = {**v, "schlusstext": ""}
    pdf = _PDF(enforce_compliance="PDF/A-3B")
    haupt = v["schrift"] if _schriftdateien(v["schrift"]) else "Arial"
    gewaehlt = {f.get("schrift") for f in [*v["stile"].values(), *v.get("bausteine", [])]}
    pdf.familien = {name: f"F{i}" for i, name in enumerate(sorted(n for n in gewaehlt - {haupt, None}
                                                                if _schriftdateien(n)))}
    for name, familie in [(haupt, "Text"), *pdf.familien.items()]:
        for stil, datei in zip(("", "B", "I", "BI"), _schriftdateien(name) or _schriftdateien("Arial")):
            pdf.add_font(familie, stil, datei)

    pdf.akzent = _rgb(v["farbe"])
    pdf.grundfarbe = _rgb(v.get("textfarbe") or "#000000")
    pdf.fuss_format = v["stile"].get("fusszeile", {})
    gr = float(v["schriftgroesse"])
    h = gr * 0.5
    rand = float(v["rand"])
    pdf.set_margins(rand, 12, rand)

    betrag = geld(s["brutto"], waehrung(rechnung))
    standardtitel = "Angebot" if angebot else "Stornorechnung" if storno else "Rechnung"
    # Die Überschrift einer Rechnungsvorlage gilt nicht für Angebot und Storno
    titel = (v["titel"].strip() if not (angebot or storno) or eigene_art else "") or standardtitel

    def ersetze(text):
        return platzhalter(text, rechnung, kunde, betrag)

    # Fußzeile: Höhe vorab bestimmen, damit nichts überlappt
    spalten = [ersetze(t) for t in v["fusszeile"]]
    pdf.spalten = spalten if any(spalten) else fusszeile_automatisch(firma)
    pdf.fuss_linie = v["fusslinie"]
    pdf.test = bool(rechnung.get("test"))
    pdf.add_page()
    hoehe = pdf.fuss_schrift()
    breite = pdf.epw / len(pdf.spalten)
    zeilen = max(len(pdf.multi_cell(breite, hoehe, pdf.fuss_text(t), dry_run=True, output="LINES"))
                 for t in pdf.spalten)
    pdf.fuss_hoehe = zeilen * hoehe + 9
    if pdf.fuss_hoehe > 60:
        raise Fehler("Die Fußzeile ist zu lang (höchstens etwa 14 Zeilen).")
    pdf.set_text_color(*pdf.grundfarbe)
    ueberschrift = (titel.replace("{nummer}", rechnung["nummer"]) if "{nummer}" in titel
                    else f"{titel} {rechnung['nummer']}")
    pdf.set_title(ueberschrift)
    pdf.set_author(firma["name"])
    pdf.set_lang("de-DE")

    def text(inhalt, hoehe=None, stil="", groesse=None, align="L", w=0, x=None, fmt=None, farbe=None):
        """fmt: abweichende Gestaltung eines Bausteins oder Textbereichs; farbe: Vorgabe."""
        fmt = fmt or {}
        groesse, hoehe = groesse or gr, hoehe or h
        if fmt.get("groesse_bereich"):  # Textbereiche wachsen mit ihrer eigenen Größe
            groesse, hoehe = fmt["groesse_bereich"], hoehe * fmt["groesse_bereich"] / gr
        pdf.set_font(pdf.familie(fmt), _stil(stil, fmt), groesse)
        pdf.set_x(pdf.l_margin if x is None else x)
        farbe = _rgb(fmt["farbe"]) if fmt.get("farbe") else farbe
        pdf.set_text_color(*(farbe or pdf.grundfarbe))
        pdf.multi_cell(w, hoehe, inhalt.upper() if fmt.get("grossbuchstaben") else inhalt,
                       align=AUSRICHTUNGEN.get(fmt.get("ausrichtung"), align), new_x="LMARGIN", new_y="NEXT")
        pdf.set_text_color(*pdf.grundfarbe)

    def bereich(name):
        fmt = v["stile"].get(name, {})
        return {**fmt, "groesse_bereich": float(fmt["groesse"])} if fmt.get("groesse") else fmt

    betreff = rechnung.get("betreff", "").strip()
    # Ein eigener Freitext ersetzt die Einleitung der Vorlage
    einleitung = ersetze(rechnung.get("freitext", "").strip() or v["einleitung"])

    bausteine = v.get("bausteine") or standard_bausteine(rechnung, firma, kunde, v)
    if info is not None:
        info.update(bausteine=[dict(b) for b in bausteine], hoehen={}, inhalte={})
    _bausteine(pdf, text, rechnung, firma, kunde, v, ueberschrift, betreff, ersetze, bausteine, info)

    def fliesstext(inhalt):
        text(inhalt, fmt=bereich("text"))

    if einleitung:
        fliesstext(einleitung)
        pdf.ln(5)
    _schluss(pdf, text, bereich, fliesstext, rechnung, firma, v, s, ersetze)
    if not angebot:
        _ergaenzen(pdf, text, rechnung, firma, kunde, gr)
    _unbenutzte_schriften_entfernen(pdf)
    return bytes(pdf.output())


def _unbenutzte_schriften_entfernen(pdf):
    """Angemeldete, aber nie benutzte Schnitte kämen als leere Schriften ins PDF, womit es sich
    nicht mehr zur E-Rechnung verbinden lässt. Die Fußzeile der letzten Seite entsteht erst bei
    der Ausgabe, ihre Schriften bleiben deshalb in jedem Fall."""
    benutzt = {nr for (_, art), nummern in pdf._resource_catalog.resources_per_page.items()
               if art == PDFResourceType.FONT for nr in nummern}
    pdf.fuss_schrift()
    benutzt |= {pdf.current_font.i, pdf.fonts["text"].i}
    for schluessel in [s for s, schrift in pdf.fonts.items() if schrift.i not in benutzt]:
        del pdf.fonts[schluessel]


def _ergaenzen(pdf, text, rechnung, firma, kunde, gr):
    """Alles, was im XML steht, muss auch im PDF lesbar sein. Was Vorlage, eigene Fußzeile
    oder gelöschte Texte weglassen, steht deshalb am Ende der Rechnung."""
    def dicht(wert):
        return "".join(str(wert).split()).casefold()

    gedruckt = "\0".join(dicht(t) for t in [*pdf.gedruckt, *pdf.spalten])

    def fehlt(*werte):
        return any(dicht(w) not in gedruckt for w in werte)

    def angaben(*paare):
        return " · ".join(f"{name}: {wert}" for name, wert in paare if wert and fehlt(wert))

    def wert(daten, feld):  # die Vorschau eines Entwurfs kennt noch nicht alle Angaben
        return daten.get(feld, "").strip()

    zeilen = []
    name, strasse = wert(firma, "name"), wert(firma, "strasse")
    ort = f"{wert(firma, 'plz')} {wert(firma, 'ort')}".strip()
    if fehlt(name, strasse, ort):
        zeilen.append(f"Rechnungssteller: {name}, {strasse}, {ort}")
    zeilen.append(angaben(("Ansprechperson", wert(firma, "kontakt")), ("Telefon", telefon(firma)),
                          ("E-Mail", wert(firma, "email"))))
    zeilen.append(angaben(("IBAN", wert(firma, "iban")), ("BIC", wert(firma, "bic")),
                          ("Kontoinhaber", wert(firma, "kontoinhaber"))))
    zeilen.append(angaben(("Ihre E-Mail", wert(kunde, "email"))))
    storno = rechnung.get("storno_zu")
    if storno and fehlt(storno["nummer"], storno["datum"]):
        zeilen.append(f"Stornierte Rechnung: {storno['nummer']} vom {storno['datum']}")
    bezug = rechnung.get("angebot")
    if bezug and fehlt(bezug["nummer"], bezug["datum"]):
        zeilen.append(f"Angebot: {bezug['nummer']} vom {bezug['datum']}")
    zeilen = [z for z in zeilen if z]
    if zeilen:
        pdf.ln(4)
        text("\n".join(zeilen), 3.8, groesse=gr - 2)


def _logomasse(logo):
    bild = io.BytesIO(base64.b64decode(logo))
    return bild, Image.open(bild).size


def _zh(mindestens, groesse):
    """Zeilenhöhe: die bisherige, bei großer Schrift entsprechend mehr."""
    return max(mindestens, groesse * 0.42)


def standard_bausteine(rechnung, firma, kunde, v):
    """Anordnung, solange in der Vorlage nichts verschoben wurde. Sie wächst mit dem Inhalt
    der jeweiligen Rechnung."""
    gr, rand = float(v["schriftgroesse"]), float(v["rand"])
    logo = v["logo"] or firma.get("logo", "")  # Vorlagenlogo geht vor Firmenlogo
    liste = []

    def baustein(typ, x, y, b, **mehr):
        liste.append({"typ": typ, "x": x, "y": y, "b": b, **mehr})

    def logo_setzen(y, breit, hoch):
        _, (px, py) = _logomasse(logo)
        w = min(float(v["logo_breite"]), breit)
        hoehe = w * py / px
        if hoehe > hoch:
            hoehe, w = hoch, hoch * px / py
        x = {"links": rand, "mitte": (210 - w) / 2, "rechts": 210 - rand - w}[v["logo_position"]]
        baustein("logo", x, y, w, h=hoehe, ausrichtung=v["logo_position"])
        return y + hoehe

    kopf_ende = logo_setzen(12, 210 - 2 * rand, 32) if logo else 12
    rechts = v["kopf_ausrichtung"] == "rechts"
    kopf_x, ausrichtung = (210 - rand - 90, "rechts") if rechts else (rand, "links")
    if v["kopf_adresse"]:
        gleiche_seite = bool(logo) and v["logo_position"] in (v["kopf_ausrichtung"], "mitte")
        y = kopf_ende + 2 if gleiche_seite else 12
        baustein("kopf", kopf_x, y, 90, ausrichtung=ausrichtung)
        kopf_ende = max(kopf_ende, y + 6 + gr + (gr * 0.5 if v["unterzeile"].strip() else 0))
    if v["leistungen"].strip():
        baustein("leistungen", kopf_x, kopf_ende + 8, 90, ausrichtung=ausrichtung)
        kopf_ende += 8 + 3.6 * len(v["leistungen"].strip().splitlines())
    oben = max(45, kopf_ende + 4)
    if v["absenderzeile"]:
        baustein("absender", rand, oben, 85)
    anschrift = oben + (6 if v["absenderzeile"] else 2)
    baustein("anschrift", rand, anschrift, 80)
    ende = anschrift + 3 * gr * 0.5
    hoehe = len(_angaben(rechnung, firma, kunde)) * gr * 0.5
    if v["angaben_position"] == "rechts":
        breit = 85 if gr > 11 else 70
        baustein("angaben", 210 - rand - breit, oben, breit)
        titel_y = max(ende, oben + hoehe) + 10
        baustein("titel", rand, titel_y, 210 - 2 * rand)
        beginn = titel_y + 11
    else:
        titel_y = ende + 10
        baustein("titel", rand, titel_y, 210 - 2 * rand)
        ab = titel_y + 8 + (gr * 0.5 + 4 if rechnung.get("betreff", "").strip() else 0)
        baustein("angaben", rand, ab, 112)
        beginn = ab + hoehe + 5
    liste.append({"typ": "positionen", "y": beginn})
    return liste


def _bausteine(pdf, text, rechnung, firma, kunde, v, ueberschrift, betreff, ersetze, bausteine, info):
    """Setzt die Bausteine an ihre Stelle und stellt den Cursor auf den Beginn der Positionen."""
    vorlagengroesse = float(v["schriftgroesse"])
    # Nur bei neuen Größen rücken Bausteine nach unten; bisherige Vorlagen bleiben, wie sie sind
    # Kommt ein Bezug (Storno, Angebot) dazu, braucht er eventuell Platz
    ausweichen = (vorlagengroesse > 11 or bool(rechnung.get("storno_zu") or rechnung.get("angebot"))
                  or any(b.get("groesse") or b.get("schrift") for b in bausteine))
    land = kunde.get("land") or "DE"
    ausland = "" if land == "DE" else f"\n{LAENDER.get(land, land)}"
    logo = v["logo"] or firma.get("logo", "")

    def zeichne(b, y):
        """Zeichnet den Inhalt ab der Höhe y; der Cursor steht danach darunter."""
        typ, x, breite = b["typ"], b["x"], b["b"]
        eigene = float(b["groesse"]) if b.get("groesse") else None
        gr = eigene or vorlagengroesse
        h, klein = gr * 0.5, eigene or max(6, gr - 3)

        def zeile(inhalt, hoehe=None, stil="", groesse=None, farbe=None):
            text(inhalt, hoehe or h, stil, groesse or gr, "L", breite, x, fmt=b, farbe=farbe)

        pdf.set_y(y)
        if typ == "kopf":
            zeile(firma["name"], _zh(6, gr + 3), "B", gr + 4, pdf.akzent)
            if v["unterzeile"].strip():
                zeile(v["unterzeile"].strip(), groesse=max(6, gr - 1))
            zeile(f"{firma['strasse']}\n{firma['plz']} {firma['ort']}")
        elif typ == "leistungen":
            zeile(v["leistungen"].strip() or " ", _zh(3.6, klein), groesse=klein)
        elif typ == "kontakt":
            zeile("\n".join(f"{name}: {firma[feld]}" for feld, name in (
                ("telefon", "Tel."), ("mobil", "Mobil"), ("fax", "Fax"), ("email", "E-Mail"))
                if firma.get(feld)) or " ", _zh(3.6, klein), groesse=klein)
        elif typ == "absender":
            zeile(f"{firma['name']} · {firma['strasse']} · {firma['plz']} {firma['ort']}",
                  _zh(4, eigene or 7), groesse=eigene or 7)
        elif typ == "anschrift":
            zeile(f"{kunde['name']}\n{kunde['strasse']}\n{kunde['plz']} {kunde['ort']}{ausland}")
        elif typ == "angaben":
            titelspalte = min(32, breite * 3 / 7)
            _angabenblock(pdf, _angaben(rechnung, firma, kunde), gr, x, titelspalte, breite - titelspalte, b)
        elif typ == "titel":
            zeile(ueberschrift, _zh(8, gr + 5), "B", gr + 5, pdf.akzent)
            if betreff:
                pdf.ln(2)
                zeile(betreff, stil="B")
        elif typ == "text":
            zeile(ersetze(b.get("text", "")) or " ", h)

    pdf.set_auto_page_break(False)  # Bausteine stehen fest auf der ersten Seite
    beginn, tiefste = 110, 0
    gesetzt = []  # (links, rechts, Unterkante)
    reihenfolge = enumerate(bausteine)
    if ausweichen:  # von oben nach unten, damit jeder unter die schon gesetzten passt
        reihenfolge = sorted(reihenfolge, key=lambda paar: paar[1]["y"])
    for nr, b in reihenfolge:
        if b["typ"] == "positionen":
            beginn = b["y"]
            continue
        x, y, breite = b["x"], b["y"], b["b"]
        if ausweichen:
            y = max([y, *(unten + 1 for links, rechts, unten in gesetzt
                          if x < rechts - 0.5 and links < x + breite - 0.5)])
        if b["typ"] == "logo":
            inhalt = hoehe = b.get("h", 25)
            if logo:  # in den Kasten einpassen
                bild, (px, py) = _logomasse(logo)
                w, hi = breite, breite * py / px
                if hi > hoehe:
                    w, hi = hoehe * px / py, hoehe
                frei = breite - w
                versatz = {"rechts": frei, "mitte": frei / 2}.get(b.get("ausrichtung"), 0)
                pdf.image(bild, x=x + versatz, y=y, w=w, h=hi)
        else:
            versatz = 0
            if b.get("h", 0) and b.get("senkrecht") in ("mitte", "unten"):
                with pdf.offset_rendering():  # nur messen, danach wird alles zurückgenommen
                    zeichne(b, y)
                    frei = max(b["h"] - (pdf.get_y() - y), 0)
                versatz = frei if b["senkrecht"] == "unten" else frei / 2
            zeichne(b, y + versatz)
            inhalt = pdf.get_y() - y - versatz
            hoehe = max(b.get("h", 0), inhalt)
        if info is not None:
            info["hoehen"][nr], info["inhalte"][nr] = hoehe, inhalt
        gesetzt.append((x, x + breite, y + hoehe))
        tiefste = max(tiefste, y + hoehe)
    pdf.set_auto_page_break(True, pdf.fuss_hoehe + 5)
    # nie über oder direkt an einen Baustein schreiben
    abstand = 3 if rechnung.get("freitext", "").strip() or v["einleitung"] else 5
    pdf.set_y(max(beginn, tiefste + abstand))


def _angaben(rechnung, firma, kunde):
    storno, angebot = bool(rechnung.get("storno_zu")), rechnung.get("art") == "angebot"
    angaben = [("Nummer", rechnung["nummer"]), ("Datum", rechnung["datum"])]
    if storno:
        angaben += [("Storno zu", rechnung["storno_zu"]["nummer"]),
                    ("Rechnung vom", rechnung["storno_zu"]["datum"])]
    elif rechnung.get("angebot"):
        angaben += [("Angebot", rechnung["angebot"]["nummer"]),
                    ("Angebot vom", rechnung["angebot"]["datum"])]
    if angebot:
        angaben.append(("Gültig bis", rechnung["faellig"]))
    else:
        angaben.append(("Leistungsdatum", rechnung["leistungsdatum"]))
        if not storno and rechnung["faellig"]:
            angaben.append(("Fällig am", rechnung["faellig"]))
    if kunde.get("referenz"):
        angaben.append(("Ihre Referenz", kunde["referenz"]))
    if kunde.get("ustid"):
        angaben.append(("Ihre USt-IdNr.", kunde["ustid"]))
    # Pflichtangabe, unabhängig von der Fußzeile
    if firma.get("ustid", "").strip():
        angaben.append(("Unsere USt-IdNr.", firma["ustid"]))
    elif firma.get("steuernr", "").strip():
        angaben.append(("Steuernummer", firma["steuernr"]))
    if firma.get("kontakt", "").strip():
        angaben.append(("Kontakt", firma["kontakt"]))
    return angaben


def _angabenblock(pdf, angaben, gr, x, w_titel, w_wert, fmt):
    h = gr * 0.5
    familie, stil = pdf.familie(fmt), _stil("", fmt)
    gross = str.upper if fmt.get("grossbuchstaben") else str
    pdf.set_font(familie, stil, gr - 1)
    noetig = max(pdf.get_string_width(gross(name)) for name, _ in angaben) + 2
    if noetig > w_titel:  # große Schrift: die Beschriftungen brauchen mehr Platz
        w_titel, w_wert = noetig, max(w_titel + w_wert - noetig, 20)
    if fmt.get("farbe"):
        pdf.set_text_color(*_rgb(fmt["farbe"]))
    for name, wert in angaben:
        pdf.set_font(familie, stil, gr - 1)
        zeile_y = pdf.get_y()
        pdf.set_xy(x, zeile_y)
        pdf.cell(w_titel, h, gross(name))
        pdf.set_xy(x + w_titel, zeile_y)
        pdf.multi_cell(w_wert, h, gross(wert), align=AUSRICHTUNGEN.get(fmt.get("ausrichtung"), "L"),
                       new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(*pdf.grundfarbe)


def _tabellenzeile(nr, p, code):
    einzel = (f"{p['preis_d']:f}".replace(".", ",") + " " + waehrungszeichen(code)
              if -p["preis_d"].as_tuple().exponent > 2 else geld(p["preis_d"], code))
    return {"Pos": str(nr), "Beschreibung": p["text"],
            "Menge": f"{p['menge_d']:f}".replace(".", ",") + f" {p['einheit']}",
            "Einzelpreis": einzel, "USt": f"{p['satz_d']:f} %", "Netto": geld(p["netto"], code)}


def _schluss(pdf, text, bereich, fliesstext, rechnung, firma, v, s, ersetze):
    """Positionstabelle, Summen und Schlusstexte."""
    gr = float(v["schriftgroesse"])
    ku, storno = rechnung["kleinunternehmer"], bool(rechnung.get("storno_zu"))
    code = waehrung(rechnung)
    angebot, betrag = rechnung.get("art") == "angebot", geld(s["brutto"], code)
    kopf, inhalt = v["stile"].get("tabellenkopf", {}), v["stile"].get("positionen", {})
    kopf_gr = float(kopf.get("groesse") or gr - 1)
    inhalt_gr = float(inhalt.get("groesse") or gr - 1)
    eigene = kopf.get("groesse") or inhalt.get("groesse")
    h = max(kopf_gr, inhalt_gr) * 0.5 + 0.5 if eigene else gr * 0.5
    # Positionen
    spalte = [("Pos", 10, "LEFT"), ("Beschreibung", 0, "LEFT"), ("Menge", 24, "RIGHT"),
              ("Einzelpreis", 28, "RIGHT"), ("USt", 14, "RIGHT"), ("Netto", 28, "RIGHT")]
    if ku:
        spalte = [c for c in spalte if c[0] != "USt"]
    if not v["spalte_pos"]:
        spalte = [c for c in spalte if c[0] != "Pos"]
    zeilen = [_tabellenzeile(nr, p, code) for nr, p in enumerate(s["positionen"], 1)]
    def gross(wert, fmt):
        return wert.upper() if fmt.get("grossbuchstaben") else wert

    # große oder andere Schrift: jede Zahlenspalte so breit wie ihr längster Eintrag
    if max(kopf_gr, inhalt_gr) > 10 or kopf.get("schrift") or inhalt.get("schrift"):
        def noetig(name):
            pdf.set_font(pdf.familie(kopf), _stil("B", kopf), kopf_gr)
            breite = pdf.get_string_width(gross(name, kopf))
            pdf.set_font(pdf.familie(inhalt), _stil("B", inhalt), inhalt_gr)  # mit Reserve
            return max([breite, *(pdf.get_string_width(gross(z[name], inhalt)) for z in zeilen)]) + 3

        spalte = [(name, breit and max(noetig(name), min(breit, 14)), aus) for name, breit, aus in spalte]
    rest = pdf.epw - sum(c[1] for c in spalte)
    breiten = [c[1] or rest for c in spalte]
    gestreift = v["tabellenstil"] == "gestreift"
    rahmen = {"gestreift": TableBordersLayout.NONE, "ohne Linien": TableBordersLayout.NONE}.get(
        v["tabellenstil"], TableBordersLayout.HORIZONTAL_LINES)
    hell = tuple(int(255 - (255 - c) * 0.08) for c in pdf.akzent)
    pdf.set_draw_color(*pdf.akzent)
    pdf.set_font(pdf.familie(inhalt), _stil("", inhalt), inhalt_gr)
    pdf.set_text_color(*(_rgb(inhalt["farbe"]) if inhalt.get("farbe") else pdf.grundfarbe))
    kopfstil = FontFace(family=pdf.familie(kopf), emphasis=_stil("B", kopf), size_pt=kopf_gr,
                        color=_rgb(kopf["farbe"]) if kopf.get("farbe") else pdf.akzent)
    with pdf.table(col_widths=breiten, text_align=[c[2] for c in spalte], width=pdf.epw,
                   headings_style=kopfstil, borders_layout=rahmen,
                   cell_fill_color=hell if gestreift else None,
                   cell_fill_mode="ROWS" if gestreift else "NONE", line_height=h + 0.5, v_align="TOP") as tab:
        tab.row([gross(c[0], kopf) for c in spalte])
        for werte in zeilen:
            tab.row([gross(werte[c[0]], inhalt) for c in spalte])
    pdf.set_text_color(*pdf.grundfarbe)

    h = gr * 0.5
    pdf.ln(4)
    if pdf.will_page_break(h * (len(s["gruppen"]) + 4) + 4):
        pdf.add_page()

    def summe(inhalt):
        text(inhalt, align="R", fmt=bereich("summen"))

    summe(f"Nettobetrag: {geld(s['netto'], code)}")
    if not ku:
        for g in s["gruppen"]:
            summe(f"USt {g['satz']} % auf {geld(g['basis'], code)}: {geld(g['steuer'], code)}")
        if len(s["gruppen"]) > 1:
            summe(f"USt gesamt: {geld(s['steuer'], code)}")
    text(f"Gesamtbetrag: {betrag}", 7, "B", gr + 2, "R", fmt=bereich("gesamt"))
    try:
        in_euro = None if angebot else steuer_in_euro(rechnung, s["steuer"])
    except Fehler:  # in der Vorschau, solange der Kurs noch fehlt
        in_euro = None
    if in_euro is not None:
        summe(f"USt in Euro: {euro(in_euro)} (Kurs: 1 EUR = {rechnung['kurs']} {code})")
    pdf.ln(5)
    if hinweis := lohnhinweis(rechnung, v):
        fliesstext(hinweis)
        pdf.ln(3)
    if ku:
        fliesstext(KU_HINWEIS + ".")
    elif any(g["satz"] == 0 for g in s["gruppen"]):
        fliesstext(RC_HINWEIS + ".")
    if angebot:
        fliesstext(f"Dieses Angebot ist gültig bis {rechnung['faellig']}.")
    elif storno:
        fliesstext("Stornorechnung: Der Betrag wird gutgeschrieben bzw. verrechnet.")
    else:
        bis = f" bis {rechnung['faellig']}" if rechnung["faellig"] else ""
        fliesstext(f"Zahlbar ohne Abzug{bis} auf IBAN {firma['iban']}.")
    for absatz in (rechnung["notiz"].strip(), ersetze(v["schlusstext"])):
        if absatz:
            pdf.ln(3)
            fliesstext(absatz)
