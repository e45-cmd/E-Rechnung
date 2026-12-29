"""regelwerk.py muss dieselben Meldungen liefern wie Saxon. Verglichen wird, wo saxonche läuft
(im Build); auf Rechnern, die dessen DLL blockieren, wird übersprungen."""
import random
import unittest
from collections import Counter

from lxml import etree

import erechnung
import kern
from regelwerk import Regelwerk

try:
    from saxonche import PySaxonProcessor
except ImportError:
    PySaxonProcessor = None

SVRL = "{http://purl.oclc.org/dsdl/svrl}"
REGELN = kern.BASIS / "regeln"

FIRMA = {"name": "Muster GmbH", "strasse": "Weg 1", "plz": "12345", "ort": "Ort", "land": "DE",
         "ustid": "DE123456789", "steuernr": "", "email": "a@muster.example", "telefon": "030 123456",
         "kontakt": "A. Muster", "iban": "DE02120300000000202051", "bic": "BYLADEM1001",
         "kontoinhaber": "Muster GmbH", "kleinunternehmer": False}
KUNDE = {"name": "Kunde AG", "strasse": "Platz 2", "plz": "54321", "ort": "Stadt", "land": "DE",
         "email": "b@kunde.example", "ustid": "", "referenz": "04011000-12345-34"}
RECHNUNG = {"nummer": "RE-2026-0001", "datum": "02.01.2026", "leistungsdatum": "01.01.2026",
            "faellig": "01.02.2026", "kleinunternehmer": False, "betreff": "Test", "freitext": "",
            "positionen": [
                {"text": "Arbeit", "menge": "2", "preis": "50,00", "satz": "19", "einheit": "Stunde"},
                {"text": "Buch", "menge": "3", "preis": "9,90", "satz": "7", "einheit": "Stück"}]}

PARTEI = ("<cac:{art}><cac:Party><cbc:EndpointID schemeID='EM'>a@b.example</cbc:EndpointID><cac:PostalAddress>"
          "<cbc:CityName>Ort</cbc:CityName><cbc:PostalZone>1</cbc:PostalZone><cac:Country>"
          "<cbc:IdentificationCode>DE</cbc:IdentificationCode></cac:Country></cac:PostalAddress><cac:PartyTaxScheme>"
          "<cbc:CompanyID>DE123456789</cbc:CompanyID><cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme>"
          "</cac:PartyTaxScheme><cac:PartyLegalEntity><cbc:RegistrationName>Muster</cbc:RegistrationName>"
          "</cac:PartyLegalEntity></cac:Party></cac:{art}>")
KATEGORIE = ("<cac:{art}><cbc:ID>S</cbc:ID><cbc:Percent>19</cbc:Percent><cac:TaxScheme><cbc:ID>VAT</cbc:ID>"
             "</cac:TaxScheme></cac:{art}>")


def betrag(name, wert):
    return f"<cbc:{name} currencyID='EUR'>{wert}</cbc:{name}>"


UBL = ("<ubl:Invoice xmlns:ubl='urn:oasis:names:specification:ubl:schema:xsd:Invoice-2' "
       "xmlns:cbc='urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2' "
       "xmlns:cac='urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2'>"
       f"<cbc:CustomizationID>{erechnung.PROFIL['xrechnung']}</cbc:CustomizationID><cbc:ID>R1</cbc:ID>"
       "<cbc:IssueDate>2026-01-02</cbc:IssueDate><cbc:InvoiceTypeCode>380</cbc:InvoiceTypeCode>"
       "<cbc:DocumentCurrencyCode>EUR</cbc:DocumentCurrencyCode>"
       + PARTEI.format(art="AccountingSupplierParty") + PARTEI.format(art="AccountingCustomerParty")
       + "<cac:PaymentMeans><cbc:PaymentMeansCode>58</cbc:PaymentMeansCode><cac:PayeeFinancialAccount>"
       "<cbc:ID>DE02120300000000202051</cbc:ID></cac:PayeeFinancialAccount></cac:PaymentMeans><cac:TaxTotal>"
       + betrag("TaxAmount", "19.00") + "<cac:TaxSubtotal>" + betrag("TaxableAmount", "100.00")
       + betrag("TaxAmount", "19.00") + KATEGORIE.format(art="TaxCategory") + "</cac:TaxSubtotal></cac:TaxTotal>"
       "<cac:LegalMonetaryTotal>" + betrag("LineExtensionAmount", "100.00") + betrag("TaxExclusiveAmount", "100.00")
       + betrag("TaxInclusiveAmount", "119.00") + betrag("PayableAmount", "119.00") + "</cac:LegalMonetaryTotal>"
       "<cac:InvoiceLine><cbc:ID>1</cbc:ID><cbc:InvoicedQuantity unitCode='HUR'>2</cbc:InvoicedQuantity>"
       + betrag("LineExtensionAmount", "100.00") + "<cac:Item><cbc:Name>Arbeit</cbc:Name>"
       + KATEGORIE.format(art="ClassifiedTaxCategory") + "</cac:Item><cac:Price>" + betrag("PriceAmount", "50.00")
       + "</cac:Price></cac:InvoiceLine></ubl:Invoice>").encode()


