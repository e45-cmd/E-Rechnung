"""CII-XML, ZUGFeRD-PDF und Prüfung."""
import base64
import functools
import hashlib
import json
from pathlib import Path
from xml.etree import ElementTree as ET

import facturx
from lxml import etree

import anlagen as anlagenverwaltung
from kern import (BASIS, EINHEITEN, KU_HINWEIS, RC_HINWEIS, TESTFORMAT, TESTHINWEIS, VORLAGE_STANDARD,
                  Fehler, berechne,
                  datum, formate_ueberschneiden, geld, lohnhinweis, pruefe, pruefe_storno, steuer_in_euro,
                  telefon, waehrung)
from pdf import baue_pdf, platzhalter
from regelwerk import Regelwerk

NS = {
    "rsm": "urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100",
    "ram": "urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100",
    "udt": "urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100",
    "qdt": "urn:un:unece:uncefact:data:standard:QualifiedDataType:100",
}
for _p, _u in NS.items():
    ET.register_namespace(_p, _u)

# Offizielle Prüfdateien von FeRD/FNFE (XSD und Schematron je Profil)
REGELN = BASIS / "regeln" / "factur-x-1.10"

PROFIL = {
    "zugferd": "urn:cen.eu:en16931:2017",
    "xrechnung": "urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0",
}


def _e(eltern, name, text=None, **attr):
    praefix, lokal = name.split(":")
    el = ET.SubElement(eltern, f"{{{NS[praefix]}}}{lokal}", attr)
    if text is not None:
        el.text = str(text)
    return el


def _datum(eltern, name, wert, typ="udt"):
    _e(_e(eltern, name), f"{typ}:DateTimeString", f"{datum(wert):%Y%m%d}", format="102")


def _d(wert):
    return f"{wert:.2f}"


def _iban(text):
    return text.replace(" ", "").upper()


def _partei(eltern, name, daten, verkaeufer):
    p = _e(eltern, name)
    ustid = daten.get("ustid", "").replace(" ", "").upper()
    steuernr = daten.get("steuernr", "").strip()
    if verkaeufer and not ustid:
        _e(p, "ram:ID", steuernr)  # BR-CO-26 verlangt eine Verkäuferkennung
    _e(p, "ram:Name", daten["name"].strip())
    if verkaeufer:
        k = _e(p, "ram:DefinedTradeContact")
        _e(k, "ram:PersonName", daten["kontakt"].strip())
        _e(_e(k, "ram:TelephoneUniversalCommunication"), "ram:CompleteNumber", telefon(daten))
        _e(_e(k, "ram:EmailURIUniversalCommunication"), "ram:URIID", daten["email"].strip())
    a = _e(p, "ram:PostalTradeAddress")
    _e(a, "ram:PostcodeCode", daten["plz"].strip())
    _e(a, "ram:LineOne", daten["strasse"].strip())
    _e(a, "ram:CityName", daten["ort"].strip())
    _e(a, "ram:CountryID", daten.get("land") or "DE")
    _e(_e(p, "ram:URIUniversalCommunication"), "ram:URIID", daten["email"].strip(), schemeID="EM")
    if ustid:
        _e(_e(p, "ram:SpecifiedTaxRegistration"), "ram:ID", ustid, schemeID="VA")
    # Neben der USt-IdNr. ist die Steuernummer nicht nötig; sie stünde nur im XML
    if verkaeufer and steuernr and not ustid:
        _e(_e(p, "ram:SpecifiedTaxRegistration"), "ram:ID", steuernr, schemeID="FC")


