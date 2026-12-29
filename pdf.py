"""Sichtbare Rechnung als PDF/A-3, gestaltet nach einer Vorlage."""
import base64
import io
import os
from pathlib import Path

from fpdf import FPDF
from fpdf.enums import TableBordersLayout
from fpdf.fonts import FontFace
from PIL import Image

from kern import KU_HINWEIS, LAENDER, RC_HINWEIS, Fehler, berechne, euro, lohnhinweis, telefon

SCHRIFTEN = {"Arial": ("arial.ttf", "arialbd.ttf"), "Calibri": ("calibri.ttf", "calibrib.ttf"),
             "Segoe UI": ("segoeui.ttf", "segoeuib.ttf"), "Verdana": ("verdana.ttf", "verdanab.ttf"),
             "Georgia": ("georgia.ttf", "georgiab.ttf"),
             "Times New Roman": ("times.ttf", "timesbd.ttf")}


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

    def header(self):
        if self.test:  # Wasserzeichen unter dem Inhalt, auf jeder Seite
            self.set_text_color(240, 190, 190)
            with self.rotation(45, 105, 148):
                for text, groesse, y in (("TEST", 120, 148), ("keine gültige Rechnung", 34, 168)):
                    self.set_font("Text", "B", groesse)
                    self.text(105 - self.get_string_width(text) / 2, y, text)

    def footer(self):
        self.set_font("Text", "", 8)
        self.set_text_color(90)
        breite = self.epw / len(self.spalten)
        oben = self.h - self.fuss_hoehe
        if self.fuss_linie:
            self.set_draw_color(*self.akzent)
            self.line(self.l_margin, oben - 1.5, self.w - self.r_margin, oben - 1.5)
        ausrichtung = ["L", "C", "R"] if len(self.spalten) > 1 else ["C"]
        for i, text in enumerate(self.spalten):
            self.set_xy(self.l_margin + i * breite, oben)
            self.multi_cell(breite, 3.6, text, align=ausrichtung[i])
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
    ordner = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    normal, fett = SCHRIFTEN.get(v["schrift"], SCHRIFTEN["Arial"])
    if not ((ordner / normal).exists() and (ordner / fett).exists()):
        normal, fett = SCHRIFTEN["Arial"]
    pdf.add_font("Text", "", ordner / normal)
    pdf.add_font("Text", "B", ordner / fett)

    farbe = v["farbe"].lstrip("#")
    pdf.akzent = tuple(int(farbe[i:i + 2], 16) for i in (0, 2, 4))
    gr = float(v["schriftgroesse"])
    h = gr * 0.5
    rand = float(v["rand"])
    pdf.set_margins(rand, 12, rand)

    betrag = euro(s["brutto"])
    standardtitel = "Angebot" if angebot else "Stornorechnung" if storno else "Rechnung"
    # Die Überschrift einer Rechnungsvorlage gilt nicht für Angebot und Storno
    titel = (v["titel"].strip() if not (angebot or storno) or eigene_art else "") or standardtitel

    def ersetze(text):
        return platzhalter(text, rechnung, kunde, betrag)

    klassisch = v.get("stil") == "klassisch"
    # Fußzeile: Höhe vorab bestimmen, damit nichts überlappt
    spalten = [ersetze(t) for t in v["fusszeile"]]
    if any(spalten):
        pdf.spalten = spalten
    else:
        pdf.spalten = fusszeile_bank(firma) if klassisch else fusszeile_automatisch(firma)
    pdf.fuss_linie = v["fusslinie"]
    pdf.test = bool(rechnung.get("test"))
    pdf.add_page()
    pdf.set_font("Text", "", 8)
    breite = pdf.epw / len(pdf.spalten)
    zeilen = max(len(pdf.multi_cell(breite, 3.6, t, dry_run=True, output="LINES")) for t in pdf.spalten)
    pdf.fuss_hoehe = zeilen * 3.6 + 9
    if pdf.fuss_hoehe > 60:
        raise Fehler("Die Fußzeile ist zu lang (höchstens etwa 14 Zeilen).")
    pdf.set_title(f"{titel} {rechnung['nummer']}")
    pdf.set_author(firma["name"])
    pdf.set_lang("de-DE")

    def text(inhalt, hoehe=None, stil="", groesse=None, align="L", w=0, x=None):
        pdf.set_font("Text", stil, groesse or gr)
        pdf.set_x(pdf.l_margin if x is None else x)
        pdf.multi_cell(w, hoehe or h, inhalt, align=align, new_x="LMARGIN", new_y="NEXT")

    betreff = rechnung.get("betreff", "").strip()
    # Ein eigener Freitext ersetzt die Einleitung der Vorlage
    einleitung = ersetze(rechnung.get("freitext", "").strip() or v["einleitung"])

    bausteine = v.get("bausteine") or standard_bausteine(rechnung, firma, kunde, v)
    if info is not None:
        info.update(bausteine=[dict(b) for b in bausteine], hoehen={}, inhalte={})
    _bausteine(pdf, text, rechnung, firma, kunde, v, titel, betreff, ersetze, bausteine,
               any(spalten), info)

    if klassisch:
        _fluss_klassisch(pdf, text, rechnung, v, s, betreff, einleitung, ersetze(v["schlusstext"]))
    else:
        if einleitung:
            text(einleitung)
            pdf.ln(5)
        _schluss(pdf, text, rechnung, firma, v, s, ersetze)
    if not angebot:
        _ergaenzen(pdf, text, rechnung, firma, kunde, gr)
    return bytes(pdf.output())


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
    """Anordnung, solange in der Vorlage nichts verschoben wurde. Sie richtet sich nach dem
    Aussehen (modern oder klassisch) und wächst mit dem Inhalt der jeweiligen Rechnung."""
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

    if v.get("stil") == "klassisch":
        h, rechts_x = gr * 0.45, 210 - rand - 80
        y = logo_setzen(18, 80, 24) + 2 if logo else 18
        if v["kopf_adresse"]:
            baustein("kopf", rechts_x, y, 80, ausrichtung="rechts")
            y += h + (h if v["unterzeile"].strip() else 0)
        if v["leistungen"].strip():
            baustein("leistungen", rechts_x, y + 4, 80, ausrichtung="rechts")
            y += 4 + 3.6 * len(v["leistungen"].strip().splitlines())
        zeilen = sum(1 for f in ("telefon", "mobil", "fax", "email") if firma.get(f))
        if zeilen:
            baustein("kontakt", rechts_x, y + 4, 80, ausrichtung="rechts")
            y += 4 + 3.6 * zeilen
        adresse = 52
        if v["absenderzeile"]:
            baustein("absender", rand, adresse, 85)
            adresse += 7.6
        baustein("anschrift", rand, adresse + 3, 85)
        ab = max(adresse + 3 + 4 * (h + 0.5), y) + 6
        baustein("angaben", rechts_x, ab, 80, ausrichtung="rechts")
        bezug = bool(rechnung.get("storno_zu") or rechnung.get("angebot"))
        anzahl = (1 + bezug + bool(kunde.get("referenz")) + bool(kunde.get("ustid"))
                  + any(t.strip() for t in v["fusszeile"]))  # dann steht die Steuerangabe hier
        ab += h + 3.8 * anzahl + 2
        baustein("titel", rand, ab, 210 - 2 * rand, ausrichtung="mitte")
        liste.append({"typ": "positionen", "y": ab + h + 2 + 10})
        return liste

    kopf_ende = logo_setzen(12, 210 - 2 * rand, 32) if logo else 12
    if v["kopf_adresse"]:
        rechts = v["kopf_ausrichtung"] == "rechts"
        gleiche_seite = bool(logo) and v["logo_position"] in (v["kopf_ausrichtung"], "mitte")
        y = kopf_ende + 2 if gleiche_seite else 12
        baustein("kopf", 210 - rand - 90 if rechts else rand, y, 90,
                 ausrichtung="rechts" if rechts else "links")
        kopf_ende = max(kopf_ende, y + 6 + gr)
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