def beispiel(art):
    return erechnung.baue_xml(RECHNUNG, FIRMA, KUNDE, art)


def varianten(xml, anzahl=40):
    """Das Original und daraus zufällig, aber wiederholbar, verfälschte Fassungen."""
    zufall = random.Random(1)
    yield xml
    for _ in range(anzahl):
        wurzel = etree.fromstring(xml)
        for _ in range(zufall.randint(1, 4)):
            e = zufall.choice(list(wurzel.iter(etree.Element))[1:])
            art = zufall.choice(["weg", "weg", "doppelt", "text", "leer", "attribut"])
            if art == "weg":
                e.getparent().remove(e)
            elif art == "doppelt":
                e.addnext(etree.fromstring(etree.tostring(e)))
            elif art == "attribut":
                for name in e.attrib:
                    e.set(name, "ZZZ")
            elif len(e) == 0:
                e.text = None if art == "leer" else zufall.choice(["XX", "-5", "1.23456", "0", "2026-13-99"])
        yield etree.tostring(wurzel)


def regelsaetze():
    cii = beispiel("zugferd")
    for stufe in ("minimum", "basicwl", "basic", "en16931", "extended"):
        yield erechnung.schematron_datei(stufe), cii
    yield REGELN / "XRechnung-CII.xsl", beispiel("xrechnung")
    yield REGELN / "EN16931-UBL.xsl", UBL
    yield REGELN / "XRechnung-UBL.xsl", UBL


class RegelwerkTest(unittest.TestCase):
    def test_jedes_regelwerk_laeuft(self):
        for datei, xml in regelsaetze():
            with self.subTest(datei=datei.name):
                Regelwerk(datei).pruefe(xml)

    def test_summenregel_mit_mehreren_variablen(self):
        # elementpath wertet „for $a in …, $b in …“ sonst beim zweiten Mal falsch aus
        regeln = Regelwerk(erechnung.schematron_datei("extended"))
        for _ in range(2):
            kennungen = [m[1] for m in regeln.pruefe(beispiel("zugferd"))]
            self.assertNotIn("BR-FXEXT-CO-15", kennungen)
            self.assertNotIn("BR-FXEXT-CO-32", kennungen)

    def test_nicht_auswertbares_gilt_nie_als_bestanden(self):
        meldungen = erechnung.schematron(b"<kaputt", REGELN / "XRechnung-CII.xsl")
        self.assertEqual([s for s, _ in meldungen], ["fatal"])

    @unittest.skipUnless(PySaxonProcessor, "saxonche läuft hier nicht")
    def test_gleiche_meldungen_wie_saxon(self):
        with PySaxonProcessor(license=False) as saxon:
            for datei, xml in regelsaetze():
                stylesheet = saxon.new_xslt30_processor().compile_stylesheet(stylesheet_file=str(datei))
                regeln, verglichen = Regelwerk(datei), 0
                for nr, fassung in enumerate(varianten(xml)):
                    try:
                        svrl = stylesheet.transform_to_string(
                            xdm_node=saxon.parse_xml(xml_text=fassung.decode("utf-8")))
                        soll = None if svrl is None else _meldungen(svrl)
                    except Exception:  # Saxon bricht an dieser Fassung ab
                        soll = None
                    if soll is None:
                        continue
                    try:
                        ist = Counter(regeln.pruefe(fassung))
                    except Exception:  # erlaubt: gilt im Programm als „nicht bestanden“
                        continue
                    with self.subTest(datei=datei.name, fassung=nr):
                        self.assertEqual(ist, soll)
                    verglichen += 1
                self.assertGreater(verglichen, 20, datei.name)


def _meldungen(svrl):
    wurzel = etree.fromstring(svrl.encode("utf-8"))
    return Counter((e.tag[len(SVRL):], e.get("id") or "", e.get("flag") or e.get("role") or "",
                    " ".join("".join(e.find(SVRL + "text").itertext()).split()))
                   for e in wurzel.iter(SVRL + "failed-assert", SVRL + "successful-report"))


if __name__ == "__main__":
    unittest.main()