def baue_xml(rechnung, firma, kunde, art, vorlage=VORLAGE_STANDARD, anlagen=()):
    ku = rechnung["kleinunternehmer"]
    s = berechne(rechnung, ku)

    def kategorie(satz):
        return "E" if ku else "AE" if satz == 0 else "S"

    storno = rechnung.get("storno_zu")
    wurzel = ET.Element(f"{{{NS['rsm']}}}CrossIndustryInvoice")

    ctx = _e(wurzel, "rsm:ExchangedDocumentContext")
    _e(_e(ctx, "ram:BusinessProcessSpecifiedDocumentContextParameter"), "ram:ID",
       "urn:fdc:peppol.eu:2017:poacc:billing:01:1.0")
    _e(_e(ctx, "ram:GuidelineSpecifiedDocumentContextParameter"), "ram:ID", PROFIL[art])

    doc = _e(wurzel, "rsm:ExchangedDocument")
    _e(doc, "ram:ID", rechnung["nummer"])
    _e(doc, "ram:TypeCode", "384" if storno else "380")
    _datum(doc, "ram:IssueDateTime", rechnung["datum"])
    for feld in ("betreff", "freitext", "notiz"):
        inhalt = rechnung.get(feld, "").strip()
        if feld == "freitext":
            inhalt = platzhalter(inhalt, rechnung, kunde, geld(s["brutto"], waehrung(rechnung)))
        if inhalt:
            _e(_e(doc, "ram:IncludedNote"), "ram:Content", inhalt)
    if bezug := rechnung.get("angebot"):
        _e(_e(doc, "ram:IncludedNote"), "ram:Content", f"Angebot {bezug['nummer']} vom {bezug['datum']}")
    if rechnung.get("test"):
        _e(_e(doc, "ram:IncludedNote"), "ram:Content", TESTHINWEIS)
    if hinweis := lohnhinweis(rechnung, vorlage):
        _e(_e(doc, "ram:IncludedNote"), "ram:Content", hinweis)

    tx = _e(wurzel, "rsm:SupplyChainTradeTransaction")
    for nr, p in enumerate(s["positionen"], 1):
        z = _e(tx, "ram:IncludedSupplyChainTradeLineItem")
        _e(_e(z, "ram:AssociatedDocumentLineDocument"), "ram:LineID", nr)
        produkt = _e(z, "ram:SpecifiedTradeProduct")
        name, *rest = p["text"].strip().splitlines()
        _e(produkt, "ram:Name", name.strip())
        if rest:
            _e(produkt, "ram:Description", "\n".join(rest).strip())
        ag = _e(z, "ram:SpecifiedLineTradeAgreement")
        _e(_e(ag, "ram:NetPriceProductTradePrice"), "ram:ChargeAmount", f"{p['preis_d']:f}")
        _e(_e(z, "ram:SpecifiedLineTradeDelivery"), "ram:BilledQuantity", f"{p['menge_d']:f}",
           unitCode=EINHEITEN[p["einheit"]])
        st = _e(z, "ram:SpecifiedLineTradeSettlement")
        t = _e(st, "ram:ApplicableTradeTax")
        _e(t, "ram:TypeCode", "VAT")
        _e(t, "ram:CategoryCode", kategorie(p["satz_d"]))
        _e(t, "ram:RateApplicablePercent", _d(p["satz_d"]))
        _e(_e(st, "ram:SpecifiedTradeSettlementLineMonetarySummation"),
           "ram:LineTotalAmount", _d(p["netto"]))

    ag = _e(tx, "ram:ApplicableHeaderTradeAgreement")
    _e(ag, "ram:BuyerReference",
       kunde.get("referenz", "").strip() or kunde["email"].strip())
    _partei(ag, "ram:SellerTradeParty", firma, True)
    _partei(ag, "ram:BuyerTradeParty", kunde, False)
    if bezug := rechnung.get("angebot"):  # BT-14; vor den Anlagen (Reihenfolge im Schema)
        _e(_e(ag, "ram:SellerOrderReferencedDocument"), "ram:IssuerAssignedID", bezug["nummer"])
    for nr, (name, anlage, inhalt) in enumerate(anlagen, 1):  # BG-24
        dok = _e(ag, "ram:AdditionalReferencedDocument")
        _e(dok, "ram:IssuerAssignedID", f"Anlage {nr}")
        _e(dok, "ram:TypeCode", "916")
        _e(dok, "ram:Name", anlage["titel"])
        _e(dok, "ram:AttachmentBinaryObject", base64.b64encode(inhalt).decode(),
           mimeCode="application/pdf", filename=name)

    lief = _e(tx, "ram:ApplicableHeaderTradeDelivery")
    _datum(_e(lief, "ram:ActualDeliverySupplyChainEvent"), "ram:OccurrenceDateTime",
           rechnung["leistungsdatum"])

    ab = _e(tx, "ram:ApplicableHeaderTradeSettlement")
    _e(ab, "ram:PaymentReference", rechnung["nummer"])
    in_euro = steuer_in_euro(rechnung, s["steuer"])
    if in_euro is not None:  # BT-6: Umsatzsteuer zusätzlich in Euro
        _e(ab, "ram:TaxCurrencyCode", "EUR")
    _e(ab, "ram:InvoiceCurrencyCode", waehrung(rechnung))
    zm = _e(ab, "ram:SpecifiedTradeSettlementPaymentMeans")
    _e(zm, "ram:TypeCode", "58" if waehrung(rechnung) == "EUR" else "30")  # SEPA nur in Euro
    konto = _e(zm, "ram:PayeePartyCreditorFinancialAccount")
    _e(konto, "ram:IBANID", _iban(firma["iban"]))
    _e(konto, "ram:AccountName", firma.get("kontoinhaber", "").strip() or firma["name"].strip())
    if firma.get("bic", "").strip():
        _e(_e(zm, "ram:PayeeSpecifiedCreditorFinancialInstitution"), "ram:BICID", _iban(firma["bic"]))
    for g in s["gruppen"]:
        t = _e(ab, "ram:ApplicableTradeTax")
        _e(t, "ram:CalculatedAmount", _d(g["steuer"]))
        _e(t, "ram:TypeCode", "VAT")
        art_der_steuer = kategorie(g["satz"])
        if art_der_steuer != "S":
            _e(t, "ram:ExemptionReason", KU_HINWEIS if ku else RC_HINWEIS)
        _e(t, "ram:BasisAmount", _d(g["basis"]))
        _e(t, "ram:CategoryCode", art_der_steuer)
        if art_der_steuer == "AE":
            _e(t, "ram:ExemptionReasonCode", "VATEX-EU-AE")
        _e(t, "ram:RateApplicablePercent", _d(g["satz"]))
    zb = _e(ab, "ram:SpecifiedTradePaymentTerms")
    _e(zb, "ram:Description", zahlungstext(rechnung))
    if rechnung["faellig"]:  # sonst genügt die Zahlungsbedingung (BR-CO-25)
        _datum(zb, "ram:DueDateDateTime", rechnung["faellig"])
    su = _e(ab, "ram:SpecifiedTradeSettlementHeaderMonetarySummation")
    _e(su, "ram:LineTotalAmount", _d(s["netto"]))
    _e(su, "ram:TaxBasisTotalAmount", _d(s["netto"]))
    _e(su, "ram:TaxTotalAmount", _d(s["steuer"]), currencyID=waehrung(rechnung))
    if in_euro is not None:
        _e(su, "ram:TaxTotalAmount", _d(in_euro), currencyID="EUR")  # BT-111
    _e(su, "ram:GrandTotalAmount", _d(s["brutto"]))
    _e(su, "ram:DuePayableAmount", _d(s["brutto"]))
    if storno:
        ref = _e(ab, "ram:InvoiceReferencedDocument")
        _e(ref, "ram:IssuerAssignedID", storno["nummer"])
        _datum(ref, "ram:FormattedIssueDateTime", storno["datum"], "qdt")

    ET.indent(wurzel)
    return ET.tostring(wurzel, encoding="UTF-8", xml_declaration=True)


