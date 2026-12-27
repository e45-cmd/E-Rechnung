"""Prüft beliebige E-Rechnungen (PDF oder XML) gegen Schema und Geschäftsregeln."""
from pathlib import Path

import facturx
from lxml import etree

from erechnung import NS, PROFIL, schematron
from kern import BASIS

UBL = "urn:oasis:names:specification:ubl:schema:xsd:"
UBL_CBC = UBL + "CommonBasicComponents-2"
MAX_BYTES = 20 * 1024 * 1024
ANHAENGE = ["factur-x.xml", "xrechnung.xml", "zugferd-invoice.xml", "ZUGFeRD-invoice.xml"]
REGELN = Path(facturx.__file__).parent / "xsd_and_schematron"
LEITFADEN = "//rsm:ExchangedDocumentContext/ram:GuidelineSpecifiedDocumentContextParameter/ram:ID"


def _ergebnis(status, art="", fehler=(), hinweise=()):
    """status: ok, fehler oder unbekannt (nicht prüfbar)."""
    return {"status": status, "art": art, "fehler": list(fehler), "hinweise": list(hinweise)}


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
    try:
        facturx.xml_check_xsd(original, flavor="factur-x", level=xsd)
    except Exception as e:
        return _ergebnis("fehler", art, [f"XML-Schema verletzt: {e}"])

    meldungen, hinweise = [], []
    basis = original
    if stufe == "xrechnung":  # Die Factur-X-Regeln kennen die XRechnung-Kennung nicht
        kopie = _lies(original)
        kopie.xpath(LEITFADEN, namespaces=NS)[0].text = PROFIL["zugferd"]
        basis = _utf8(kopie)
        meldungen += schematron(original, BASIS / "regeln" / "XRechnung-CII.xsl")
    regeln = xsd
    if stufe == "basic":  # keine eigene Regeldatei, aber eine Teilmenge von EN 16931
        regeln = "en16931"
        kopie = _lies(original)
        kopie.xpath(LEITFADEN, namespaces=NS)[0].text = PROFIL["zugferd"]
        basis = _utf8(kopie)
    xslt = next((REGELN / f"facturx-{regeln}").glob("*.xslt"), None)
    if xslt:
        meldungen += schematron(basis, xslt)
    else:
        hinweise.append("Für dieses Profil wurde nur das XML-Schema geprüft.")
    if stufe in ("minimum", "basicwl"):
        hinweise.append("Die Profile MINIMUM und BASIC WL gelten in Deutschland nicht als E-Rechnung.")

    return _auswertung(art, meldungen, hinweise)


def _auswertung(art, meldungen, hinweise):
    fehler = [t for s, t in meldungen if s.lower() in ("fatal", "error")]
    hinweise = hinweise + [t for s, t in meldungen if s.lower() not in ("fatal", "error")]
    return _ergebnis("fehler" if fehler else "ok", art, fehler, hinweise)


def pruefe_ubl(wurzel):
    """UBL 2.1: Rechnung oder Gutschrift, mit XRechnung-Kennung auch die KoSIT-Regeln."""
    name = etree.QName(wurzel).localname
    kennung = (wurzel.findtext(f"{{{UBL_CBC}}}CustomizationID") or "").strip()
    xrechnung = _stufe(kennung) == "xrechnung"
    art = ("XRechnung" if xrechnung else "E-Rechnung") + (
        " (UBL-Rechnung)" if name == "Invoice" else " (UBL-Gutschrift)")
    xml = _utf8(wurzel)
    try:
        facturx.xml_check_xsd(xml, flavor=f"ubl-2.1-{name.lower()}")
    except Exception as e:
        return _ergebnis("fehler", art, [f"XML-Schema verletzt: {e}"])
    meldungen = schematron(xml, BASIS / "regeln" / "EN16931-UBL.xsl")
    hinweise = []
    if xrechnung:
        meldungen += schematron(xml, BASIS / "regeln" / "XRechnung-UBL.xsl")
    else:
        hinweise.append("Ohne XRechnung-Kennung: nur nach den EN-16931-Regeln geprüft, "
                        "nicht nach den Zusatzregeln einzelner Netzwerke oder Länder.")
    return _auswertung(art, meldungen, hinweise)


def pruefe_datei(pfad):
    pfad = Path(pfad)
    if pfad.stat().st_size > MAX_BYTES:
        return _ergebnis("unbekannt", hinweise=["Die Datei ist größer als 20 MB."])
    daten = pfad.read_bytes()
    pdf = daten.startswith(b"%PDF")
    if pdf:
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
    elif wurzel.tag in (f"{{{UBL}Invoice-2}}Invoice", f"{{{UBL}CreditNote-2}}CreditNote"):
        ergebnis = pruefe_ubl(wurzel)
    elif name_ == "CrossIndustryDocument":
        return _ergebnis("unbekannt", "ZUGFeRD 1.0", hinweise=[
            "Das veraltete Format ZUGFeRD 1.0 wird nicht geprüft."])
    else:
        return _ergebnis("fehler", "XML", [f"Das ist keine E-Rechnung (Wurzelelement „{name_}“)."])
    if pdf:
        ergebnis["art"] += ", in PDF eingebettet"
        ergebnis["hinweise"].append("Geprüft wurde die eingebettete XML-Datei, nicht die PDF/A-Konformität "
                                    "und nicht, ob das Seitenbild zu den XML-Daten passt.")
    return ergebnis


def bericht(pfad, e):
    kopf = {"ok": "BESTANDEN", "fehler": "NICHT BESTANDEN", "unbekannt": "NICHT PRÜFBAR"}[e["status"]]
    zeilen = [f"{kopf}: {Path(pfad).name}", f"Format: {e['art'] or '–'}"]
    for titel, liste in (("Fehler", e["fehler"]), ("Hinweise", e["hinweise"])):
        if liste:
            zeilen += ["", f"{titel}:"] + [f"• {t}" for t in liste]
    return "\n".join(zeilen)
