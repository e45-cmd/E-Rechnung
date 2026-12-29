"""Prüft beliebige E-Rechnungen (PDF oder XML) gegen Schema und Geschäftsregeln."""
import io
from pathlib import Path

import facturx
from lxml import etree
from pypdf import PdfReader

from erechnung import NS, PROFIL, pruefe_xsd, schematron, schematron_datei
from kern import BASIS

UBL = "urn:oasis:names:specification:ubl:schema:xsd:"
UBL_CBC = UBL + "CommonBasicComponents-2"
MAX_BYTES = 20 * 1024 * 1024
ANHAENGE = ["factur-x.xml", "xrechnung.xml", "zugferd-invoice.xml", "ZUGFeRD-invoice.xml"]
LEITFADEN = "//rsm:ExchangedDocumentContext/ram:GuidelineSpecifiedDocumentContextParameter/ram:ID"


# Stände der mitgelieferten Regelwerke (Ordner „regeln“)
NORM_CII = "Factur-X 1.10 / ZUGFeRD 2.6.0"
NORM_UBL = "Schematron 1.3.17"
KOSIT = "KoSIT 2.6.0 für XRechnung 3.0.2"

NIE_GEPRUEFT = [
    "Inhalt: ob Leistungen, Mengen, Preise und Daten zum Auftrag passen.",
    "Steuerrecht: ob Steuersatz, Reverse Charge oder Kleinunternehmerregel für dieses Geschäft gelten.",
    "Echtheit: ob es Absender, USt-IdNr., IBAN und Leitweg-ID gibt und ob sie zusammengehören, von wem "
    "die Datei stammt und ob sie verändert wurde. Vor einer Zahlung die IBAN mit bekannten Angaben "
    "vergleichen.",
    "Vorgaben des Empfängers, etwa Bestellnummern oder Regeln seines Rechnungsportals."]
NIE_BEIM_PDF = [
    "Sichtbare Seite: ob das, was man im PDF liest, mit den Rechnungsdaten (XML) übereinstimmt. "
    "Maßgeblich sind die XML-Daten.",
    "PDF/A: ob das PDF für die Langzeitarchivierung taugt. Weitere Anhänge werden nicht angesehen."]


def _ergebnis(status, art="", fehler=(), hinweise=(), schritte=()):
    """status: ok, fehler oder unbekannt (nicht prüfbar). schritte: (Zustand, Titel, Erklärung)
    mit Zustand ok, fehler oder offen (nicht ausgeführt)."""
    return {"status": status, "art": art, "fehler": list(fehler), "hinweise": list(hinweise),
            "schritte": list(schritte)}


def _schritt(titel, erklaerung, meldungen):
    schlecht = any(s.lower() in ("fatal", "error") for s, _ in meldungen)
    return ("fehler" if schlecht else "ok", titel, erklaerung)


def _schema(titel_ok):
    return (titel_ok, "Aufbau (XML-Schema)",
            "Alle Angaben stehen an der vorgesehenen Stelle und haben die richtige Form, "
            "z. B. Datum und Betrag.")


REGEL_TEXT = ("Pflichtangaben sind vorhanden, Summen und Steuerbeträge gehen rechnerisch auf, "
              "Länder, Einheiten und Steuerarten sind erlaubte Codes.")
KOSIT_TEXT = ("Zusätzliche deutsche Pflichtangaben, z. B. Leitweg-ID bzw. Käuferreferenz, "
              "Ansprechperson und Zahlungsweg.")


def _lies(daten):
    """XML fremder Herkunft: ohne DTD, Entitäten und Netzzugriff."""
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)
    wurzel = etree.fromstring(daten, parser)
    if wurzel.getroottree().docinfo.doctype:
        raise ValueError("Die Datei enthält eine DTD (DOCTYPE). Das ist in E-Rechnungen nicht üblich "
                         "und wird aus Sicherheitsgründen abgelehnt.")
    return wurzel


def _utf8(wurzel):
    return etree.tostring(wurzel, encoding="UTF-8", xml_declaration=True)


def _stufe(kennung):
    k = kennung.lower()
    if "xrechnung" in k or "xoev-de:kosit" in k:
        return "xrechnung"
    for stufe in ("minimum", "basicwl", "basic", "extended"):
        if k.endswith(":" + stufe):
            return stufe
    return "en16931" if k == PROFIL["zugferd"] else None


