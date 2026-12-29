import io
import hashlib
import shutil
import stat
import tempfile
import json
import unittest
import zipfile
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from unittest import mock

import facturx
from pypdf import PdfReader, PdfWriter

import angebot
import anlagen
import erechnung
import kern
import pdf
import protokoll
import pruefung
import sicherung

FIRMA = {"name": "Muster & Söhne GmbH", "strasse": "Hauptstr. 1", "plz": "10115", "ort": "Berlin",
         "ustid": "DE123456789", "steuernr": "", "kontakt": "Erika Muster",
         "telefon": "030 123456", "email": "rechnung@muster.example",
         "iban": "DE89 3704 0044 0532 0130 00", "bic": "COBADEFFXXX", "kontoinhaber": "",
         "kleinunternehmer": False}
KUNDE = {"name": "Kunde AG", "strasse": "Ring 2", "plz": "50667", "ort": "Köln",
         "email": "eingang@kunde.example", "ustid": "DE987654321", "referenz": "K-100"}


def position(text="Beratung <A&B>", menge="2,5", preis="1.000,00", satz="19", einheit="Stunde"):
    return {"text": text, "menge": menge, "preis": preis, "satz": satz, "einheit": einheit}


# So sah eine Vorlage im früheren Stil „klassisch“ aus
KLASSISCH = {**kern.VORLAGE_STANDARD, "name": "Klassisch", "stil": "klassisch", "schriftgroesse": "11"}