def zahlungstext(rechnung):
    if rechnung.get("storno_zu"):
        return "Stornorechnung: Der Betrag wird gutgeschrieben bzw. verrechnet."
    bis = f" bis {rechnung['faellig']}" if rechnung["faellig"] else ""
    return f"Zahlbar ohne Abzug{bis}."


@functools.lru_cache(maxsize=None)
def _regelwerk(datei):
    return Regelwerk(datei)


def schematron(xml, xsl):
    """Liefert die Meldungen (Schwere, Text) eines kompilierten Schematrons."""
    try:
        meldungen = _regelwerk(str(xsl)).pruefe(xml)
    except Exception as e:  # nicht auswertbar heißt nie „bestanden“
        return [("fatal", "Die Prüfregeln ließen sich auf diese Datei nicht anwenden, meist wegen "
                          f"fehlerhafter oder doppelter Angaben ({type(e).__name__}: {str(e)[:200]})")]
    return [(schwere or "fatal", f"{kennung} {text}".strip()) for _, kennung, schwere, text in meldungen]


def pruefe_xsd(xml, stufe):
    """Wirft eine Ausnahme, wenn das CII-XML nicht zum Schema des Profils passt."""
    schema = etree.XMLSchema(etree.parse(str(next((REGELN / stufe).glob(f"*_{stufe.upper()}.xsd")))))
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)
    schema.assertValid(etree.fromstring(xml, parser))