def pruefe_cii(wurzel):
    knoten = wurzel.xpath(LEITFADEN, namespaces=NS)
    kennung = (knoten[0].text or "").strip() if knoten else ""
    stufe = _stufe(kennung)
    if not stufe:
        return _ergebnis("fehler", "CII-XML", [f"Unbekannte oder fehlende Profilkennung: „{kennung}“"])
    art = "XRechnung (CII)" if stufe == "xrechnung" else f"ZUGFeRD/Factur-X, Profil {stufe.upper()}"
    xsd = "en16931" if stufe == "xrechnung" else stufe
    original = _utf8(wurzel)
    norm = ("Regeln der europäischen Norm EN 16931" if stufe in ("en16931", "xrechnung", "extended")
            else f"Regeln des Profils {stufe.upper()}") + f" ({NORM_CII})"
    try:
        pruefe_xsd(original, xsd)
    except Exception as e:
        offen = [("offen", norm, "Nicht ausgeführt, weil schon der Aufbau nicht stimmt.")]
        return _ergebnis("fehler", art, [f"XML-Schema verletzt: {e}"], schritte=[_schema("fehler"), *offen])

    hinweise, deutsche = [], []
    basis = original
    if stufe == "xrechnung":  # Die Factur-X-Regeln kennen die XRechnung-Kennung nicht
        kopie = _lies(original)
        kopie.xpath(LEITFADEN, namespaces=NS)[0].text = PROFIL["zugferd"]
        basis = _utf8(kopie)
        deutsche = schematron(original, BASIS / "regeln" / "XRechnung-CII.xsl")
    meldungen = schematron(basis, schematron_datei(xsd))
    schritte = [_schema("ok"), _schritt(norm, REGEL_TEXT, meldungen),
                _schritt(f"Deutsche XRechnung-Regeln ({KOSIT})", KOSIT_TEXT, deutsche)
                if stufe == "xrechnung" else
                ("offen", "Deutsche XRechnung-Regeln", "Nicht angewendet: Die Datei ist keine XRechnung.")]
    if stufe in ("minimum", "basicwl"):
        hinweise.append("Die Profile MINIMUM und BASIC WL gelten in Deutschland nicht als E-Rechnung.")

    return _auswertung(art, deutsche + meldungen, hinweise, schritte)


def _auswertung(art, meldungen, hinweise, schritte):
    fehler = [t for s, t in meldungen if s.lower() in ("fatal", "error")]
    hinweise = hinweise + [t for s, t in meldungen if s.lower() not in ("fatal", "error")]
    return _ergebnis("fehler" if fehler else "ok", art, fehler, hinweise, schritte)


def pruefe_ubl(wurzel):
    """UBL 2.1: Rechnung oder Gutschrift, mit XRechnung-Kennung auch die KoSIT-Regeln."""
    name = etree.QName(wurzel).localname
    kennung = (wurzel.findtext(f"{{{UBL_CBC}}}CustomizationID") or "").strip()
    xrechnung = _stufe(kennung) == "xrechnung"
    art = ("XRechnung" if xrechnung else "E-Rechnung") + (
        " (UBL-Rechnung)" if name == "Invoice" else " (UBL-Gutschrift)")
    xml = _utf8(wurzel)
    norm = f"Regeln der europäischen Norm EN 16931 ({NORM_UBL})"
    try:
        facturx.xml_check_xsd(xml, flavor=f"ubl-2.1-{name.lower()}")
    except Exception as e:
        return _ergebnis("fehler", art, [f"XML-Schema verletzt: {e}"], schritte=[
            _schema("fehler"), ("offen", norm, "Nicht ausgeführt, weil schon der Aufbau nicht stimmt.")])
    meldungen = schematron(xml, BASIS / "regeln" / "EN16931-UBL.xsl")
    schritte = [_schema("ok"), _schritt(norm, REGEL_TEXT, meldungen)]
    hinweise = []
    if xrechnung:
        deutsche = schematron(xml, BASIS / "regeln" / "XRechnung-UBL.xsl")
        schritte.append(_schritt(f"Deutsche XRechnung-Regeln ({KOSIT})", KOSIT_TEXT, deutsche))
        meldungen += deutsche
    else:
        schritte.append(("offen", "Deutsche XRechnung-Regeln",
                         "Nicht angewendet: Die Datei ist keine XRechnung."))
        hinweise.append("Ohne XRechnung-Kennung: nur nach den EN-16931-Regeln geprüft, "
                        "nicht nach den Zusatzregeln einzelner Netzwerke oder Länder.")
    return _auswertung(art, meldungen, hinweise, schritte)


def _beziehung(daten, name):
    """AFRelationship der eingebetteten Rechnungsdatei, z. B. „/Alternative“."""
    for verweis in PdfReader(io.BytesIO(daten)).trailer["/Root"].get("/AF", []):
        datei = verweis.get_object()
        if name in (datei.get("/F"), datei.get("/UF")):
            return str(datei.get("/AFRelationship", ""))
    return ""