class Test(unittest.TestCase):
    def setUp(self):
        self.ordner = Path(tempfile.mkdtemp())
        self.sp = kern.Speicher(self.ordner)

    def tearDown(self):
        self.sp.db.close()
        for f in self.ordner.rglob("*"):
            if f.is_file():
                f.chmod(stat.S_IWRITE | stat.S_IREAD)
        shutil.rmtree(self.ordner)

    def lauf(self, positionen, firma=FIRMA):
        self.sp.firma_speichern(firma)
        kid = self.sp.kunde_speichern(dict(KUNDE))
        r = kern.neue_rechnung(kid)
        r["positionen"] = positionen
        rid = self.sp.rechnung_speichern(r)
        nr, hinweise = erechnung.festschreiben(self.sp, rid)
        if hinweise:
            print("\nHinweise:", hinweise)
        return rid, nr, self.sp.ordner / "archiv" / nr

    def test_rechnung_in_fremder_waehrung(self):
        self.sp.firma_speichern(FIRMA)
        kid = self.sp.kunde_speichern(dict(KUNDE))
        r = kern.neue_rechnung(kid)
        r.update(waehrung="CHF", positionen=[position(menge="1", preis="100")])
        rid = self.sp.rechnung_speichern(r)
        with self.assertRaisesRegex(kern.Fehler, "Umrechnungskurs"):  # USt muss auch in Euro dastehen
            erechnung.festschreiben(self.sp, rid)
        r.update(id=rid, kurs="0,95")
        self.sp.rechnung_speichern(r)
        nummer, _ = erechnung.festschreiben(self.sp, rid)  # prüft beide Formate gegen die Regeln
        ordner = self.sp.ordner / "archiv" / nummer
        xml = (ordner / f"{nummer}_XRechnung.xml").read_text("utf-8")
        for teil in (">CHF</ram:InvoiceCurrencyCode>", ">EUR</ram:TaxCurrencyCode>",
                     'currencyID="CHF">19.00<', 'currencyID="EUR">20.00<', ">30</ram:TypeCode>"):
            self.assertIn(teil, xml)
        inhalt = "".join(s.extract_text() for s in PdfReader(ordner / f"{nummer}_ZUGFeRD.pdf").pages)
        self.assertIn("119,00 CHF", inhalt)
        self.assertIn("USt in Euro: 20,00 € (Kurs: 1 EUR = 0,95 CHF)", inhalt)
        self.assertNotIn("119,00 €", inhalt)

        storno = kern.storno_entwurf(self.sp.rechnung(rid))  # gleiche Währung, gleicher Kurs
        self.assertEqual((storno["waehrung"], storno["kurs"]), ("CHF", "0,95"))
        sid = self.sp.rechnung_speichern(storno)
        erechnung.festschreiben(self.sp, sid)
        self.assertEqual(kern.duplikat(self.sp.rechnung(rid))["waehrung"], "CHF")
        self.assertNotIn("kurs", kern.duplikat(self.sp.rechnung(rid)))  # der Kurs gilt nur für seinen Tag

    def test_waehrung_bei_artikeln_und_betraegen(self):
        self.assertEqual(next(iter(kern.WAEHRUNGEN.values())), "Euro €")
        self.assertEqual(kern.geld(Decimal("1234.5")), "1.234,50 €")
        self.assertEqual(kern.geld(Decimal("1234.5"), "USD"), "1.234,50 USD")
        self.assertEqual(kern.kurs({"kurs": "1.083", "waehrung": "USD"}), Decimal("1.083"))
        for falsch in ("", "0", "-1", "abc"):
            with self.assertRaises(kern.Fehler):
                kern.kurs({"kurs": falsch, "waehrung": "USD"})
        with self.assertRaisesRegex(kern.Fehler, "Währung"):
            self.sp.artikel_speichern({"text": "X", "preis": "1", "waehrung": "XXX"})

    def test_protokoll_je_aktion_genau_ein_eintrag(self):
        def neu(tun):
            vorher = len(protokoll.eintraege(self.sp.db))
            ergebnis = tun()
            liste = protokoll.eintraege(self.sp.db)
            return [z[2] for z in liste[:len(liste) - vorher]], ergebnis

        sp = self.sp
        self.assertEqual(neu(lambda: sp.firma_speichern(FIRMA))[0], ["Firmendaten geändert"])
        self.assertEqual(neu(lambda: sp.firma_speichern(FIRMA))[0], [])  # nichts geändert
        aktionen, kid = neu(lambda: sp.kunde_speichern(dict(KUNDE)))
        self.assertEqual(aktionen, ["Kunde angelegt"])
        r = kern.neue_rechnung(kid)
        r["positionen"] = [position()]
        aktionen, rid = neu(lambda: sp.rechnung_speichern(r))
        self.assertEqual(aktionen, ["Entwurf angelegt"])
        self.assertEqual(neu(lambda: sp.rechnung_speichern(sp.rechnung(rid)))[0], [])
        self.assertEqual(neu(lambda: sp.rechnung_speichern({**sp.rechnung(rid), "betreff": "x"}))[0],
                         ["Entwurf geändert"])
        aktionen, (nr, _) = neu(lambda: erechnung.festschreiben(sp, rid))
        self.assertEqual(aktionen, ["festgeschrieben"])
        self.assertEqual(neu(lambda: sp.zahlung_speichern(rid, "02.01.2026"))[0], ["Zahlung vermerkt"])
        self.assertEqual(neu(lambda: sp.zahlung_speichern(rid, None))[0], ["Zahlung zurückgenommen"])
        sid = sp.rechnung_speichern(kern.storno_entwurf(sp.rechnung(rid)))
        self.assertEqual(neu(lambda: erechnung.festschreiben(sp, sid))[0], ["storniert"])
        a = kern.neues_angebot(kid)
        a["positionen"] = [position()]
        aktionen, aid = neu(lambda: sp.angebot_speichern(a))
        self.assertEqual(aktionen, ["Entwurf angelegt"])
        self.assertEqual(neu(lambda: angebot.erstellen(sp, aid))[0], ["Angebot erstellt"])
        a.pop("id", None)
        aid = sp.angebot_speichern(dict(a))
        self.assertEqual(neu(lambda: sp.angebot_loeschen(aid))[0], ["Entwurf gelöscht"])
        r.pop("id", None)
        rid = sp.rechnung_speichern(dict(r))
        self.assertEqual(neu(lambda: sp.entwurf_loeschen(rid))[0], ["Entwurf gelöscht"])
        aktionen, vid = neu(lambda: sp.vorlage_speichern(dict(kern.VORLAGE_STANDARD)))
        self.assertEqual(aktionen, ["Vorlage angelegt"])
        self.assertEqual(neu(lambda: sp.vorlage_loeschen(vid))[0], ["Vorlage gelöscht"])
        art = {"nummer": "A-1", "text": "x", "einheit": "Stunde", "preis": "1", "satz": "19"}
        aktionen, aid = neu(lambda: sp.artikel_speichern(art))
        self.assertEqual(aktionen, ["Artikel angelegt"])
        self.assertEqual(neu(lambda: sp.artikel_loeschen(aid))[0], ["Artikel gelöscht"])
        other = sp.kunde_speichern({**KUNDE, "name": "Weg AG", "referenz": "K-9"})
        self.assertEqual(neu(lambda: sp.kunde_loeschen(other))[0], ["Kunde gelöscht"])
        self.assertEqual(neu(lambda: sp.einstellung_speichern("nummernkreis",
            {"format": "R-{NNNN}", "start": 1}))[0],
                         ["Nummernkreis geändert"])
        ziel = self.ordner / "sicher"
        ziel.mkdir()
        self.assertEqual(neu(lambda: sicherung.sichern(sp, ziel))[0], ["Sicherung erstellt"])
        self.assertIsNone(protokoll.pruefen(sp.db))
        csv = self.ordner / "p.csv"
        protokoll.als_csv(sp.db, csv, "storniert")
        self.assertEqual(len(csv.read_text("utf-8-sig").splitlines()), 2)

    def test_protokoll_bei_wechsel_der_speicherorte(self):
        neu = kern.umziehen(self.sp, self.ordner / "neu", self.ordner / "neu" / "archiv",
                            self.ordner / "einstellungen.json")
        self.assertEqual([z[2] for z in protokoll.eintraege(neu.db)], ["Speicherorte geändert"])
        neu.db.close()

    def test_protokoll_meldet_eingriffe(self):
        for name in "abc":
            self.sp.kunde_speichern({**KUNDE, "name": name, "referenz": name})
        db = self.sp.db
        self.assertIsNone(protokoll.pruefen(db))
        for eingriff, meldung in (("UPDATE protokoll SET objekt='z' WHERE id=2", "verändert"),
                                  ("DELETE FROM protokoll WHERE id=2", "fehlt"),
                                  ("DELETE FROM protokoll WHERE id=3", "Ende")):
            db.execute(eingriff)
            self.assertIn(meldung, protokoll.pruefen(db))
            db.rollback()

    def test_protokoll_bleibt_bei_beispieldaten_leer(self):
        self.sp.beispieldaten()
        self.assertEqual(protokoll.eintraege(self.sp.db), [])
        self.sp.kunde_speichern(dict(KUNDE))
        self.assertIsNone(protokoll.pruefen(self.sp.db))

    def test_rechnung_ohne_zahlungsziel(self):
        self.sp.firma_speichern(FIRMA)
        r = kern.neue_rechnung(self.sp.kunde_speichern(dict(KUNDE)))
        r.update(positionen=[position()], faellig="")
        rid = self.sp.rechnung_speichern(r)
        nr, _ = erechnung.festschreiben(self.sp, rid)  # prüft beide Formate
        ordner = self.sp.archiv / nr
        for xml in ((ordner / f"{nr}_XRechnung.xml").read_bytes(),
                    facturx.get_xml_from_pdf((ordner / f"{nr}_ZUGFeRD.pdf").read_bytes())[1]):
            self.assertNotIn(b"DueDateDateTime", xml)
            self.assertIn(b"Zahlbar ohne Abzug.", xml)
        text = PdfReader(ordner / f"{nr}_ZUGFeRD.pdf").pages[0].extract_text()
        self.assertIn("Zahlbar ohne Abzug", text)
        self.assertNotIn("Fällig", text)
        fest = self.sp.rechnung(rid)
        self.assertEqual(kern.rechnungsstatus(fest, None, set(), date(2099, 1, 1)), "offen")
        self.assertEqual(kern.duplikat(fest)["faellig"], "")
        sid = self.sp.rechnung_speichern(kern.storno_entwurf(fest))
        erechnung.festschreiben(self.sp, sid)

    def test_arbeitskosten_bei_gemischten_steuersaetzen(self):
        lohn = [{**position("Montage", "2", "100", "19"), "arbeit": "1"},
                {**position("Anfahrt", "1", "50", "7"), "arbeit": "1"}]
        self.assertEqual(kern.arbeitskosten({"positionen": lohn + [position("Holz")]}, False),
                         {"netto": Decimal("250.00"), "ust": Decimal("41.50"), "brutto": Decimal("291.50")})
        self.assertEqual(kern.arbeitskosten({"positionen": lohn}, True)["brutto"], Decimal("250.00"))
        rid, nr, ordner = self.lauf(lohn + [position("Holz", "1", "10", "19")])
        hinweis = "Arbeitskosten von 291,50 € enthalten (netto 250,00 €, darin 41,50 € USt)"
        self.assertIn(hinweis, (ordner / f"{nr}_XRechnung.xml").read_text("utf-8"))
        text = PdfReader(ordner / f"{nr}_ZUGFeRD.pdf").pages[0].extract_text()
        self.assertIn("291,50 € enthalten", " ".join(text.split()))
        sid = self.sp.rechnung_speichern(kern.storno_entwurf(self.sp.rechnung(rid)))
        snr, _ = erechnung.festschreiben(self.sp, sid)
        xml = (self.sp.archiv / snr / f"{snr}_XRechnung.xml").read_text("utf-8")
        self.assertIn("Arbeitskosten von -291,50 €", xml)
        self.assertEqual(kern.duplikat(self.sp.rechnung(rid))["positionen"][0]["arbeit"], "1")

    def test_arbeitskosten_nur_wenn_markiert_und_gewuenscht(self):
        r = {"kleinunternehmer": False, "positionen": [position()]}
        self.assertEqual(kern.lohnhinweis(r, kern.VORLAGE_STANDARD), "")
        r["positionen"][0]["arbeit"] = "1"
        self.assertIn("USt", kern.lohnhinweis(r, kern.VORLAGE_STANDARD))
        self.assertEqual(kern.lohnhinweis({**r, "lohnhinweis": False}, kern.VORLAGE_STANDARD), "")
        self.assertNotIn("USt", kern.lohnhinweis({**r, "kleinunternehmer": True}, kern.VORLAGE_STANDARD))
        self.assertEqual(kern.lohnhinweis(r, {"lohnhinweis": "Lohn {lohn_netto}"}), "Lohn 2.500,00 €")

    def test_schriftgroesse_je_baustein_und_keine_ueberlappung(self):
        firma = {**FIRMA, "logo": ""}
        r = {**kern.neue_rechnung(1), "nummer": "RE-1", "kleinunternehmer": False,
             "positionen": [position()]}

        def lage(vorlage):
            info = {}
            pdf.baue_pdf(r, firma, KUNDE, vorlage, info)
            return info

        for stil in (kern.VORLAGE_STANDARD, KLASSISCH):
            for groesse in (kern.SCHRIFTGROESSEN[0], kern.SCHRIFTGROESSEN[-1]):
                info = lage({**stil, "schriftgroesse": groesse})
                bausteine = info["bausteine"]
                self.assertTrue(all(b["x"] >= 0 and b["x"] + b.get("b", 0) <= 210.01
                                    for b in bausteine if b["typ"] != "positionen"))
        bausteine = lage(kern.VORLAGE_STANDARD)["bausteine"]
        nr = next(i for i, b in enumerate(bausteine) if b["typ"] == "anschrift")
        klein = lage({**kern.VORLAGE_STANDARD, "bausteine": bausteine})["inhalte"][nr]
        bausteine[nr]["groesse"] = "20"
        self.assertGreater(lage({**kern.VORLAGE_STANDARD, "bausteine": bausteine})["inhalte"][nr],
                           klein * 1.8)

    def test_vorlagen_fuer_angebot_und_storno(self):
        sp = self.sp
        sp.firma_speichern(FIRMA)
        sp.vorlage_speichern({**kern.VORLAGE_STANDARD, "standard": True, "titel": "Faktura",
                              "schlusstext": "Danke für Ihre Zahlung."})
        kid = sp.kunde_speichern(dict(KUNDE))

        def angebot_text():
            a = kern.neues_angebot(kid)
            a["positionen"] = [position()]
            aid = sp.angebot_speichern(a)
            nummer = angebot.erstellen(sp, aid)
            return PdfReader(angebot.datei(sp, nummer)).pages[0].extract_text()

        def storno_text():
            r = kern.neue_rechnung(kid)
            r["positionen"] = [position()]
            rid = sp.rechnung_speichern(r)
            erechnung.festschreiben(sp, rid)
            sid = sp.rechnung_speichern(kern.storno_entwurf(sp.rechnung(rid)))
            sp.firma_speichern({**FIRMA, "name": "Neuer Name GmbH"})
            snr, _ = erechnung.festschreiben(sp, sid)
            sp.firma_speichern(FIRMA)
            return PdfReader(sp.archiv / snr / f"{snr}_ZUGFeRD.pdf").pages[0].extract_text()

        # ohne eigene Vorlagen wie bisher
        ohne = angebot_text()
        self.assertIn("Angebot AN-", ohne)
        self.assertNotIn("Danke für Ihre Zahlung", ohne)
        self.assertNotIn("Faktura", storno_text())
        sp.vorlage_speichern({**kern.VORLAGE_ANGEBOT, "standard": True, "titel": "Kostenvoranschlag"})
        sp.vorlage_speichern({**kern.VORLAGE_STORNO, "standard": True, "titel": "Stornobeleg"})
        mit = angebot_text()
        self.assertIn("Kostenvoranschlag AN-", mit)
        self.assertIn("Mit freundlichen Grüßen", mit)
        self.assertNotIn("Zahlbar", mit)
        storno = storno_text()
        self.assertIn("Stornobeleg", storno)
        self.assertNotIn("Neuer Name", storno)  # Absender vom Original
        self.assertEqual(sp.vorlage()["titel"], "Faktura")  # Standard je Art
        self.assertEqual(list(kern.vorlagen_auswahl(sp.vorlagen(), "storno")), ["Storno (Standardvorlage)"])

    def test_stornonummern_haben_eigenen_kreis(self):
        jahr = date.today().year
        rid, nr, _ = self.lauf([position()])
        sid = self.sp.rechnung_speichern(kern.storno_entwurf(self.sp.rechnung(rid)))
        snr, _ = erechnung.festschreiben(self.sp, sid)
        self.assertEqual(snr, f"ST-{jahr}-0001")
        storno = self.sp.rechnung(sid)
        self.assertEqual(kern.rechnungsstatus(storno, None, {}), f"zu {nr}")
        seite = PdfReader(self.sp.archiv / snr / f"{snr}_ZUGFeRD.pdf").pages[0]
        text = " ".join(seite.extract_text().split())
        self.assertIn(f"Storno zu {nr}", text)
        self.assertEqual(self.sp.naechste_nummer(jahr), f"RE-{jahr}-0002")  # Storno zählt nicht mit
        for erstes, zweites, gleich in (
                ("RE-{JJJJ}-{NNNN}", "ST-{JJJJ}-{NNNN}", False), ("{NNNN}", "ST-{NNNN}", False),
                ("{JJJJ}{NNNN}", "{NNNN}", True), ("R-{NNNN}", "R-{NN}", True),
                ("RE-{NNNN}", "RE-{JJ}-{NNNN}", False), ("{NNNN}-{JJ}", "2026-{NNNN}", False),
                ("A{NNN}", "A1{NNN}", True)):
            self.assertEqual(kern.formate_ueberschneiden(erstes, zweites), gleich, (erstes, zweites))
        with self.assertRaises(kern.Fehler):
            self.sp.nummernkreise_speichern({"format": "ST-{JJJJ}-{NNNN}", "start": 1, "jahr": jahr},
                                            kern.STORNOFORMAT)

    def test_storno_einer_rechnung_ohne_die_neuen_felder(self):
        rid, nr, _ = self.lauf([position()])
        daten = json.loads(self.sp.db.execute("SELECT j FROM rechnungen WHERE id=?", (rid,)).fetchone()[0])
        daten["vorlage"].pop("art")
        daten["vorlage"].pop("lohnhinweis")
        with self.sp.db:
            self.sp.db.execute("UPDATE rechnungen SET j=? WHERE id=?", (json.dumps(daten), rid))
        sid = self.sp.rechnung_speichern(kern.storno_entwurf(self.sp.rechnung(rid)))
        erechnung.festschreiben(self.sp, sid)

    def test_getrennte_ablageorte_mit_sicherung(self):
        rid, nr, _ = self.lauf([position()])
        sid = self.sp.rechnung_speichern(kern.storno_entwurf(self.sp.rechnung(rid)))
        erechnung.festschreiben(self.sp, sid)  # liegt noch beim Rechnungsordner
        a = kern.neues_angebot(self.sp.rechnung(rid)["kunde_id"])
        a["positionen"] = [position()]
        aid = self.sp.angebot_speichern(a)
        angebot.erstellen(self.sp, aid)
        basis = self.ordner.resolve()
        db, rechnungen, angebote, stornos = (basis / n for n in ("db", "re", "an", "st"))
        datei = basis / "einstellungen.json"
        for o in (angebote, stornos):
            o.mkdir()
        neu = kern.umziehen(self.sp, db, rechnungen, datei, angebote, stornos)
        self.assertEqual(kern.zusatzorte(datei), (angebote, stornos))

        def pdfs(sp):
            return sorted(p.name for b in [*sp.rechnungen(), *sp.angebote()] if b["nummer"]
                          for p in sp.ordner_von(b).glob("*.pdf"))

        erwartet = pdfs(self.sp)
        self.assertEqual(len(erwartet), 3)
        self.assertEqual(pdfs(neu), erwartet)
        self.assertEqual(list(stornos.iterdir())[0].name[:3], "ST-")
        # ein neues Storno und Angebot landen nur in ihren Ordnern
        rid2 = neu.rechnung_speichern({**kern.neue_rechnung(a["kunde_id"]), "positionen": [position()]})
        erechnung.festschreiben(neu, rid2)
        sid2 = neu.rechnung_speichern(kern.storno_entwurf(neu.rechnung(rid2)))
        snr, _ = erechnung.festschreiben(neu, sid2)
        a.pop("id", None)
        anr = angebot.erstellen(neu, neu.angebot_speichern(dict(a)))
        self.assertTrue((stornos / snr / f"{snr}_XRechnung.xml").is_file())
        self.assertFalse((rechnungen / snr).exists())
        self.assertTrue(angebot.datei(neu, anr).is_relative_to(angebote))
        sichern = basis / "sicher"
        sichern.mkdir()
        with self.assertRaises(kern.Fehler):
            sicherung.sichern(neu, stornos)
        zip_datei = sicherung.sichern(neu, sichern)
        ziel = basis / "zurueck"
        sicherung.wiederherstellen(zip_datei, ziel)
        wieder = kern.Speicher(ziel)
        self.assertEqual(pdfs(wieder), pdfs(neu))
        self.assertEqual(len(pdfs(neu)), 6)
        wieder.db.close()
        neu.db.close()

    def test_anlagen_des_kunden(self):
        self.sp.firma_speichern(FIRMA)
        writer = PdfWriter()
        writer.add_blank_page(width=200, height=200)
        quelle = self.ordner / "Freistellung § 48b.pdf"
        writer.write(quelle)
        eintraege = anlagen.uebernehmen(self.sp, [
            {"titel": "Freistellungsbescheinigung", "name": quelle.name, "quelle": str(quelle)},
            {"titel": "Alt", "name": quelle.name, "gueltig_bis": "01.01.2000", "quelle": str(quelle)}])
        kid = self.sp.kunde_speichern({**KUNDE, "anlagen": eintraege})
        r = kern.neue_rechnung(kid)
        r["positionen"] = [position()]
        kunde = self.sp.kunde(kid)
        self.assertEqual(anlagen.warnungen(self.sp, r, kunde), ["„Alt“ war nur bis 01.01.2000 gültig."])
        rid = self.sp.rechnung_speichern(r)
        nr, _ = erechnung.festschreiben(self.sp, rid)  # prüft beide Formate
        ordner = self.sp.archiv / nr
        namen = [quelle.name, "Freistellung § 48b_2.pdf"]
        xml = (ordner / f"{nr}_XRechnung.xml").read_text("utf-8")
        for name in namen:
            self.assertTrue((ordner / name).is_file())
            self.assertIn(f'filename="{name}"', xml)
        eingebettet = PdfReader(ordner / f"{nr}_ZUGFeRD.pdf").attachments
        self.assertEqual(sorted(eingebettet), sorted([*namen, "factur-x.xml"]))
        self.assertEqual(eingebettet[quelle.name][0], quelle.read_bytes())
        # Änderungen am Kunden wirken nicht zurück
        self.sp.kunde_speichern({**KUNDE, "id": kid})
        self.assertEqual(len(self.sp.rechnung(rid)["anlagen"]), 2)
        self.assertTrue((ordner / namen[0]).is_file())
        # abgewählt bzw. fehlend
        r = {**kern.neue_rechnung(kid), "positionen": [position()], "ohne_anlagen": [eintraege[0]["datei"]]}
        self.assertEqual(anlagen.laden(self.sp, r, {"anlagen": eintraege}), [])  # beide: dieselbe Datei
        pfad = anlagen.pfad(self.sp, eintraege[0])
        pfad.write_bytes(b"%PDF-veraendert")
        r.pop("ohne_anlagen")
        self.assertIn("fehlt", anlagen.warnungen(self.sp, r, {"anlagen": eintraege})[0])
        with self.assertRaises(kern.Fehler):
            anlagen.uebernehmen(self.sp, [{"name": "x.pdf", "quelle": str(ordner / "sha256.txt")}])

    def test_anlagen_in_der_sicherung(self):
        (self.ordner / "anlagen").mkdir()
        (self.ordner / "anlagen" / "abc.pdf").write_bytes(b"%PDF-1")
        ziel = self.ordner / "sicher"
        ziel.mkdir()
        sicherung.wiederherstellen(sicherung.sichern(self.sp, ziel), self.ordner / "zurueck")
        self.assertTrue((self.ordner / "zurueck" / "anlagen" / "abc.pdf").is_file())

    def test_testrechnungen_sind_getrennt_und_loeschbar(self):
        jahr = date.today().year
        rid, nr, echt = self.lauf([position()])
        kid = self.sp.rechnung(rid)["kunde_id"]

        def test_fest():
            tid = self.sp.rechnung_speichern({**kern.neue_rechnung(kid), "positionen": [position()],
                                              "test": True})
            return tid, erechnung.festschreiben(self.sp, tid)[0]

        tid, tnr = test_fest()  # prüft beide Formate
        self.assertEqual(tnr, f"TEST-{jahr}-0001")
        self.assertEqual(self.sp.naechste_nummer(jahr), f"RE-{jahr}-0002")
        ordner = self.sp.archiv / tnr
        self.assertIn(kern.TESTHINWEIS, (ordner / f"{tnr}_XRechnung.xml").read_text("utf-8"))
        self.assertIn("TEST", PdfReader(ordner / f"{tnr}_ZUGFeRD.pdf").pages[0].extract_text())
        self.assertEqual(kern.rechnungsstatus(self.sp.rechnung(tid), None, {}, date(2099, 1, 1)), "Test")
        sid = self.sp.rechnung_speichern(kern.storno_entwurf(self.sp.rechnung(tid)))
        snr, _ = erechnung.festschreiben(self.sp, sid)
        self.assertEqual(snr, f"TEST-{jahr}-0002")

        for wer, was, grund in ((rid, nr, "x"), (tid, "falsch", "x"), (tid, tnr, " ")):
            with self.assertRaises(kern.Fehler):
                self.sp.test_loeschen(wer, was, grund)
        self.assertEqual(len(self.sp.rechnungen()), 3)  # Abbrechen ändert nichts
        fremd = ordner / "eigene-notiz.txt"
        fremd.write_text("bleibt")
        self.sp.test_loeschen(sid, snr, "Probelauf")  # Original und Storno zusammen
        self.assertEqual([r["nummer"] for r in self.sp.rechnungen()], [nr])
        self.assertEqual(list(ordner.iterdir()), [fremd])
        self.assertFalse((self.sp.archiv / snr).exists())
        self.assertTrue((echt / f"{nr}_ZUGFeRD.pdf").is_file())
        entfernt = [z for z in protokoll.eintraege(self.sp.db) if z[2] == "endgültig entfernt"]
        self.assertEqual(sorted(z[4] for z in entfernt), [tnr, snr])
        self.assertIn("Probelauf", entfernt[0][5])
        self.assertIsNone(protokoll.pruefen(self.sp.db))
        self.assertEqual(test_fest()[1], f"TEST-{jahr}-0003")  # nie neu vergeben
        with self.assertRaises(kern.Fehler):
            self.sp.nummernkreise_speichern({"format": "TEST-{JJJJ}-{NNNN}", "start": 1}, kern.STORNOFORMAT)

    def test_angebotsnummernkreis_und_bezug_der_rechnung(self):
        jahr = date.today().year
        sp = self.sp
        sp.firma_speichern(FIRMA)
        kid = sp.kunde_speichern(dict(KUNDE))

        def angebot_neu():
            aid = sp.angebot_speichern({**kern.neues_angebot(kid), "positionen": [position()]})
            angebot.erstellen(sp, aid)
            return sp.angebot(aid)

        self.assertEqual(angebot_neu()["nummer"], f"AN-{jahr}-0001")
        kreis = {"format": kern.NUMMERNFORMAT, "start": 1, "jahr": jahr}
        for falsch in ("RE-{JJJJ}-{NNNN}", kern.STORNOFORMAT, "TEST-{JJJJ}-{NNNN}"):
            with self.assertRaises(kern.Fehler):
                sp.nummernkreise_speichern(kreis, kern.STORNOFORMAT, falsch)
        sp.nummernkreise_speichern(kreis, kern.STORNOFORMAT, "KV{JJ}-{NNN}")
        a = angebot_neu()
        self.assertEqual(a["nummer"], f"KV{jahr % 100}-001")

        r = angebot.rechnung_aus(a)
        rid = sp.rechnung_speichern(r)
        nr, _ = erechnung.festschreiben(sp, rid)  # prüft beide Formate
        xml = (sp.archiv / nr / f"{nr}_XRechnung.xml").read_text("utf-8")
        self.assertRegex(xml, f"SellerOrderReferencedDocument>\\s*<ram:IssuerAssignedID>{a['nummer']}<")
        seite = PdfReader(sp.archiv / nr / f"{nr}_ZUGFeRD.pdf").pages[0]
        self.assertIn(f"Angebot {a['nummer']}", " ".join(seite.extract_text().split()))
        self.assertEqual(angebot.status(a, sp.rechnungen()), f"Rechnung {nr}")
        sid = sp.rechnung_speichern(kern.storno_entwurf(sp.rechnung(rid)))
        erechnung.festschreiben(sp, sid)
        self.assertEqual(angebot.status(a, sp.rechnungen()), "offen")  # storniert zählt nicht

    def test_zahlen(self):
        self.assertEqual(kern.zahl("1.234,50"), Decimal("1234.50"))
        self.assertEqual(kern.zahl("1.000"), Decimal("1000"))
        self.assertEqual(kern.zahl("0.125"), Decimal("0.125"))
        self.assertEqual(kern.zahl("12.5"), Decimal("12.5"))
        with self.assertRaises(kern.Fehler):
            kern.zahl("abc")

    def test_iban(self):
        self.assertTrue(kern.iban_gueltig(FIRMA["iban"]))
        self.assertFalse(kern.iban_gueltig("DE89 3704 0044 0532 0130 01"))

    def test_gemischte_saetze_und_dateien(self):
        _, nr, ordner = self.lauf([position(), position("Buch", "3", "19,99", "7", "Stück")])
        s = kern.berechne(self.sp.rechnungen()[0], False)
        self.assertEqual(s["netto"], Decimal("2559.97"))
        self.assertEqual(s["steuer"], Decimal("479.20"))
        pdf = ordner / f"{nr}_ZUGFeRD.pdf"
        name, xml = facturx.get_facturx_xml_from_pdf(pdf.read_bytes(), check_xsd=True)
        self.assertEqual(name, "factur-x.xml")
        self.assertIn(b"3039.17", xml)
        meta = PdfReader(pdf).trailer["/Root"]
        self.assertIn("/OutputIntents", meta)
        self.assertIn(b"<pdfaid:part>3</pdfaid:part>", meta["/Metadata"].get_data())
        self.assertIn("2.559,97", PdfReader(pdf).pages[0].extract_text())

    def test_kleinunternehmer_nur_steuernummer(self):
        firma = {**FIRMA, "kleinunternehmer": True, "ustid": "", "steuernr": "12/345/67890"}
        _, nr, ordner = self.lauf([position()], firma)
        xml = (ordner / f"{nr}_XRechnung.xml").read_text("utf-8")
        self.assertIn("§ 19 UStG", xml)
        self.assertIn(">0.00</ram:TaxTotalAmount>", xml)

    def test_storno_und_sperre(self):
        rid, nr, _ = self.lauf([position()])
        original = self.sp.rechnung(rid)
        with self.assertRaises(kern.Fehler):
            self.sp.rechnung_speichern(original)
        sid = self.sp.rechnung_speichern(kern.storno_entwurf(original))
        nr2, _ = erechnung.festschreiben(self.sp, sid)
        self.assertNotEqual(nr, nr2)
        xml = (self.sp.ordner / "archiv" / nr2 / f"{nr2}_XRechnung.xml").read_text("utf-8")
        self.assertIn(">-2975.00</ram:GrandTotalAmount>", xml)
        self.assertIn(nr, xml)

    def test_fehler_vergibt_keine_nummer(self):
        with self.assertRaises(kern.Fehler):
            self.lauf([position()], {**FIRMA, "iban": ""})
        self.assertIsNone(self.sp.rechnungen()[0]["nummer"])

    def test_vorlage_mit_logo_eigener_firma_und_storno(self):
        from PIL import Image
        import pdf
        bild = self.ordner / "logo.png"
        Image.new("RGBA", (400, 120), (200, 30, 30, 180)).save(bild)
        eigene = {**FIRMA, "name": "Zweitmarke UG", "kleinunternehmer": False}
        vid = self.sp.vorlage_speichern({
            **kern.VORLAGE_STANDARD, "name": "Marke", "logo": pdf.lade_logo(bild),
            "farbe": "#aa2200", "schrift": "Calibri", "tabellenstil": "gestreift",
            "angaben_position": "unten", "eigene_firma": True, "firma": eigene,
            "einleitung": "Hallo {kunde}, offen sind {betrag}.",
            "fusszeile": ["Geschäftsführung: A. B.", "", "HRB 1234"]})
        self.sp.firma_speichern(FIRMA)
        r = kern.neue_rechnung(self.sp.kunde_speichern(dict(KUNDE)))
        r.update(vorlage_id=vid, positionen=[position(f"Position {i}") for i in range(60)])
        rid = self.sp.rechnung_speichern(r)
        nr, _ = erechnung.festschreiben(self.sp, rid)
        seiten = PdfReader(self.sp.ordner / "archiv" / nr / f"{nr}_ZUGFeRD.pdf").pages
        text = "\n".join(s.extract_text() for s in seiten)
        self.assertGreater(len(seiten), 1)
        for erwartet in ("Zweitmarke UG", "Hallo Kunde AG", "HRB 1234", "DE123456789"):
            self.assertIn(erwartet, text)
        self.assertTrue(seiten[0].images)
        xml = (self.sp.ordner / "archiv" / nr / f"{nr}_XRechnung.xml").read_text("utf-8")
        self.assertIn("Zweitmarke UG", xml)

        # Storno behält Absender, auch wenn die Vorlage inzwischen gelöscht ist
        self.sp.vorlage_loeschen(vid)
        sid = self.sp.rechnung_speichern(kern.storno_entwurf(self.sp.rechnung(rid)))
        nr2, _ = erechnung.festschreiben(self.sp, sid)
        xml = (self.sp.ordner / "archiv" / nr2 / f"{nr2}_XRechnung.xml").read_text("utf-8")
        self.assertIn("Zweitmarke UG", xml)

    def test_nur_eine_standardvorlage(self):
        for name in ("A", "B"):
            self.sp.vorlage_speichern({**kern.VORLAGE_STANDARD, "name": name, "standard": True})
        self.assertEqual([v["name"] for v in self.sp.vorlagen() if v["standard"]], ["B"])

    def test_version_steht_im_aenderungsprotokoll(self):
        from version import VERSION
        protokoll = (kern.BASIS / "CHANGELOG.md").read_text("utf-8")
        self.assertIn(f"\n## {VERSION} ", protokoll)

    def test_update_vergleich(self):
        import update
        seite = update.SEITE + "tag/v1.2.0"
        self.assertEqual(update.auswerten({"tag_name": "v1.2.0", "html_url": seite}, "1.0.0"),
                         update.Neu("1.2.0", seite))
        # Programmdateien nur aus den Releases des eigenen Repos
        paket = update.SEITE + "download/v1.2.0/E-Rechnung.zip"
        neu = update.auswerten({"tag_name": "v1.2.0", "html_url": seite, "assets": [
            {"name": "E-Rechnung.zip", "browser_download_url": paket},
            {"name": "E-Rechnung.zip.sha256", "browser_download_url": "https://boese.example/x"}]}, "1.0.0")
        self.assertEqual((neu.zip, neu.summe), (paket, ""))
        self.assertIsNone(update.auswerten({"tag_name": "v1.0.0", "html_url": seite}, "1.0.0"))
        with self.assertRaises(kern.Fehler):
            update.auswerten({"tag_name": "v9.0.0", "html_url": "https://boese.example/x"}, "1.0.0")

    def test_update_ersetzt_nur_nach_bestandener_pruefung(self):
        import update
        programm = self.ordner / "programm"
        (programm / "daten").mkdir(parents=True)
        (programm / "daten" / "daten.db").write_bytes(b"echt")
        (programm / "app.py").write_text("alt")
        puffer = io.BytesIO()
        with zipfile.ZipFile(puffer, "w") as z:
            for name, inhalt in (("app.py", "neu"), ("start.bat", "x"), ("requirements.txt", "x"),
                                 ("version.py", 'VERSION = "9.0.0"'), ("daten/daten.db", "fremd")):
                z.writestr(name, inhalt)
        paket = puffer.getvalue()
        dateien = {"zip": paket, "summe": hashlib.sha256(paket).hexdigest().encode() + b"  E-Rechnung.zip"}
        falsch = {**dateien, "summe": b"0" * 64}
        neu = update.Neu("9.0.0", update.SEITE, "zip", "summe")
        for wer, holen, pruefen in ((neu, falsch.get, lambda *_: True), (neu, dateien.get, lambda *_: False),
                                    (neu._replace(version="9.1.0"), dateien.get, lambda *_: True)):
            with self.assertRaises(kern.Fehler):
                update.installiere(wer, programm, holen, pruefen)
            self.assertEqual((programm / "app.py").read_text(), "alt")
            self.assertFalse((programm / "start.bat").exists())
        (programm / ".git").mkdir()  # eine Arbeitskopie wird nie überschrieben
        with self.assertRaises(kern.Fehler):
            update.installiere(neu, programm, dateien.get, lambda *_: True)
        (programm / ".git").rmdir()
        update.installiere(neu, programm, dateien.get, lambda *_: True)
        self.assertEqual((programm / "app.py").read_text(), "neu")
        self.assertEqual((programm / "daten" / "daten.db").read_bytes(), b"echt")

    def test_update_mit_neuen_paketen_prueft_in_eigener_umgebung(self):
        import update
        alt, neu = self.ordner / "alt", self.ordner / "neu"
        for ordner, pakete in ((alt, "a==1"), (neu, "a==2")):
            ordner.mkdir()
            (ordner / "requirements.txt").write_text(pakete)
        befehle = []
        with mock.patch.object(update.subprocess, "run", lambda b, **_: befehle.append(b)):
            self.assertFalse(update.startet(neu, alt))  # ohne Selbsttestbericht: nicht bestanden
        self.assertEqual([b[2] for b in befehle][:2], ["venv", "pip"])
        self.assertNotEqual(befehle[2][0], update.sys.executable)

    def test_datenordner_im_programm_oder_unter_appdata(self):
        programm, appdata = self.ordner / "programm", self.ordner / "appdata"
        programm.mkdir()
        with mock.patch.object(kern, "BASIS", programm), \
                mock.patch.dict("os.environ", {"APPDATA": str(appdata)}):
            self.assertEqual(kern.datenordner(), appdata / "E-Rechnung")
            (programm / "daten").mkdir()  # ein vorhandener Stand hat Vorrang
            self.assertEqual(kern.datenordner(), programm / "daten")

    def test_speicherorte_verschieben_loescht_nur_eigene_dateien(self):
        rid, nr, alt = self.lauf([position()])
        kid = self.sp.rechnung(rid)["kunde_id"]
        aid = self.sp.angebot_speichern({**kern.neues_angebot(kid), "positionen": [position()]})
        angebotsnummer = angebot.erstellen(self.sp, aid)
        fremd = self.sp.archiv / "urlaub.txt"
        fremd.write_text("gehört nicht zum Programm")
        alte_db, altes_archiv = self.sp.ordner / "daten.db", self.sp.archiv
        ziel = self.ordner / "verschoben"
        neu = kern.umziehen(self.sp, ziel, ziel / "archiv", self.ordner / "einstellungen.json",
                            verschieben=True)
        self.sp = neu  # wird in tearDown geschlossen
        self.assertEqual(neu.reste, [])
        self.assertFalse(alte_db.exists())
        self.assertFalse(alt.exists())
        self.assertFalse((altes_archiv / "Angebote").exists())
        self.assertTrue(fremd.is_file())
        self.assertTrue((ziel / "archiv" / nr / f"{nr}_ZUGFeRD.pdf").is_file())
        self.assertTrue(angebot.datei(neu, angebotsnummer).is_file())
        self.assertEqual(neu.rechnung(rid)["nummer"], nr)

    def test_startnummer_fuer_storno_und_angebot(self):
        jahr = date.today().year
        kreis = lambda format, start: {"format": format, "start": start, "jahr": jahr}
        self.sp.nummernkreise_speichern(kreis(kern.NUMMERNFORMAT, 5), kreis(kern.STORNOFORMAT, 40),
                                        kreis(kern.ANGEBOTSFORMAT, 700))
        self.assertEqual(self.sp.naechste_nummer(jahr), f"RE-{jahr}-0005")
        self.assertEqual(self.sp.naechste_nummer(jahr, storno=True), f"ST-{jahr}-0040")
        self.assertEqual(self.sp.naechste_angebotsnummer(jahr), f"AN-{jahr}-0700")
        self.assertEqual(self.sp.naechste_angebotsnummer(jahr + 1), f"AN-{jahr + 1}-0001")

    def test_pruefbericht_nennt_geprueftes_und_ungeprueftes(self):
        _, nr, ordner = self.lauf([position()])
        pdf = pruefung.pruefe_datei(ordner / f"{nr}_ZUGFeRD.pdf")
        self.assertEqual([(z, t.split(" (")[0]) for z, t, _ in pdf["schritte"]], [
            ("ok", "Datei und Format"), ("ok", "Aufbau"), ("ok", "Regeln der europäischen Norm EN 16931"),
            ("offen", "Deutsche XRechnung-Regeln"), ("ok", "Einbettung im PDF")])
        text = pruefung.bericht(ordner / f"{nr}_ZUGFeRD.pdf", pdf)
        for erwartet in ("BESTANDEN", "✔ Aufbau", "Nicht geprüft", "Sichtbare Seite", "Echtheit"):
            self.assertIn(erwartet, text)
        xml = pruefung.pruefe_datei(ordner / f"{nr}_XRechnung.xml")
        self.assertIn("ok", [z for z, t, _ in xml["schritte"] if t.startswith("Deutsche")])
        self.assertNotIn("Sichtbare Seite", pruefung.bericht("x.xml", xml))
        kaputt = self.ordner / "kaputt.xml"
        kaputt.write_bytes((ordner / f"{nr}_XRechnung.xml").read_bytes().replace(
            b"ram:GrandTotalAmount", b"ram:Unbekannt"))
        zustaende = [z for z, _, _ in pruefung.pruefe_datei(kaputt)["schritte"]]
        self.assertEqual(zustaende, ["ok", "fehler", "offen"])  # Regeln dann nicht ausgeführt

    def test_speicherorte_wechseln(self):
        _, nr, _ = self.lauf([position()])
        basis = Path(tempfile.mkdtemp()).resolve()
        datei = basis / "einstellungen.json"
        db, rechnungen = basis / "db", basis / "belege"
        neu = kern.umziehen(self.sp, db, rechnungen, datei)
        try:
            self.assertEqual(neu.rechnungen()[0]["nummer"], nr)
            self.assertTrue((rechnungen / nr / f"{nr}_XRechnung.xml").is_file())
            self.assertTrue((self.sp.archiv / nr).is_dir())  # der alte Stand bleibt
            self.assertEqual(kern.orte(datei), (db, rechnungen))
            # abweichende Datei am Ziel: nichts wird überschrieben oder umgestellt
            anderes = basis / "anderes"
            (anderes / nr).mkdir(parents=True)
            (anderes / nr / "sha256.txt").write_text("fremd", encoding="utf-8")
            with self.assertRaises(kern.Fehler):
                kern.umziehen(neu, db, anderes, datei)
            self.assertEqual(list(anderes.rglob("*.pdf")), [])
            self.assertEqual(kern.orte(datei), (db, rechnungen))
            # fehlender Ort darf keine leere Datenbank erzeugen
            kern.orte_speichern(basis / "weg", basis / "weg" / "archiv", datei)
            with self.assertRaises(kern.Fehler):
                kern.orte(datei)
            self.assertFalse((basis / "weg").exists())
        finally:
            neu.db.close()
            for f in basis.rglob("*"):
                if f.is_file():
                    f.chmod(stat.S_IWRITE | stat.S_IREAD)
            shutil.rmtree(basis)

    def test_vorhandene_rechnung_wird_nicht_ueberschrieben(self):
        (self.sp.archiv / f"RE-{date.today().year}-0001").mkdir()
        (self.sp.archiv / f"RE-{date.today().year}-0001" / "sha256.txt").write_text("alt", encoding="utf-8")
        with self.assertRaises(kern.Fehler):
            self.lauf([position()])
        self.assertIsNone(self.sp.rechnungen()[0]["nummer"])

    def test_beispieldaten(self):
        self.sp.beispieldaten()
        self.sp.firma_speichern(FIRMA)
        self.assertEqual(len(self.sp.kunden()), 3)
        self.assertTrue(self.sp.vorlage()["standard"])
        self.assertEqual(len(self.sp.artikel()), 3)
        test = next(v for v in self.sp.vorlagen() if v["name"] == "Testvorlage")
        r = kern.neue_rechnung(self.sp.kunden()[0]["id"])
        r.update(vorlage_id=test["id"], positionen=[  # aus den Beispielartikeln
            {**{s: a[s] for s in ("text", "preis", "einheit", "satz")}, "menge": "1"} for a in self.sp.artikel()])
        erechnung.festschreiben(self.sp, self.sp.rechnung_speichern(r))
        for k in self.sp.kunden():  # jeder Beispielkunde ergibt eine gültige Rechnung
            r = kern.neue_rechnung(k["id"])
            r["positionen"] = [position()]
            rid = self.sp.rechnung_speichern(r)
            erechnung.festschreiben(self.sp, rid)
        with self.assertRaises(kern.Fehler):
            self.sp.kunde_loeschen(k["id"])
        frei = self.sp.kunde_speichern(dict(KUNDE))
        self.sp.kunde_loeschen(frei)
        self.assertEqual(len(self.sp.kunden()), 3)

    def test_artikel(self):
        a = {"nummer": "A1", "text": "Beratung", "einheit": "Stunde", "preis": "95,50", "satz": "19"}
        aid = self.sp.artikel_speichern(a)
        self.sp.artikel_speichern({**a, "id": aid, "preis": "99"})
        self.assertEqual([x["preis"] for x in self.sp.artikel()], ["99"])
        for falsch in ({"text": " "}, {"preis": "abc"}, {"preis": "-1"}):
            with self.assertRaises(kern.Fehler):
                self.sp.artikel_speichern({**a, **falsch})
        self.sp.artikel_loeschen(aid)
        self.assertEqual(self.sp.artikel(), [])

    def test_dateipruefung(self):
        _, nr, ordner = self.lauf([position()])
        for name in (f"{nr}_XRechnung.xml", f"{nr}_ZUGFeRD.pdf"):
            e = pruefung.pruefe_datei(ordner / name)
            self.assertEqual((e["status"], e["fehler"]), ("ok", []), name)
        xml = (ordner / f"{nr}_XRechnung.xml").read_bytes()

        def pruefe(inhalt):
            datei = self.ordner / "fremd"
            datei.write_bytes(inhalt)
            return pruefung.pruefe_datei(datei)

        summe = xml.replace(b">2975.00</ram:GrandTotalAmount>", b">1.00</ram:GrandTotalAmount>")
        self.assertEqual(pruefe(summe)["status"], "fehler")
        schema = xml.replace(b"ram:GrandTotalAmount", b"ram:Unsinn")
        self.assertIn("XML-Schema", pruefe(schema)["fehler"][0])
        dtd = xml.replace(b"?>", b'?><!DOCTYPE x [<!ENTITY a "b">]>', 1)
        self.assertIn("DOCTYPE", pruefe(dtd)["fehler"][0])
        for kaputt in (b"kein xml", b"<a/>", b""):
            self.assertEqual(pruefe(kaputt)["status"], "fehler")
        ubl = b'<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"/>'
        self.assertIn("XML-Schema", pruefe(ubl)["fehler"][0])
        leer = io.BytesIO()
        w = PdfWriter()
        w.add_blank_page(100, 100)
        w.write(leer)
        self.assertIn("keine eingebettete", pruefe(leer.getvalue())["fehler"][0])

    def test_suche(self):
        kunden = [{"name": "Müller Bau GmbH", "ort": "Köln", "referenz": "K-7"},
                  {"name": "Bauhaus Müller", "ort": "Bonn"}, {"name": "Schmidt AG", "ort": "Berlin"}]
        namen = lambda text: [k["name"] for k in kern.suchen(kunden, text, kern.KUNDE_SUCHFELDER)]
        self.assertEqual(namen("Mü"), [k["name"] for k in kunden])  # noch kein Filter
        self.assertEqual(namen("MÜL"), ["Müller Bau GmbH", "Bauhaus Müller"])  # Anfang zuerst
        self.assertEqual(namen("bau"), ["Bauhaus Müller", "Müller Bau GmbH"])
        self.assertEqual(namen("müller köln"), ["Müller Bau GmbH"])
        self.assertEqual(namen("k-7"), ["Müller Bau GmbH"])
        self.assertEqual(namen("xyz"), [])
        artikel = [{"text": "Montage", "nummer": "A-100"}, {"text": "Anfahrt"}]
        self.assertEqual(kern.suchen(artikel, "a-100", kern.ARTIKEL_SUCHFELDER), artikel[:1])

    def test_alter_datenordner_wird_uebernommen(self):
        with tempfile.TemporaryDirectory() as t:
            alt, neu = Path(t) / "Rechnungsprogramm", Path(t) / "E-Rechnung"
            self.assertEqual(kern.uebernehmen(alt, neu), neu)  # Erstinstallation
            alt.mkdir()
            (alt / "daten.db").write_bytes(b"x")
            (alt / "einstellungen.json").write_text(json.dumps({"archiv": str(alt / "r")}), "utf-8")
            self.assertEqual(kern.uebernehmen(alt, neu), alt)  # Pfad zeigt in den alten Ordner
            (alt / "einstellungen.json").write_text("{}", "utf-8")
            self.assertEqual(kern.uebernehmen(alt, neu), neu)
            self.assertEqual((neu / "daten.db").read_bytes(), b"x")
            self.assertFalse(alt.exists())

    def test_verfaelschtes_storno_wird_abgelehnt(self):
        self.sp.firma_speichern(FIRMA)
        r = kern.neue_rechnung(self.sp.kunde_speichern(dict(KUNDE)))
        r["positionen"] = [position()]
        rid = self.sp.rechnung_speichern(r)
        erechnung.festschreiben(self.sp, rid)
        anderer = self.sp.kunde_speichern({**KUNDE, "name": "Andere GmbH", "referenz": ""})
        entwurf = kern.storno_entwurf(self.sp.rechnung(rid))
        sid = self.sp.rechnung_speichern(entwurf)
        for feld, wert in (("kunde_id", anderer), ("positionen", [position(preis="999,00")]),
                           ("leistungsdatum", "01.01.2020")):
            self.sp.rechnung_speichern({**entwurf, "id": sid, feld: wert})
            with self.assertRaisesRegex(kern.Fehler, "weicht von"):
                erechnung.festschreiben(self.sp, sid)
        self.assertIsNone(self.sp.rechnung(sid)["nummer"])
        self.sp.rechnung_speichern({**entwurf, "id": sid})
        erechnung.festschreiben(self.sp, sid)
        zweites = self.sp.rechnung_speichern(kern.storno_entwurf(self.sp.rechnung(rid)))
        with self.assertRaisesRegex(kern.Fehler, "bereits storniert"):
            erechnung.festschreiben(self.sp, zweites)

    def test_aktionen_nach_status_und_zahlung_nach_storno(self):
        self.sp.firma_speichern(FIRMA)
        r = kern.neue_rechnung(self.sp.kunde_speichern(dict(KUNDE)))
        r["positionen"] = [position()]
        rid = self.sp.rechnung_speichern(r)

        def aktionen(i, bezahlt=False):
            return kern.rechnung_aktionen(self.sp.rechnung(i), self.sp.rechnungen(), bezahlt)

        self.assertEqual(aktionen(rid), {"oeffnen", "loeschen", "festschreiben", "duplizieren"})
        erechnung.festschreiben(self.sp, rid)
        fertig = {"oeffnen", "export", "ordner", "duplizieren"}
        self.assertEqual(aktionen(rid), fertig | {"bezahlt", "stornieren"})
        self.sp.zahlung_speichern(rid, "01.02.2026")
        sid = self.sp.rechnung_speichern(kern.storno_entwurf(self.sp.rechnung(rid)))
        self.assertEqual(aktionen(sid), {"oeffnen", "loeschen", "festschreiben"})
        self.assertNotIn("stornieren", aktionen(rid, True))  # Storno-Entwurf liegt schon vor
        erechnung.festschreiben(self.sp, sid)
        self.assertEqual(aktionen(rid, True), fertig | {"zuruecknehmen"})
        self.assertEqual(aktionen(sid), {"oeffnen", "export", "ordner"})
        with self.assertRaises(kern.Fehler):
            self.sp.zahlung_speichern(rid, "01.03.2026")
        self.sp.zahlung_speichern(rid, None)
        self.assertEqual(self.sp.zahlungen(), {})

    def test_reverse_charge(self):
        eu = {**KUNDE, "land": "AT", "ustid": "ATU12345678"}
        self.sp.firma_speichern(FIRMA)
        r = kern.neue_rechnung(self.sp.kunde_speichern(dict(eu)))
        r["positionen"] = [position(satz="0")]
        nr, hinweise = erechnung.festschreiben(self.sp, self.sp.rechnung_speichern(r))
        ordner = self.sp.archiv / nr
        xml = (ordner / f"{nr}_XRechnung.xml").read_text("utf-8")
        for erwartet in (">AE<", "VATEX-EU-AE", ">AT<", ">2500.00</ram:GrandTotalAmount>"):
            self.assertIn(erwartet, xml)
        text = PdfReader(ordner / f"{nr}_ZUGFeRD.pdf").pages[0].extract_text()
        for erwartet in ("Reverse Charge", "Österreich", "ATU12345678"):
            self.assertIn(erwartet, text)
        for kunde in (KUNDE, {**eu, "ustid": ""}, {**eu, "land": "FR"}):
            with self.assertRaises(kern.Fehler):
                kern.pruefe({**r, "kleinunternehmer": False}, FIRMA, kunde)

    def test_kundennummer_einmalig(self):
        kid = self.sp.kunde_speichern(dict(KUNDE))
        with self.assertRaises(kern.Fehler):
            self.sp.kunde_speichern({**KUNDE, "name": "Andere", "referenz": " k-100 "})
        self.sp.kunde_speichern({**KUNDE, "id": kid})  # sich selbst ändern geht
        for name in ("Ohne 1", "Ohne 2"):
            self.sp.kunde_speichern({**KUNDE, "name": name, "referenz": ""})

    def test_mobilnummer_logo_und_zahlungsziel(self):
        from PIL import Image
        import pdf
        bild = self.ordner / "logo.png"
        Image.new("RGB", (300, 100), "red").save(bild)
        firma = {**FIRMA, "telefon": "", "mobil": "0170 1", "fax": "030 9", "logo": pdf.lade_logo(bild)}
        _, nr, ordner = self.lauf([position()], firma)
        self.assertIn("0170 1", (ordner / f"{nr}_XRechnung.xml").read_text("utf-8"))
        seite = PdfReader(ordner / f"{nr}_ZUGFeRD.pdf").pages[0]
        self.assertTrue(seite.images)
        self.assertIn("Fax 030 9", seite.extract_text())
        self.assertEqual(kern.faellig_am("26.12.2026", 14), "09.01.2027")
        self.assertEqual(kern.zahlungsziel("26.12.2026", "25.01.2027"), 30)
        self.assertIsNone(kern.zahlungsziel("26.12.2026", "01.01.2027"))
        self.assertIsNone(kern.zahlungsziel("26.12.", "01.01.2027"))

    def test_vorlagenauswahl(self):
        for name, standard in (("Zweite", False), ("Haupt", True), ("Zweite", False)):
            self.sp.vorlage_speichern({**kern.VORLAGE_STANDARD, "name": name, "standard": standard})
        auswahl = kern.vorlagen_auswahl(self.sp.vorlagen())
        self.assertEqual(list(auswahl), ["Haupt (Standardvorlage)", "Zweite", "Zweite (2)"])
        self.assertIsNone(auswahl["Haupt (Standardvorlage)"])
        self.assertEqual(list(kern.vorlagen_auswahl([])), ["Eingebaut (Standardvorlage)"])

    def test_vorschau_eines_unfertigen_entwurfs(self):
        import vorschau
        r = kern.neue_rechnung()
        r["datum"] = "26.12."  # noch beim Tippen
        daten = vorschau.entwurf_pdf(r, {"name": "Nur Name"}, None, kern.VORLAGE_STANDARD, False)
        self.assertIn("Kunde wählen", PdfReader(io.BytesIO(daten)).pages[0].extract_text())
        r["positionen"] = [position("Neue Leistung")]
        daten = vorschau.entwurf_pdf(r, FIRMA, KUNDE, kern.VORLAGE_STANDARD, False)
        self.assertIn("Neue Leistung", PdfReader(io.BytesIO(daten)).pages[0].extract_text())
        self.assertEqual(vorschau.seitenbilder(daten, 300)[0].width, 300)

    def test_fruehere_klassische_vorlage_bleibt_nutzbar(self):
        self.sp.firma_speichern(FIRMA)
        vid = self.sp.vorlage_speichern({**KLASSISCH, "unterzeile": "Beispielhandwerk",
                                         "leistungen": "Fenster und Türen"})
        r = kern.neue_rechnung(self.sp.kunde_speichern(dict(KUNDE)))
        r.update(vorlage_id=vid, betreff="Arbeiten am Beispielobjekt",
                 freitext="Sehr geehrter Herr Beispiel,\n\nwir haben die Musterteile eingebaut.",
                 positionen=[position("Material", "1", "200"), position("Arbeitszeit", "6", "45")])
        nr, hinweise = erechnung.festschreiben(self.sp, self.sp.rechnung_speichern(r))
        ordner = self.sp.archiv / nr
        text = PdfReader(ordner / f"{nr}_ZUGFeRD.pdf").pages[0].extract_text()
        self.assertNotIn("stil", self.sp.vorlage(vid))  # es gibt nur noch eine Gestaltung
        for erwartet in ("Arbeiten am Beispielobjekt", "Herr Beispiel", "Beispielhandwerk",
                         "Fenster", "200,00", "6 Stunde", "470,00", "89,30", "559,30",
                         f"Rechnung Nr. {nr}", "Leistungsdatum", "DE123456789", "IBAN"):
            self.assertIn(erwartet, text)
        self.assertNotIn("Damen und Herren", text)  # Freitext ersetzt die Einleitung
        xml = (ordner / f"{nr}_XRechnung.xml").read_text("utf-8")
        self.assertIn("Arbeiten am Beispielobjekt", xml)
        self.assertIn("wir haben die Musterteile eingebaut", xml)

    def test_nummernkreis(self):
        jahr = date.today().year
        self.assertEqual(self.sp.naechste_nummer(jahr), f"RE-{jahr}-0001")
        self.sp.einstellung_speichern("nummernkreis", {"format": "{NNN}{JJJJ}", "start": 9, "jahr": jahr})
        _, nr, ordner = self.lauf([position()])
        self.assertEqual(nr, f"009{jahr}")
        self.assertTrue((ordner / f"{nr}_XRechnung.xml").is_file())
        self.assertEqual(self.sp.naechste_nummer(jahr), f"010{jahr}")
        self.assertEqual(self.sp.naechste_nummer(jahr + 1), f"001{jahr + 1}")  # neues Jahr
        ohne_jahr = {"format": "R{NNNN}", "start": 500, "jahr": 2000}
        self.assertEqual(self.sp.naechste_nummer(jahr, ohne_jahr), "R0500")
        for falsch in ("RE-{JJJJ}", "{NN}{NN}", "a/{NNN}", "..\\{NNN}", "{NNN}.", "{MM}{NNN}"):
            with self.assertRaises(kern.Fehler, msg=falsch):
                kern.nummernmuster(falsch)

    def test_sicherung_und_wiederherstellung(self):
        import sicherung
        import zipfile
        self.assertEqual(sicherung.hinweis(self.sp), "")  # ohne Rechnungen keine Erinnerung
        _, nr, _ = self.lauf([position()])
        self.assertIn("noch keine", sicherung.hinweis(self.sp))
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            datei = sicherung.sichern(self.sp, t)
            self.assertEqual(sicherung.hinweis(self.sp), "")
            self.assertIn("20 Tage", sicherung.hinweis(self.sp, date.today() + timedelta(days=20)))
            with self.assertRaises(kern.Fehler):
                sicherung.sichern(self.sp, self.sp.archiv)
            neu = t / "neu"
            sicherung.wiederherstellen(datei, neu)
            sp = kern.Speicher(neu)
            self.assertEqual(sp.rechnungen()[0]["nummer"], nr)
            sp.db.close()
            self.assertTrue((neu / "archiv" / nr / f"{nr}_ZUGFeRD.pdf").is_file())
            with self.assertRaises(kern.Fehler):  # nie über vorhandene Daten
                sicherung.wiederherstellen(datei, neu)
            # veränderte Rechnung oder Ausbruch aus dem Zielordner: nichts wird entpackt
            for name, inhalt in ((f"archiv/{nr}/{nr}_XRechnung.xml", b"<x/>"), ("archiv/../../boese", b"x")):
                kaputt = t / "kaputt.zip"
                with zipfile.ZipFile(datei) as alt, zipfile.ZipFile(kaputt, "w") as z:
                    for n in alt.namelist():
                        if n != name:
                            z.writestr(n, alt.read(n))
                    z.writestr(name, inhalt)
                with self.assertRaises(kern.Fehler, msg=name):
                    sicherung.wiederherstellen(kaputt, t / "leer")
                self.assertFalse((t / "leer").exists())
            for f in neu.rglob("*"):
                if f.is_file():
                    f.chmod(stat.S_IWRITE | stat.S_IREAD)

    def test_zahlungsstatus(self):
        rid, nr, _ = self.lauf([position()])
        r = self.sp.rechnung(rid)
        faellig = kern.datum(r["faellig"])
        self.assertEqual(kern.rechnungsstatus(r, None, set(), faellig), "offen")
        self.assertEqual(kern.rechnungsstatus(r, None, set(), faellig + timedelta(days=1)), "überfällig")
        self.sp.zahlung_speichern(rid, "01.02.2026")
        self.assertEqual(kern.rechnungsstatus(r, self.sp.zahlungen()[rid], set()), "bezahlt am 01.02.2026")
        self.assertEqual(self.sp.rechnung(rid), r)  # die Rechnung selbst bleibt unverändert
        self.sp.zahlung_speichern(rid, None)
        self.assertEqual(self.sp.zahlungen(), {})
        with self.assertRaises(kern.Fehler):
            self.sp.zahlung_speichern(rid, "morgen")
        entwurf = self.sp.rechnung_speichern(kern.neue_rechnung(r["kunde_id"]))
        with self.assertRaises(kern.Fehler):
            self.sp.zahlung_speichern(entwurf, "01.02.2026")
        erechnung.festschreiben(self.sp, self.sp.rechnung_speichern(kern.storno_entwurf(r)))
        stornierte = kern.stornierte_nummern(self.sp.rechnungen())
        self.assertEqual(kern.rechnungsstatus(r, None, stornierte),
                         f"storniert durch ST-{date.today().year}-0001")
        with self.assertRaises(kern.Fehler):
            self.sp.zahlung_speichern(rid, "01.02.2026")

    def test_mehrzeilige_position(self):
        _, nr, ordner = self.lauf([{**position(), "text": "Bad sanieren\nFliesen entfernen\nneu verfugen"}])
        xml = (ordner / f"{nr}_XRechnung.xml").read_text("utf-8")
        self.assertIn("<ram:Name>Bad sanieren</ram:Name>", xml)
        self.assertIn("<ram:Description>Fliesen entfernen\nneu verfugen</ram:Description>", xml)
        text = PdfReader(ordner / f"{nr}_ZUGFeRD.pdf").pages[0].extract_text()
        self.assertIn("neu verfugen", text)
        self.assertEqual(kern.einzeilig("a\n\n b "), "a / b")

    def test_duplikat(self):
        rid, _, _ = self.lauf([position()])
        original = self.sp.rechnung(rid)
        original["datum"], original["faellig"] = "01.01.2026", "31.01.2026"
        neu = kern.duplikat(original)
        self.assertNotIn("id", neu)
        self.assertNotIn("nummer", neu)
        self.assertEqual(neu["datum"], f"{date.today():%d.%m.%Y}")
        self.assertEqual(neu["faellig"], kern.faellig_am(neu["datum"], 30))
        neu["positionen"][0]["text"] = "anders"
        self.assertNotEqual(original["positionen"][0]["text"], "anders")
        with self.assertRaises(kern.Fehler):
            kern.duplikat(kern.storno_entwurf(original))

    def test_angebot(self):
        import angebot
        rid, _, _ = self.lauf([position()])
        kunde_id = self.sp.rechnung(rid)["kunde_id"]
        a = kern.neues_angebot(kunde_id)
        a["positionen"] = [position()]
        aid = self.sp.angebot_speichern(a)
        nr = angebot.erstellen(self.sp, aid)
        self.assertEqual(nr, f"AN-{date.today().year}-0001")
        text = " ".join(PdfReader(angebot.datei(self.sp, nr)).pages[0].extract_text().split())
        self.assertIn("Angebot", text)
        self.assertIn("gültig bis", text)
        for falsch in ("Zahlbar", "Leistungsdatum", "Fällig"):
            self.assertNotIn(falsch, text)
        fertig = self.sp.angebot(aid)
        with self.assertRaises(kern.Fehler):
            self.sp.angebot_speichern(fertig)
        with self.assertRaises(kern.Fehler):
            self.sp.kunde_loeschen(kunde_id)
        self.assertEqual(angebot.status(fertig, self.sp.rechnungen()), "offen")
        self.assertEqual(angebot.status(fertig, [], date.today() + timedelta(days=31)), "abgelaufen")
        r = angebot.rechnung_aus(fertig)
        self.assertNotIn("art", r)
        entwurf = self.sp.rechnung_speichern(r)
        self.assertEqual(angebot.status(fertig, self.sp.rechnungen()), "Rechnung im Entwurf")
        nummer, _ = erechnung.festschreiben(self.sp, entwurf)
        self.assertEqual(angebot.status(fertig, self.sp.rechnungen()), f"Rechnung {nummer}")

    def test_freie_vorlage(self):
        import vorlagen
        info = {}
        vorlagen.vorschau_pdf(kern.VORLAGE_STANDARD, {}, info)
        b = info["bausteine"]
        b.append({"typ": "text", "x": 120, "y": 100, "b": 60, "text": "Gruß an {kunde}"})
        self.sp.vorlage_speichern({**kern.VORLAGE_STANDARD, "name": "Frei", "standard": True,
                                   "bausteine": b})
        _, nr, ordner = self.lauf([position()])
        text = PdfReader(ordner / f"{nr}_ZUGFeRD.pdf").pages[0].extract_text()
        for erwartet in ("Gruß an", nr, "Leistungsdatum", "Gesamtbetrag"):
            self.assertIn(erwartet, text)

    def test_bausteine_bleiben_auf_der_seite(self):
        b = [{"typ": "logo", "x": 20, "y": 12, "b": 45}, {"typ": "titel", "x": 20, "y": 92, "b": 170},
             {"typ": "positionen", "y": 112}]
        kern.baustein_setzen(b, 0, -50, 500)
        self.assertEqual((b[0]["x"], b[0]["y"]), (0, 107))  # über der Positionslinie
        kern.baustein_setzen(b, 2, 0, 10)
        self.assertEqual(b[2]["y"], 112)  # nie über den untersten Baustein
        kern.baustein_setzen(b, 0, 21.4, 30)
        self.assertEqual(b[0]["x"], 20)  # rastet am Rand ein
        kern.baustein_breite(b, 0, 999)
        self.assertEqual(b[0]["b"], 190)
        kern.baustein_hoehe(b, 0, 2, {}, 9)
        self.assertEqual(b[0]["h"], 9)  # nie niedriger als der Inhalt

    def test_automatische_anordnung_zeigt_leistungsangebot_nur_mit_text(self):
        import vorlagen
        for text, erwartet in (("", False), ("Fenster und Türen", True)):
            vorlage, info = {**kern.VORLAGE_STANDARD, "leistungen": text}, {}
            vorlagen.vorschau_pdf(vorlage, {}, info)
            self.assertEqual("leistungen" in [b["typ"] for b in info["bausteine"]], erwartet)
            self.assertEqual(vorlage["bausteine"], [])  # erst eine Änderung schreibt sie fest

    def test_jede_schrift_und_gestaltung_ergibt_ein_pdf(self):
        import io as _io
        import vorlagen
        schriften = pdf.vorhandene_schriften()
        self.assertIn("Arial", schriften)
        for name in schriften:
            with self.subTest(schrift=name):
                fmt = {"schrift": name, "kursiv": True, "unterstrichen": True, "farbe": "#aa2200"}
                vorlage = {**kern.VORLAGE_STANDARD, "textfarbe": "#003366", "schlusstext": "Bis bald",
                           "stile": {b: {**fmt, "groesse": "12", "grossbuchstaben": True}
                                     for b in kern.TEXTBEREICHE}}
                info = {}
                vorlagen.vorschau_pdf(vorlage, {}, info)
                vorlage["bausteine"] = [{**b, **fmt, "fett": False} if b["typ"] not in ("logo", "positionen")
                                        else b for b in info["bausteine"]]
                seite = PdfReader(_io.BytesIO(vorlagen.vorschau_pdf(vorlage, {}))).pages[0]
                inhalt = seite.extract_text()
                for erwartet in ("BIS BALD", "GESAMTBETRAG", "BESCHREIBUNG", "Beispielkunde AG"):
                    self.assertIn(erwartet, inhalt)
                benutzt = " ".join(str(f.get_object()["/BaseFont"])
                                   for f in seite["/Resources"]["/Font"].values())
                if name != "Arial":
                    self.assertGreater(len(set(benutzt.split())), 1, benutzt)

    def test_nummer_steht_als_platzhalter_in_der_ueberschrift(self):
        import io as _io
        import vorlagen
        vorlage = {**kern.VORLAGE_STANDARD, "titel": "Beleg {nummer} vom Haus"}
        text = PdfReader(_io.BytesIO(vorlagen.vorschau_pdf(vorlage, {}))).pages[0].extract_text()
        self.assertIn("Beleg RE-MUSTER-0001 vom Haus", text)

    def test_bausteine_rasten_buendig_ein(self):
        b = [{"typ": "anschrift", "x": 25, "y": 55, "b": 60}, {"typ": "text", "x": 100, "y": 80, "b": 40},
             {"typ": "positionen", "y": 112}]
        hoehen = {0: 14.2, 1: 5}
        linien = kern.baustein_setzen(b, 1, 26.2, 55.9, hoehen=hoehen)  # linke und obere Kante
        self.assertEqual((b[1]["x"], b[1]["y"]), (25, 55))
        self.assertEqual(linien, ([25], [55]))
        kern.baustein_setzen(b, 1, 44, 64, hoehen=hoehen)  # rechte und untere Kante
        self.assertAlmostEqual(b[1]["x"] + 40, 85)
        self.assertAlmostEqual(b[1]["y"] + 6, 69.2)
        self.assertEqual(kern.baustein_setzen(b, 1, 130, 30, hoehen=hoehen), ([], []))
        b[1]["x"] = 40
        self.assertEqual(kern.baustein_breite(b, 1, 46), ([85], []))
        self.assertEqual(b[1]["b"], 45)

    def pdf_text(self, daten):
        return "".join("".join(s.extract_text() for s in PdfReader(io.BytesIO(daten)).pages).split())

    def test_pdf_zeigt_alle_xml_angaben_auch_mit_kahler_vorlage(self):
        firma = {**FIRMA, "kontoinhaber": "Erika Treuhand", "steuernr": "12/345/67890"}
        r = {**kern.neue_rechnung(), "nummer": "RE-2", "kleinunternehmer": False,
             "positionen": [position(menge="1"), position("Buch", "1", "10", "7", "Stück")],
             "notiz": "", "storno_zu": {"nummer": "RE-1", "datum": "01.02.2026"}}
        for stil in (kern.VORLAGE_STANDARD, KLASSISCH):
            vorlage = {**stil, "kopf_adresse": False, "absenderzeile": False,
                       "fusszeile": ["Vielen Dank", "", ""]}
            dateien, _ = erechnung.erzeuge(r, firma, KUNDE, vorlage)
            text = self.pdf_text(dateien["RE-2_ZUGFeRD.pdf"])
            for wert in ("Muster&Söhne", "Hauptstr.1", "10115Berlin", "ErikaMuster", "030123456",
                         "rechnung@muster.example", "DE89370400440532013000", "COBADEFFXXX",
                         "ErikaTreuhand", "eingang@kunde.example", "StornozuRE-1", "vom01.02.2026", "gesamt",
                         "1Stunde"):
                with self.subTest(stil=stil["name"], wert=wert):
                    self.assertIn(wert, text)

    def test_vollstaendige_vorlage_bekommt_keine_ergaenzung(self):
        _, nr, ordner = self.lauf([position()])
        text = self.pdf_text((ordner / f"{nr}_ZUGFeRD.pdf").read_bytes())
        self.assertNotIn("Rechnungssteller:", text)
        self.assertEqual(text.count("COBADEFFXXX"), 1)

    def test_platzhalter_und_steuernummer_im_xml(self):
        r = {**kern.neue_rechnung(), "nummer": "RE-1", "kleinunternehmer": False,
             "positionen": [position()], "freitext": "Bitte {betrag} zu {nummer} zahlen."}
        xml = erechnung.baue_xml(r, {**FIRMA, "steuernr": "12/345/67890"}, KUNDE, "zugferd")
        self.assertIn("Bitte 2.975,00 € zu RE-1 zahlen.".encode(), xml)
        self.assertNotIn(b"12/345/67890", xml)  # neben der USt-IdNr. nicht nötig

    def test_einbettung_als_alternative(self):
        _, nr, ordner = self.lauf([position()])
        daten = (ordner / f"{nr}_ZUGFeRD.pdf").read_bytes()
        self.assertEqual(pruefung._beziehung(daten, "factur-x.xml"), "/Alternative")
        self.assertEqual(pruefung.pruefe_datei(ordner / f"{nr}_ZUGFeRD.pdf")["status"], "ok")
        alt = self.ordner / "alt.pdf"
        alt.write_bytes(facturx.generate_from_binary(
            daten, facturx.get_facturx_xml_from_pdf(daten)[1], flavor="factur-x", level="en16931",
            afrelationship="data"))
        ergebnis = pruefung.pruefe_datei(alt)
        self.assertEqual(ergebnis["status"], "fehler")
        self.assertIn("BR-HYBRID-11", ergebnis["fehler"][0])

    def test_pruefregeln_greifen(self):
        r = {**kern.neue_rechnung(), "nummer": "RE-1", "kleinunternehmer": False,
             "positionen": [position()]}
        xml = erechnung.baue_xml(r, {**FIRMA, "telefon": "1"}, KUNDE, "xrechnung")
        kaputt = xml.replace(b">2975.00</ram:GrandTotalAmount>", b">1.00</ram:GrandTotalAmount>")
        with self.assertRaises(kern.Fehler):
            erechnung.pruefe_xml(kaputt, "xrechnung")


if __name__ == "__main__":
    unittest.main()