def schematron_datei(stufe):
    return next((REGELN / stufe).glob("*.xslt"))


def pruefe_xml(xml, art):
    """XSD und EN-16931-Regeln, für XRechnung zusätzlich die KoSIT-Regeln.
    Wirft Fehler bei Verstößen, gibt Hinweise/Warnungen zurück."""
    try:
        pruefe_xsd(xml, "en16931")
    except Exception as e:
        raise Fehler(f"XML-Schema verletzt:\n{e}")
    # Die Factur-X-Regeln lassen die XRechnung-Kennung nicht zu: inhaltsgleich mit
    # der EN-16931-Kennung prüfen, die KoSIT-Regeln dann am Original.
    basis_xml = xml.replace(f">{PROFIL['xrechnung']}<".encode(), f">{PROFIL['zugferd']}<".encode())
    alle = schematron(basis_xml, schematron_datei("en16931"))
    if art == "xrechnung":
        alle += schematron(xml, BASIS / "regeln" / "XRechnung-CII.xsl")
    hart = [t for s, t in alle if s.lower() in ("fatal", "error")]
    if hart:
        raise Fehler("Die Prüfregeln melden Fehler:\n• " + "\n• ".join(hart))
    return [t for _, t in alle]


def erzeuge(rechnung, firma, kunde, vorlage=VORLAGE_STANDARD, anlagen=()):
    """Erzeugt und prüft beide Formate. Gibt {Dateiname: Inhalt} und Hinweise zurück."""
    pruefe(rechnung, firma, kunde)
    xr = baue_xml(rechnung, firma, kunde, "xrechnung", vorlage, anlagen)
    zf = baue_xml(rechnung, firma, kunde, "zugferd", vorlage)
    hinweise = pruefe_xml(xr, "xrechnung") + pruefe_xml(zf, "zugferd")
    pdf = facturx.generate_from_binary(
        baue_pdf(rechnung, firma, kunde, vorlage), zf, flavor="factur-x", level="en16931",
        lang="de-DE",
        # In Deutschland sind XML und PDF zwei Darstellungen derselben Rechnung (BR-HYBRID-11)
        afrelationship="alternative",
        attachments={name: {"filedata": inhalt, "description": anlage["titel"],
                            "afrelationship": "supplement"}
                     for name, anlage, inhalt in anlagen},
        pdf_metadata={"author": firma["name"], "title": f"Rechnung {rechnung['nummer']}",
                      "subject": "E-Rechnung", "keywords": "ZUGFeRD"})
    nr = rechnung["nummer"]
    dateien = {f"{nr}_ZUGFeRD.pdf": pdf, f"{nr}_XRechnung.xml": xr}
    dateien.update({name: inhalt for name, _, inhalt in anlagen})
    return dateien, hinweise