def _pruefe_einbettung(ergebnis, pdf, name, wurzel):
    """BR-HYBRID-11: Bei Rechnungen aus Deutschland muss die Beziehung „Alternative“ sein."""
    knoten = wurzel.xpath(LEITFADEN, namespaces=NS)
    if _stufe((knoten[0].text or "") if knoten else "") in (None, "minimum", "basicwl"):
        return
    titel = "Einbettung im PDF"
    try:
        beziehung = _beziehung(pdf, name)
    except Exception:
        beziehung = ""
    if beziehung == "/Alternative":
        ergebnis["schritte"].append(("ok", titel, "Die Rechnungsdatei ist als gleichwertige Fassung "
                                     "(„Alternative“) an das PDF angehängt."))
        return
    land = wurzel.xpath("string(//ram:SellerTradeParty/ram:PostalTradeAddress/ram:CountryID)",
                        namespaces=NS)
    text = (f"BR-HYBRID-11: Die XML-Datei ist im PDF als „{beziehung.lstrip('/') or 'ohne Angabe'}“ "
            "eingebettet. In Deutschland ist „Alternative“ vorgeschrieben.")
    ergebnis["schritte"].append(("fehler" if land == "DE" else "ok", titel, text))
    if land == "DE":
        ergebnis["fehler"].append(text)
        ergebnis["status"] = "fehler"
    else:
        ergebnis["hinweise"].append(text)


def pruefe_datei(pfad):
    pfad = Path(pfad)
    if pfad.stat().st_size > MAX_BYTES:
        return _ergebnis("unbekannt", hinweise=["Die Datei ist größer als 20 MB."])
    daten = pfad.read_bytes()
    pdf = daten.startswith(b"%PDF")
    if pdf:
        pdf_daten = daten
        try:
            name, daten = facturx.get_xml_from_pdf(daten, check_xsd=False, filenames=list(ANHAENGE))
        except Exception as e:
            return _ergebnis("fehler", "PDF", [f"Das PDF ist nicht lesbar: {e}"])
        if not daten:
            return _ergebnis("fehler", "PDF", [
                "Das PDF enthält keine eingebettete Rechnungsdatei. Ein reines PDF ist keine E-Rechnung."])
    try:
        wurzel = _lies(daten)
    except (etree.XMLSyntaxError, ValueError) as e:
        return _ergebnis("fehler", "XML", [f"Keine gültige XML-Datei: {e}"])

    name_ = etree.QName(wurzel).localname
    if wurzel.tag == f"{{{NS['rsm']}}}CrossIndustryInvoice":
        ergebnis = pruefe_cii(wurzel)
        if pdf:
            _pruefe_einbettung(ergebnis, pdf_daten, name, wurzel)
    elif wurzel.tag in (f"{{{UBL}Invoice-2}}Invoice", f"{{{UBL}CreditNote-2}}CreditNote"):
        ergebnis = pruefe_ubl(wurzel)
    elif name_ == "CrossIndustryDocument":
        return _ergebnis("unbekannt", "ZUGFeRD 1.0", hinweise=[
            "Das veraltete Format ZUGFeRD 1.0 wird nicht geprüft."])
    else:
        return _ergebnis("fehler", "XML", [f"Das ist keine E-Rechnung (Wurzelelement „{name_}“)."])
    gefunden = "Die Rechnungsdaten wurden aus dem PDF gelesen" if pdf else "Die XML-Datei wurde gelesen"
    ergebnis["schritte"].insert(0, ("ok", "Datei und Format", f"{gefunden}, Format: {ergebnis['art']}."))
    if pdf:
        ergebnis["art"] += ", in PDF eingebettet"
    ergebnis["pdf"] = pdf
    return ergebnis


ZEICHEN = {"ok": "✔", "fehler": "✖", "offen": "–"}
FAZIT = {"ok": "Die Datei hält die unten mit ✔ genannten Regeln ein. Ob die Angaben darin stimmen, "
               "hat niemand geprüft.",
         "fehler": "Die Datei hält nicht alle Regeln ein. Was genau fehlt, steht unter „Fehler“.",
         "unbekannt": "Diese Datei wurde nicht geprüft. Das sagt nichts darüber, ob sie in Ordnung ist."}


def bericht(pfad, e):
    kopf = {"ok": "BESTANDEN", "fehler": "NICHT BESTANDEN", "unbekannt": "NICHT PRÜFBAR"}[e["status"]]
    zeilen = [f"{kopf}: {Path(pfad).name}", f"Format: {e['art'] or '–'}", "", FAZIT[e["status"]]]
    if e["schritte"]:
        zeilen += ["", "Geprüft:"]
        for zustand, titel, erklaerung in e["schritte"]:
            zeilen += [f"{ZEICHEN[zustand]} {titel}", f"      {erklaerung}"]
    for titel, liste in (("Fehler", e["fehler"]), ("Hinweise", e["hinweise"])):
        if liste:
            zeilen += ["", f"{titel}:"] + [f"• {t}" for t in liste]
    zeilen += ["", "Nicht geprüft – das bitte selbst ansehen:"]
    zeilen += [f"• {t}" for t in NIE_GEPRUEFT + (NIE_BEIM_PDF if e.get("pdf") else [])]
    return "\n".join(zeilen)