def _bausteine(pdf, text, rechnung, firma, kunde, v, titel, betreff, ersetze, bausteine,
               eigene_fusszeile, info):
    """Setzt die Bausteine an ihre Stelle und stellt den Cursor auf den Beginn der Positionen."""
    vorlagengroesse = float(v["schriftgroesse"])
    klassisch = v.get("stil") == "klassisch"
    # Nur bei neuen Größen rücken Bausteine nach unten; bisherige Vorlagen bleiben, wie sie sind
    # Kommt ein Bezug (Storno, Angebot) dazu, braucht er eventuell Platz
    ausweichen = (vorlagengroesse > 11 or bool(rechnung.get("storno_zu") or rechnung.get("angebot"))
                  or any(b.get("groesse") for b in bausteine))
    land = kunde.get("land") or "DE"
    ausland = "" if land == "DE" else f"\n{LAENDER.get(land, land)}"
    logo = v["logo"] or firma.get("logo", "")

    def zeichne(b, y):
        """Zeichnet den Inhalt ab der Höhe y; der Cursor steht danach darunter."""
        typ, x, breite = b["typ"], b["x"], b["b"]
        seite = {"rechts": "R", "mitte": "C"}.get(b.get("ausrichtung"), "L")

        eigene = float(b["groesse"]) if b.get("groesse") else None
        gr = eigene or vorlagengroesse
        h, klein = gr * (0.45 if klassisch else 0.5), eigene or max(6, gr - 3)

        def zeile(inhalt, hoehe=None, stil="", groesse=None):
            text(inhalt, hoehe or h, stil, groesse or gr, seite, breite, x)

        pdf.set_y(y)
        if typ == "kopf" and klassisch:
            pdf.set_text_color(*pdf.akzent)
            pdf.set_char_spacing(1.5)
            zeile(firma["name"].upper(), h, "B")
            pdf.set_char_spacing(0)
            if v["unterzeile"].strip():
                zeile(v["unterzeile"].strip(), h, groesse=gr - 2)
            pdf.set_text_color(0)
        elif typ == "kopf":
            pdf.set_text_color(*pdf.akzent)
            zeile(firma["name"], _zh(6, gr + 3), "B", gr + 4)
            pdf.set_text_color(0)
            zeile(f"{firma['strasse']}\n{firma['plz']} {firma['ort']}")
        elif typ == "leistungen":
            zeile(v["leistungen"].strip() or " ", _zh(3.6, klein), groesse=klein)
        elif typ == "kontakt":
            zeile("\n".join(f"{name}: {firma[feld]}" for feld, name in (
                ("telefon", "Tel."), ("mobil", "Mobil"), ("fax", "Fax"), ("email", "E-Mail"))
                if firma.get(feld)) or " ", _zh(3.6, klein), groesse=klein)
        elif typ == "absender" and klassisch:
            zeile(f"{firma['name']} {v['unterzeile']}".strip(), _zh(3.8, gr - 2), groesse=gr - 2)
            zeile(f"{firma['strasse']}  {firma['plz']} {firma['ort']}", _zh(3.8, klein), "U", klein)
        elif typ == "absender":
            zeile(f"{firma['name']} · {firma['strasse']} · {firma['plz']} {firma['ort']}",
                  _zh(4, eigene or 7), groesse=eigene or 7)
        elif typ == "anschrift" and klassisch:
            zeile(f"{kunde['name']}\n{kunde['strasse']}\n\n{kunde['plz']} {kunde['ort']}{ausland}",
                  h + 0.5, "B", gr + 1)
        elif typ == "anschrift":
            zeile(f"{kunde['name']}\n{kunde['strasse']}\n{kunde['plz']} {kunde['ort']}{ausland}")
        elif typ == "angaben" and klassisch:
            zeile(f"{firma['ort']}, {rechnung['datum']}".lstrip(", "), h, "B")
            angaben = [f"Gültig bis: {rechnung['faellig']}" if rechnung.get("art") == "angebot"
                       else f"Leistungsdatum: {rechnung['leistungsdatum']}"]
            if rechnung.get("storno_zu"):
                original = rechnung["storno_zu"]
                angaben.insert(0, f"Storno zu {original['nummer']} vom {original['datum']}")
            elif bezug := rechnung.get("angebot"):
                angaben.insert(0, f"Angebot {bezug['nummer']} vom {bezug['datum']}")
            if kunde.get("referenz"):
                angaben.append(f"Ihre Referenz: {kunde['referenz']}")
            if kunde.get("ustid"):
                angaben.append(f"Ihre USt-IdNr.: {kunde['ustid']}")
            if eigene_fusszeile:  # sonst steht die Steuerangabe in der Fußzeile
                angaben.append(steuerangabe(firma))
            zeile("\n".join(angaben), _zh(3.8, klein), groesse=klein)
        elif typ == "angaben":
            titelspalte = min(32, breite * 3 / 7)
            _angabenblock(pdf, _angaben(rechnung, firma, kunde), gr, x, titelspalte, breite - titelspalte)
        elif typ == "titel" and klassisch:
            zeile(f"{titel} Nr. {rechnung['nummer']}", h + 2, "B", gr + 1)
            pdf.ln(3)
            pdf.set_draw_color(*pdf.akzent)
            pdf.line(x, pdf.get_y(), x + breite, pdf.get_y())
        elif typ == "titel":
            pdf.set_text_color(*pdf.akzent)
            zeile(f"{titel} {rechnung['nummer']}", _zh(8, gr + 5), "B", gr + 5)
            pdf.set_text_color(0)
            if betreff:
                pdf.ln(2)
                zeile(betreff, stil="B")
        elif typ == "text":
            zeile(ersetze(b.get("text", "")) or " ", h, "B" if b.get("fett") else "")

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
    abstand = 4 if klassisch else 3 if rechnung.get("freitext", "").strip() or v["einleitung"] else 5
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