def festschreiben(speicher, rid):
    """Vergibt die Nummer, erzeugt die Dateien und archiviert sie unveränderlich.
    Bei einem Fehler bleibt der Entwurf ohne Nummer."""
    r = speicher.rechnung(rid)
    if r["nummer"]:
        raise Fehler("Die Rechnung ist bereits festgeschrieben.")
    firma, vorlage = speicher.absender_und_vorlage(r)
    kunde = speicher.kunde(r["kunde_id"])
    if r.get("storno_zu"):
        pruefe_storno(r, speicher.rechnungen())
    if not r.get("storno_zu"):  # ein Storno behält den Steuerfall des Originals
        r["kleinunternehmer"] = firma.get("kleinunternehmer", False)
    if r.get("storno_zu") and formate_ueberschneiden(*speicher.nummernformate()):
        raise Fehler("Rechnungs- und Stornonummern haben Formate, die gleiche Nummern erzeugen "
                     "könnten. Bitte unter „Einstellungen“ anpassen.")
    jahr = datum(r["datum"]).year
    if r.get("test"):
        if any(formate_ueberschneiden(f, TESTFORMAT) for f in speicher.nummernformate()):
            raise Fehler("Ein Nummernformat überschneidet sich mit den Testnummern (TEST-…). Bitte "
                         "unter „Einstellungen“ anpassen.")
        r["nummer"] = speicher.naechste_testnummer(jahr)
    else:
        r["nummer"] = speicher.naechste_nummer(jahr, storno=bool(r.get("storno_zu")))
    belegt = (f"{r['nummer']}_ZUGFeRD.pdf", f"{r['nummer']}_XRechnung.xml", "factur-x.xml")
    anlagen = anlagenverwaltung.laden(speicher, r, kunde, belegt)
    dateien, hinweise = erzeuge(r, firma, kunde, vorlage, anlagen)

    speicher.pruefe_ordner(r)
    ordner = speicher.ordner_von(r)
    if (ordner / "sha256.txt").exists():
        raise Fehler(f"Im Rechnungsordner gibt es {r['nummer']} bereits:\n{ordner}\n"
                     "Bitte unter „Einstellungen“ → „Speicherorte“ prüfen, ob Datenbank und "
                     "Ordner zusammengehören.")
    ordner.mkdir(exist_ok=True)
    summen = []
    for name, inhalt in dateien.items():
        (ordner / name).write_bytes(inhalt)
        (ordner / name).chmod(0o444)
        summen.append(f"{hashlib.sha256(inhalt).hexdigest()}  {name}")
    (ordner / "sha256.txt").write_text("\n".join(summen) + "\n", encoding="utf-8")

    r["anlagen"] = [{"titel": a["titel"], "name": name, "gueltig_bis": a["gueltig_bis"]}
                    for name, a, _ in anlagen]
    r.update(firma=firma, kunde=kunde, vorlage={k: v for k, v in vorlage.items() if k != "id"})
    daten = json.dumps({x: y for x, y in r.items() if x not in ("id", "nummer")})
    with speicher.db:
        storno = r.get("storno_zu")
        if storno:
            speicher.protokollieren("storniert", "Rechnung", storno["nummer"], f"Storno {r['nummer']}")
        else:
            speicher.protokollieren("festgeschrieben", "Testrechnung" if r.get("test") else "Rechnung",
                                    r["nummer"])
        if r.get("test"):  # in derselben Transaktion: die Nummer ist damit verbraucht
            zaehler = speicher.einstellung("testzaehler", {})
            zaehler[str(jahr)] = int(r["nummer"].rsplit("-", 1)[1])
            speicher.db.execute("INSERT OR REPLACE INTO einstellungen VALUES('testzaehler', ?)",
                                (json.dumps(zaehler),))
        speicher.db.execute("UPDATE rechnungen SET nummer=?, j=? WHERE id=?",
                            (r["nummer"], daten, rid))
    return r["nummer"], hinweise