def _angabenblock(pdf, angaben, gr, x, w_titel, w_wert):
    h = gr * 0.5
    pdf.set_font("Text", "", gr - 1)
    noetig = max(pdf.get_string_width(name) for name, _ in angaben) + 2
    if noetig > w_titel:  # große Schrift: die Beschriftungen brauchen mehr Platz
        w_titel, w_wert = noetig, max(w_titel + w_wert - noetig, 20)
    for name, wert in angaben:
        pdf.set_font("Text", "", gr - 1)
        zeile_y = pdf.get_y()
        pdf.set_xy(x, zeile_y)
        pdf.cell(w_titel, h, name)
        pdf.set_xy(x + w_titel, zeile_y)
        pdf.multi_cell(w_wert, h, wert, new_x="LMARGIN", new_y="NEXT")


def _tabellenzeile(nr, p):
    einzel = (f"{p['preis_d']:f}".replace(".", ",") + " €"
              if -p["preis_d"].as_tuple().exponent > 2 else euro(p["preis_d"]))
    return {"Pos": str(nr), "Beschreibung": p["text"],
            "Menge": f"{p['menge_d']:f}".replace(".", ",") + f" {p['einheit']}",
            "Einzelpreis": einzel, "USt": f"{p['satz_d']:f} %", "Netto": euro(p["netto"])}


def _schluss(pdf, text, rechnung, firma, v, s, ersetze):
    """Positionstabelle, Summen und Schlusstexte der Stile „modern“ und „frei“."""
    gr, h = float(v["schriftgroesse"]), float(v["schriftgroesse"]) * 0.5
    ku, storno = rechnung["kleinunternehmer"], bool(rechnung.get("storno_zu"))
    angebot, betrag = rechnung.get("art") == "angebot", euro(s["brutto"])
    # Positionen
    spalte = [("Pos", 10, "LEFT"), ("Beschreibung", 0, "LEFT"), ("Menge", 24, "RIGHT"),
              ("Einzelpreis", 28, "RIGHT"), ("USt", 14, "RIGHT"), ("Netto", 28, "RIGHT")]
    if ku:
        spalte = [c for c in spalte if c[0] != "USt"]
    if not v["spalte_pos"]:
        spalte = [c for c in spalte if c[0] != "Pos"]
    zeilen = [_tabellenzeile(nr, p) for nr, p in enumerate(s["positionen"], 1)]
    if gr > 11:  # große Schrift: jede Zahlenspalte so breit wie ihr längster Eintrag
        def noetig(name):
            pdf.set_font("Text", "B", gr - 1)
            return max(pdf.get_string_width(t) for t in [name, *(z[name] for z in zeilen)]) + 3

        spalte = [(name, breit and max(noetig(name), min(breit, 14)), aus) for name, breit, aus in spalte]
    rest = pdf.epw - sum(c[1] for c in spalte)
    breiten = [c[1] or rest for c in spalte]
    gestreift = v["tabellenstil"] == "gestreift"
    hell = tuple(int(255 - (255 - c) * 0.08) for c in pdf.akzent)
    pdf.set_draw_color(*pdf.akzent)
    pdf.set_font("Text", "", gr - 1)
    with pdf.table(col_widths=breiten, text_align=[c[2] for c in spalte], width=pdf.epw,
                   headings_style=FontFace(emphasis="BOLD", color=pdf.akzent),
                   borders_layout=TableBordersLayout.NONE if gestreift
                   else TableBordersLayout.HORIZONTAL_LINES,
                   cell_fill_color=hell if gestreift else None,
                   cell_fill_mode="ROWS" if gestreift else "NONE", line_height=h + 0.5, v_align="TOP") as tab:
        tab.row([c[0] for c in spalte])
        for werte in zeilen:
            tab.row([werte[c[0]] for c in spalte])

    pdf.ln(4)
    if pdf.will_page_break(h * (len(s["gruppen"]) + 3) + 4):
        pdf.add_page()
    text(f"Nettobetrag: {euro(s['netto'])}", align="R")
    if not ku:
        for g in s["gruppen"]:
            text(f"USt {g['satz']} % auf {euro(g['basis'])}: {euro(g['steuer'])}", align="R")
        if len(s["gruppen"]) > 1:
            text(f"USt gesamt: {euro(s['steuer'])}", align="R")
    text(f"Gesamtbetrag: {betrag}", 7, "B", gr + 2, "R")
    pdf.ln(5)
    if hinweis := lohnhinweis(rechnung, v):
        text(hinweis)
        pdf.ln(3)
    if ku:
        text(KU_HINWEIS + ".")
    elif any(g["satz"] == 0 for g in s["gruppen"]):
        text(RC_HINWEIS + ".")
    if angebot:
        text(f"Dieses Angebot ist gültig bis {rechnung['faellig']}.")
    elif storno:
        text("Stornorechnung: Der Betrag wird gutgeschrieben bzw. verrechnet.")
    else:
        bis = f" bis {rechnung['faellig']}" if rechnung["faellig"] else ""
        text(f"Zahlbar ohne Abzug{bis} auf IBAN {firma['iban']}.")
    for absatz in (rechnung["notiz"].strip(), ersetze(v["schlusstext"])):
        if absatz:
            pdf.ln(3)
            text(absatz)


def fusszeile_bank(firma):
    teile = [f"Bankverbindung: IBAN {firma['iban']}"] if firma.get("iban") else []
    if firma.get("bic"):
        teile.append(f"BIC {firma['bic']}")
    teile.append(steuerangabe(firma))
    return ["   ".join(teile)]


def steuerangabe(firma):
    if firma.get("ustid", "").strip():
        return f"USt-IdNr. {firma['ustid']}"
    return f"Steuer-Nr. {firma.get('steuernr', '')}"


def _kurz(wert):
    """1.234,50 bzw. 250,-- ohne Währung"""
    return euro(wert).removesuffix(" €").replace(",00", ",--")


def _fluss_klassisch(pdf, text, rechnung, v, s, betreff, einleitung, schlusstext):
    """Betreff, Einleitung, Positionen als Liste und Summen im Briefstil."""
    gr, rand = float(v["schriftgroesse"]), pdf.l_margin
    h, klein = gr * 0.45, max(6, gr - 3)
    ku, storno = rechnung["kleinunternehmer"], bool(rechnung.get("storno_zu"))
    angebot = rechnung.get("art") == "angebot"

    if betreff:
        text(f"Betr.: {betreff}", stil="U")
        pdf.ln(h)
    if einleitung:
        text(einleitung)
        pdf.ln(h * 2)

    # Positionen: Text links, Betrag in schmaler Spalte rechts
    spalte = 30
    breite = pdf.epw - spalte - 8

    def zeile(links, betrag, stil="", strich=False):
        pdf.set_font("Text", stil, gr)
        anzahl = len(pdf.multi_cell(breite, h, links, dry_run=True, output="LINES"))
        if pdf.will_page_break(anzahl * h):
            pdf.add_page()
            pdf.set_font("Text", stil, gr)
        oben = pdf.get_y()
        pdf.multi_cell(breite, h, links, align="L", new_x="LMARGIN", new_y="NEXT")
        unten = pdf.get_y()
        pdf.set_xy(210 - rand - spalte, unten - h)
        pdf.cell(spalte, h, betrag, align="R")
        if strich:
            pdf.line(210 - rand - pdf.get_string_width(betrag) - 1, unten, 210 - rand - 1, unten)
        pdf.set_y(max(unten, oben + h))

    text("EUR", groesse=klein, align="R")
    mehrere = len(s["gruppen"]) > 1
    for nr, p in enumerate(s["positionen"], 1):
        beschreibung = p["text"]
        # „1 Pauschal“ versteht sich von selbst, „1 Stunde“ nicht
        if p["menge_d"] != 1 or p["einheit"] not in ("Stück", "Pauschal"):
            einzel = (f"{p['preis_d']:f}".replace(".", ",")
                      if -p["preis_d"].as_tuple().exponent > 2 else _kurz(p["preis_d"]))
            menge = f"{p['menge_d']:f}".replace(".", ",")
            beschreibung += f"\n{menge} {p['einheit']} zu je {einzel}"
        if mehrere and not ku:
            beschreibung += f"  ({p['satz_d']:f} % MwSt.)"
        zeile(beschreibung, _kurz(p["netto"]), strich=nr == len(s["positionen"]))
        pdf.ln(h * 0.8)

    if not ku:
        zeile("", _kurz(s["netto"]))
        for g in s["gruppen"]:
            zusatz = f" auf {_kurz(g['basis'])}" if mehrere else ""
            zeile(f"plus {g['satz']} % MwSt.{zusatz}", _kurz(g["steuer"]),
                  strich=g is s["gruppen"][-1])
    pdf.ln(h)
    zeile("Summe", euro(s["brutto"]).removesuffix(" €"), "B", strich=True)
    if mehrere and not ku:
        pdf.ln(h * 0.5)
        text(f"Enthaltene MwSt. gesamt: {euro(s['steuer'])}", groesse=klein, align="R")

    pdf.ln(h * 1.5)
    if hinweis := lohnhinweis(rechnung, v):
        text(hinweis)
        pdf.ln(h)
    if ku:
        text(KU_HINWEIS + ".")
    elif any(g["satz"] == 0 for g in s["gruppen"]):
        text(RC_HINWEIS + ".")
    text(f"Dieses Angebot ist gültig bis {rechnung['faellig']}." if angebot
         else "Stornorechnung: Der Betrag wird gutgeschrieben bzw. verrechnet." if storno
         else "Zahlbar ohne Abzug" + (f" bis {rechnung['faellig']}." if rechnung["faellig"] else "."))
    for absatz in (rechnung["notiz"].strip(), schlusstext):
        if absatz:
            pdf.ln(3)
            text(absatz)
