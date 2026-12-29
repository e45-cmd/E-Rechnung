"""Tests der Oberfläche mit erfundenen Daten in temporären Ordnern.

Braucht einen Bildschirm, es öffnen sich kurz Fenster. Keine Annahme über die Bildschirmgröße
(der Build-Rechner hat 1024 × 768)."""
import copy
import io
import json
import shutil
import sqlite3
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path
from unittest import mock

from pypdf import PdfReader

import angebot
import app
import dialoge
import fensterlage
import erechnung
import formatfelder
import kern
import testdialog
import kundendialog
import rechnungsdialog
import vorlagen


def position(text):
    return {"text": text, "menge": "1", "preis": "1", "satz": "19", "einheit": "Stück"}


class Oberflaeche(unittest.TestCase):
    def setUp(self):
        self.ordner = Path(tempfile.mkdtemp())
        self.sp = kern.Speicher(self.ordner)
        self.sp.beispieldaten()
        self.fragen, self.fehler = [], []
        for ziel, ersatz in (
                ("app.beim_start_oeffnen", lambda _: self.sp),  # nie die echten Daten anfassen
                ("fensterlage.DATEI", self.ordner / "fenster.json"),
                # Meldungsfenster würden den Testlauf anhalten
                ("meldung.showinfo", lambda *a, **k: None),
                ("meldung.askyesno", lambda *a, **k: self.fragen.append(a) or False),
                ("app.App.report_callback_exception", lambda _, *f: self.fehler.append(f[1]))):
            flicken = mock.patch(ziel, ersatz)
            flicken.start()
            self.addCleanup(flicken.stop)
        self.app = None
        self.start()

    def tearDown(self):
        self.beenden()
        self.sp.db.close()
        shutil.rmtree(self.ordner, ignore_errors=True)
        self.assertEqual(self.fehler, [], "Fehler in einem Ereignis der Oberfläche")

    def start(self):
        self.app = app.App()
        self.lauf()

    def beenden(self):
        if self.app:
            self.lauf()  # vorgemerkte Aufrufe abarbeiten
            self.app.destroy()
            self.app = None

    def lauf(self, sekunden=0.2):
        ende = time.time() + sekunden
        while time.time() < ende:
            self.app.update()
            time.sleep(0.02)

    def test_waehrung_je_artikel_und_beleg(self):
        self.sp.artikel_speichern({"text": "Lizenz", "preis": "10", "satz": "19", "einheit": "Stück",
                                   "waehrung": "CHF"})
        d = self.entwurf(["Beratung"])
        artikel = next(a for a in self.sp.artikel() if a["text"] == "Lizenz")
        self.assertIn("10 CHF", rechnungsdialog.artikel_beschriftung(artikel))
        d.artikel_gewaehlt(artikel)
        self.assertEqual(d.waehrung.get(), "Franken CHF")
        d.hinzu()  # „Nein“ auf die Rückfrage: alles bleibt, wie es war
        self.assertEqual((len(d.r["positionen"]), d.r.get("waehrung")), (1, None))
        with mock.patch("meldung.askyesno", lambda *a, **k: True):
            d.hinzu()
        self.lauf()
        self.assertEqual((len(d.r["positionen"]), d.r["waehrung"]), (2, "CHF"))
        self.assertIn("CHF", d.summe["text"])
        self.assertTrue(d.kursrahmen.winfo_children())
        d.kurs.set("0,95")
        self.assertEqual(d.r["kurs"], "0,95")

        d.tab.selection_set("0")  # auch nachträglich änderbar
        self.lauf()
        d.waehrung.set("Euro €")
        self.assertTrue(d.geaendert())
        with mock.patch("meldung.askyesno", lambda *a, **k: True):
            d.aendern()
        self.lauf()
        self.assertNotIn("waehrung", d.r)
        self.assertNotIn("kurs", d.r)
        self.assertFalse(d.kursrahmen.winfo_children())
        d.destroy()

    def test_hauptfenster_bleibt_neben_dem_entwurf_benutzbar(self):
        d = self.entwurf(["Beratung"])
        self.assertIsNone(self.app.grab_current())
        self.assertEqual(str(d.wm_transient()), "")  # sonst fehlen Minimieren und Maximieren
        self.assertEqual(d.resizable(), (True, True))
        d.iconify()
        self.lauf()
        d.hervorholen()
        self.assertEqual(d.state(), "normal")

        # Im Hauptfenster Angelegtes steht sofort im offenen Entwurf zur Wahl
        kid = self.sp.kunde_speichern({"name": "Neu GmbH", "ort": "Ulm"})
        self.sp.artikel_speichern({"text": "Frisch", "preis": "5", "satz": "19", "einheit": "Stück"})
        self.app.laden()
        self.assertIn(kid, [k["id"] for k in d.kunde.eintraege])
        self.assertIn("Frisch", [a["text"] for a in d.artikelwahl.eintraege])
        d.destroy()

    def test_offener_entwurf_ist_vor_dem_hauptfenster_geschuetzt(self):
        d = self.entwurf(["Beratung"])
        d.speichern(schliessen=False)
        self.app.rtab.selection_set(str(d.r["id"]))
        self.app.oeffnen()  # kein zweites Fenster zum selben Entwurf
        self.assertEqual(len(dialoge.offene_fenster(self.app)), 1)
        for aktion in (self.app.loeschen, self.app.abschliessen):
            with self.assertRaisesRegex(kern.Fehler, "geöffnet"):
                aktion()
        with self.assertRaisesRegex(kern.Fehler, "Bearbeitungsfenster"):
            dialoge.alle_geschlossen(self.app, "weitermachen")

        d.betreff.set("noch nicht gespeichert")
        self.app.beenden()  # „Nein“ auf „Änderungen verwerfen?“: alles bleibt offen
        self.assertTrue(d.winfo_exists())
        self.assertTrue(self.app.winfo_exists())
        d.destroy()

    def entwurf(self, texte="", kunde=True):
        r = kern.neue_rechnung(self.sp.kunden()[0]["id"] if kunde else None)
        r["positionen"] = [position(t) for t in texte]
        d = app.RechnungDialog(self.app, r)
        self.lauf(0.4)
        return d

    @staticmethod
    def texte(d):
        return "".join(p["text"] for p in d.r["positionen"])

    @staticmethod
    def knopf(d, name):
        leiste = d.nur_mit_auswahl[0].master
        return next(k for k in leiste.winfo_children() if k.cget("text") == name)

    @classmethod
    def knopf_im(cls, fenster, name):
        """Irgendwo im Fenster, auch in Unterrahmen."""
        def alle(w):
            for kind in w.winfo_children():
                yield kind
                yield from alle(kind)
        return next(w for w in alle(fenster) if w.winfo_class() == "TButton" and w.cget("text") == name)

    def waehle(self, d, zeile):
        d.tab.selection_set(str(zeile))
        self.lauf()

    # ---------- Positionen

    def test_vorhandene_position_aendern(self):
        d = self.entwurf("AB")
        self.assertTrue(self.knopf(d, "Änderung speichern").instate(["disabled"]))
        self.waehle(d, 1)
        self.assertEqual(d.p["text"].get(), "B")
        d.p["text"].set("neu")
        with self.assertRaises(kern.Fehler):  # nicht stillschweigend verwerfen
            d.speichern()
        self.knopf(d, "Änderung speichern").invoke()
        self.lauf()
        self.assertEqual(self.texte(d), "Aneu")
        self.assertEqual(d.p["text"].get(), "")

    def test_verschieben_per_knopf_behaelt_getipptes(self):
        d = self.entwurf("ABC")
        self.waehle(d, 0)
        d.p["text"].set("x")
        self.knopf(d, "↓ Nach unten").invoke()
        self.lauf()
        self.assertEqual((self.texte(d), d.index(), d.p["text"].get()), ("BAC", 1, "x"))

    def test_verschieben_durch_ziehen(self):
        d = self.entwurf("ABC")
        # Genug Platz für alle Zeilen, auch auf kleinen Bildschirmen
        d.freitext.config(height=1)
        d.notiz.config(height=1)
        d.geometry("1000x680+0+0")
        self.lauf(0.5)

        def maus(ereignis, zeile, **mehr):
            x, y, _, hoehe = d.tab.bbox(str(zeile))
            d.tab.event_generate(ereignis, x=x + 20, y=y + hoehe // 2, **mehr)
            self.lauf()

        maus("<ButtonPress-1>", 2)
        maus("<B1-Motion>", 0, state=256)
        maus("<ButtonRelease-1>", 0)
        self.assertEqual(self.texte(d), "CAB")

    def test_entwurf_speichert_reihenfolge(self):
        d = self.entwurf("AB")
        self.waehle(d, 1)
        d.schieben(-1)
        d.speichern()
        self.assertEqual([p["text"] for p in self.sp.rechnung(d.r["id"])["positionen"]], ["B", "A"])

    # ---------- Auswahlfeld

    def test_auswahlfeld_suchen_und_waehlen(self):
        d = self.entwurf(kunde=False)
        feld = d.kunde
        self.assertFalse(feld.offen())
        feld.umschalten()
        self.assertEqual(len(feld.treffer), len(self.sp.kunden()))
        self.assertIsNone(feld.wert_id)
        feld.text.set("testcaf")
        self.assertEqual(len(feld.treffer), 1)
        feld.uebernehmen()
        self.assertEqual(self.sp.kunde(feld.wert_id)["ort"], "Testdorf")
        self.assertFalse(feld.offen())
        feld.umschalten()
        d.summe.event_generate("<Button-1>")
        self.lauf()
        self.assertFalse(feld.offen(), "Klick daneben schließt")

    # ---------- Datum, Vorlage, Vorschau

    def test_zahlungsziel_folgt_dem_rechnungsdatum(self):
        d = self.entwurf()
        d.v["datum"].set("01.12.2026")
        self.assertEqual(d.v["faellig"].get(), "15.12.2026")
        d.v["faellig"].set("20.12.2026")
        self.assertEqual(d.ziel.get(), "Eigenes Datum")
        d.v["datum"].set("02.12.2026")
        self.assertEqual(d.v["faellig"].get(), "20.12.2026")

    def test_ohne_zahlungsziel(self):
        d = self.entwurf(["A"])
        d.ziel.set(app.OHNE_ZIEL)
        d.faellig_berechnen()
        d.v["datum"].set("01.12.2026")
        self.assertEqual(d.v["faellig"].get(), "")
        d.speichern()
        d = app.RechnungDialog(self.app, self.sp.rechnung(d.r["id"]))
        self.assertEqual(d.ziel.get(), app.OHNE_ZIEL)
        d.ziel.set("Eigenes Datum")
        with self.assertRaises(kern.Fehler):  # eigenes Datum, aber keines angegeben
            d.speichern()

    def test_arbeitskosten_je_position_und_rechnung(self):
        d = self.entwurf()
        d.p["text"].set("Montage")
        d.p["preis"].set("100")
        d.p["arbeit"].set("1")
        d.hinzu()
        self.assertEqual(d.r["positionen"][0]["arbeit"], "1")
        self.lauf(1.0)
        self.assertIn("Arbeitskosten", PdfReader(io.BytesIO(d.vorschau.daten)).pages[0].extract_text())
        d.lohn.set(False)
        d.lohn_geaendert()
        d.speichern()
        self.assertIs(self.sp.rechnung(d.r["id"])["lohnhinweis"], False)

    def test_schriftgroesse_eines_bausteins(self):
        d = vorlagen.VorlageDialog(self.app, self.sp.vorlagen()[0])
        self.lauf(0.6)
        i = next(n for n, b in enumerate(d.bausteine()) if b["typ"] == "anschrift")
        d.eigenschaft(i, "groesse", "16")
        self.lauf(0.6)
        self.assertEqual(d.sammeln()["bausteine"][i]["groesse"], "16")

    def test_anlage_beim_kunden_und_im_entwurf(self):
        datei = self.ordner / "Bescheinigung.pdf"
        datei.write_bytes(b"%PDF-1.4 test")
        k = kundendialog.KundeDialog(self.app, self.sp.kunden()[0])
        k.anlage_hinzu(datei)
        k.titel.set("Freistellung")
        k.speichern()
        kunde = self.sp.kunden()[0]
        self.assertEqual(kunde["anlagen"][0]["titel"], "Freistellung")
        d = self.entwurf(["A"])
        self.assertEqual(list(d.anlagenhaken), [kunde["anlagen"][0]["datei"]])
        d.anlagenhaken[kunde["anlagen"][0]["datei"]].set(False)
        d.anlagen_geaendert()
        d.speichern()
        self.assertEqual(self.sp.rechnung(d.r["id"])["ohne_anlagen"], [kunde["anlagen"][0]["datei"]])

    def test_testrechnung_anlegen_und_loeschen(self):
        self.sp.firma_speichern(vorlagen.MUSTERFIRMA)
        d = self.entwurf(["A"])
        d.test.set(True)
        d.test_geaendert()
        d.speichern()
        rid = d.r["id"]
        erechnung.festschreiben(self.sp, rid)
        self.app.laden()
        self.app.rtab.selection_set(str(rid))
        self.app.test_loeschen()
        self.lauf(0.4)
        dialog = next(w for w in self.app.winfo_children() if isinstance(w, testdialog.TestLoeschenDialog))
        self.assertIn("disabled", dialog.knopf.state())
        dialog.bestaetigung.set(dialog.nummer)
        dialog.grund.set("Probe")
        self.assertNotIn("disabled", dialog.knopf.state())
        dialog.loeschen()
        self.assertEqual(self.sp.rechnungen(), [])

    def test_bezug_zum_angebot_waehlen(self):
        self.sp.firma_speichern(vorlagen.MUSTERFIRMA)
        kunden = self.sp.kunden()
        a = kern.neues_angebot(kunden[0]["id"])
        a["positionen"] = [position("A")]
        aid = self.sp.angebot_speichern(a)
        nummer = angebot.erstellen(self.sp, aid)
        d = self.entwurf(["A"])
        self.assertEqual(d.bezug.get(), rechnungsdialog.KEIN_BEZUG)
        d.bezug.current(1)
        d.bezug_gewaehlt()
        self.assertEqual(d.r["angebot"]["nummer"], nummer)
        d.kunde.setzen(kunden[1]["id"])
        d.kunde_gewaehlt()
        self.assertNotIn("angebot", d.r)

    def test_vorschau_folgt_den_eingaben(self):
        d = self.entwurf()
        d.p["text"].set("Neue Leistung")
        d.p["preis"].set("5")
        d.hinzu()
        d.betreff.set("Mein Betreff")
        self.lauf(1.0)
        text = PdfReader(io.BytesIO(d.vorschau.daten)).pages[0].extract_text()
        self.assertIn("Neue Leistung", text)
        self.assertIn("Mein Betreff", text)
        self.assertTrue(d.vorschau.seiten)

    def test_standardvorlage_vorausgewaehlt(self):
        d = self.entwurf()
        self.assertEqual(d.vorlage.get(), "Standard (Standardvorlage)")

    # ---------- Fenster

    def test_dialog_oeffnet_beim_hauptfenster_nicht_links_oben(self):
        self.app.geometry("+200+100")
        self.lauf()
        # Großer Bildschirm vorgetäuscht, damit das Fenster nicht ins Bild gerückt werden muss
        for name, wert in (("winfo_screenwidth", 4000), ("winfo_screenheight", 3000)):
            flicken = mock.patch.object(app.RechnungDialog, name, lambda _, w=wert: w)
            flicken.start()
            self.addCleanup(flicken.stop)
        d = self.entwurf()
        x, y = d.anfangslage
        self.assertGreater(min(x, y), 0)
        self.assertTrue(d.geometry().endswith(f"+{x}+{y}"), d.geometry())

    def test_fenster_merken_lage_und_groesse(self):
        d = self.entwurf()
        d.geometry("900x600+60+40")
        self.app.geometry("880x610+30+20")
        self.lauf(0.4)
        d.destroy()
        self.beenden()
        self.sp.db.close()
        self.sp.db = sqlite3.connect(self.ordner / "daten.db")
        self.start()
        self.assertEqual(self.app.geometry(), "880x610+30+20")
        self.assertEqual(self.entwurf().geometry(), "900x600+60+40")

    def test_unveraenderte_groesse_wird_nicht_festgeschrieben(self):
        app.KundeDialog(self.app, {}).destroy()
        dialog = app.KundeDialog(self.app, {})
        self.lauf()
        dialog.destroy()
        self.lauf()
        gemerkt = json.loads(fensterlage.DATEI.read_text("utf-8"))["KundeDialog"]
        self.assertEqual(gemerkt[2:4], [0, 0])

    def test_speichern_knoepfe_bleiben_in_niedrigem_fenster_sichtbar(self):
        d = self.entwurf("ABCD")
        d.geometry("900x600+0+0")
        self.lauf(0.5)
        leiste = d.speicherknoepfe
        unterkante = leiste.winfo_rooty() + leiste.winfo_height() - d.winfo_rooty()
        self.assertGreater(leiste.winfo_height(), 20)
        self.assertLessEqual(unterkante, d.winfo_height())

    # ---------- Reiter

    def test_kontextmenues_und_rueckfrage_beim_loeschen(self):
        def eintraege(tabelle):
            menue = next(w for w in tabelle.winfo_children() if isinstance(w, tk.Menu))
            return menue, [menue.entrycget(i, "label") for i in range(menue.index("end") + 1)]

        menue, namen = eintraege(self.app.ktab)
        self.assertEqual(namen, ["Bearbeiten", "Löschen", "Neue Rechnung", "Neues Angebot"])
        self.assertEqual(eintraege(self.app.atab)[1], ["Bearbeiten", "Löschen"])
        self.assertEqual(eintraege(self.app.vtab)[1], ["Bearbeiten", "Duplizieren", "Löschen"])
        self.app.ktab.selection_set(self.app.ktab.get_children()[0])
        self.lauf()
        menue.invoke("Löschen")  # die Rückfrage wird mit Nein beantwortet
        self.assertEqual((len(self.fragen), len(self.sp.kunden())), (1, 3))

    def test_nummernkreis_einstellen(self):
        buch = next(w for w in self.app.winfo_children() if w.winfo_class() == "TNotebook")
        self.assertEqual([buch.tab(t, "text") for t in buch.tabs()][-2:], ["Protokoll", "Einstellungen"])
        abschnitte = self.app.einstellungen.innen.winfo_children()
        bloecke = [*abschnitte[0].winfo_children(), *abschnitte[1:]]
        self.assertEqual([b.cget("text") for b in bloecke],
                         ["Nummernkreise", "Sicherung", "Speicherorte", "Info und Updates"])
        rahmen = bloecke[0]
        felder = [w for w in rahmen.winfo_children() if w.winfo_class() == "TEntry"]
        felder[0].delete(0, "end")
        felder[0].insert(0, "X-{NNN}")
        felder[1].delete(0, "end")
        felder[1].insert(0, "7")
        next(w for w in rahmen.winfo_children() if w.winfo_class() == "TButton").invoke()
        self.assertEqual(self.sp.naechste_nummer(2030), "X-007")

    def test_einstellungen_rollen_wenn_das_fenster_klein_ist(self):
        buch = next(w for w in self.app.winfo_children() if w.winfo_class() == "TNotebook")
        buch.select(self.app.einstellungen)
        self.app.geometry("860x300")
        self.lauf(0.4)
        rollen = self.app.einstellungen
        self.assertTrue(rollen.rollbar())
        self.assertTrue(rollen.leiste.winfo_ismapped())
        rollen.innen.winfo_children()[-1].winfo_children()[0].event_generate("<MouseWheel>", delta=-120)
        self.lauf()
        self.assertGreater(rollen.flaeche.yview()[0], 0)

    def test_meldungen_haben_deutsche_knoepfe(self):
        import meldung
        gesehen = {}

        def klick(name):
            fenster = next(w for w in self.app.winfo_children() if isinstance(w, meldung.Meldung))
            gesehen["knoepfe"] = sorted(fenster.knoepfe)
            fenster.knoepfe[name].invoke()

        self.app.after(300, klick, "Nein")
        self.assertEqual(meldung.frage("T", "Frage?", ("Ja", "Nein")), "Nein")
        self.assertEqual(gesehen["knoepfe"], ["Ja", "Nein"])

    def test_sicherungshinweis_erscheint_und_verschwindet(self):
        self.assertFalse(self.app.sicherungshinweis.winfo_manager())
        with self.sp.db:
            self.sp.db.execute("INSERT INTO rechnungen(nummer, j) VALUES('T-1', ?)", (json.dumps(
                {**kern.neue_rechnung(), "kunde": {"name": "K"}, "kleinunternehmer": False}),))
        self.app.laden()
        self.assertTrue(self.app.sicherungshinweis.winfo_manager())
        import sicherung
        sicherung.sichern(self.sp, tempfile.mkdtemp())
        self.app.laden()
        self.assertFalse(self.app.sicherungshinweis.winfo_manager())

    def test_mehrzeilige_beschreibung_eingeben(self):
        d = self.entwurf()
        d.beschreibung.insert("1.0", "Erste Zeile\nZweite Zeile")
        d.p["preis"].set("5")
        self.lauf()
        d.hinzu()
        self.assertEqual(d.r["positionen"][0]["text"], "Erste Zeile\nZweite Zeile")
        self.assertEqual(d.tab.item("0", "values")[0], "Erste Zeile / Zweite Zeile")
        self.waehle(d, 0)
        self.assertEqual(d.beschreibung.get("1.0", "end-1c"), "Erste Zeile\nZweite Zeile")
        self.assertFalse(d.geaendert())

    def test_angebot_bis_bezahlte_rechnung(self):
        import angebot
        self.sp.firma_speichern({"name": "Probe GmbH", "strasse": "Weg 1", "plz": "1", "ort": "Ort",
                                 "ustid": "DE123456789", "kontakt": "K", "email": "a@b.example",
                                 "telefon": "1", "iban": "DE89370400440532013000"})
        ja = mock.patch("meldung.askyesno", lambda *a, **k: True)
        ja.start()
        self.addCleanup(ja.stop)
        a = kern.neues_angebot(self.sp.kunden()[0]["id"])
        a["positionen"] = [position("Leistung")]
        d = app.RechnungDialog(self.app, a)
        self.lauf(0.4)
        self.assertEqual(d.title(), "Angebotsentwurf")
        self.assertFalse(d.ziel.winfo_ismapped())
        d.abschliessen()
        self.lauf()
        tab = self.app.angebote_laden.tabelle
        self.assertEqual(tab.item(tab.get_children()[0], "values")[5], "offen")

        entwurf = angebot.rechnung_aus(self.sp.angebote()[0])
        d = app.RechnungDialog(self.app, entwurf)
        self.lauf(0.4)
        d.abschliessen()
        self.lauf()
        zeile = self.app.rtab.get_children()[0]
        self.assertEqual(self.app.rtab.item(zeile, "values")[4], "offen")
        self.assertIn("Offen: 1,19", self.app.offen["text"])
        self.app.rtab.selection_set(zeile)
        app.ZahlungDialog(self.app, int(zeile), None).speichern()
        self.assertTrue(self.app.rtab.item(zeile, "values")[4].startswith("bezahlt am"))
        self.assertEqual(self.app.offen["text"], "")

    def vorlage_dialog(self, **werte):
        import vorlagen
        d = vorlagen.VorlageDialog(self.app, {**copy.deepcopy(kern.VORLAGE_STANDARD), "name": "Neu", **werte})
        self.lauf(1.2)
        return d

    def test_knoepfe_folgen_dem_status_und_auswahl_bleibt(self):
        def an(text):
            return not self.knopf_im(self.app, text).instate(["disabled"])

        def neuer_entwurf():
            r = kern.neue_rechnung(self.sp.kunden()[0]["id"])
            r["positionen"] = [position("Arbeit")]
            return self.sp.rechnung_speichern(r)

        for text in ("Öffnen", "Festschreiben", "Stornieren", "Zahlung zurücknehmen"):
            self.assertFalse(an(text), text)
        rid = neuer_entwurf()
        self.app.laden()
        self.app.rtab.selection_set(str(rid))
        self.lauf()
        self.assertTrue(an("Festschreiben") and an("Entwurf löschen"))
        for text in ("Stornieren", "Als bezahlt markieren…", "Archivordner öffnen"):
            self.assertFalse(an(text), text)
        self.app.laden()
        self.assertEqual(self.app.rtab.selection(), (str(rid),))

    def test_schliessen_fragt_nur_bei_ungespeicherten_eingaben(self):
        d = app.KundeDialog(self.app, {})
        self.lauf()
        d.schliessen()
        self.assertFalse(d.winfo_exists())
        self.assertEqual(self.fragen, [])
        d = app.KundeDialog(self.app, {})
        d.v["name"].set("Neu")
        d.schliessen()  # die Rückfrage wird mit Nein beantwortet
        self.assertTrue(d.winfo_exists())
        self.assertEqual(len(self.fragen), 1)
        d.destroy()
        for dialog in (self.entwurf(["Arbeit"]), vorlagen.VorlageDialog(self.app, self.sp.vorlage())):
            self.lauf(0.6)
            dialog.schliessen()
            self.assertFalse(dialog.winfo_exists(), dialog)
        self.assertEqual(len(self.fragen), 1)

    def test_stornoentwurf_ist_gesperrt(self):
        r = kern.neue_rechnung(self.sp.kunden()[0]["id"])
        r["positionen"] = [position("Arbeit")]
        r["storno_zu"] = {"nummer": "RE-2026-0001", "datum": r["datum"], "firma": None, "vorlage": None}
        r["kleinunternehmer"] = False
        d = app.RechnungDialog(self.app, r)
        self.lauf()
        self.assertEqual(d.title(), "Stornoentwurf")
        self.assertTrue(d.kunde.feld.instate(["disabled"]))
        self.assertFalse(self.knopf_im(d, "Als neue Position").winfo_ismapped())
        d.destroy()

    def test_update_im_hintergrund_startet_neu_nur_bei_erfolg(self):
        import info
        import update
        neu = update.Neu("9.0.0", update.SEITE, "zip", "summe")
        meldungen, starts, enden = [], [], []
        for fehler in (kern.Fehler("kaputt"), None):
            def installiere(*_, fehler=fehler):
                if fehler:
                    raise fehler
            with mock.patch.object(update, "installiere", installiere), \
                    mock.patch.object(update, "neustart", starts.append), \
                    mock.patch.object(self.app, "destroy", lambda: enden.append(True)), \
                    mock.patch("meldung.showinfo", lambda *a, **k: meldungen.append("fertig")), \
                    mock.patch("meldung.showwarning", lambda t, m, **k: meldungen.append(m)):
                info.aktualisieren(self.app, neu)
                self.lauf(1.0)
            if fehler:  # der Fehler erreicht die Oberfläche, ohne Neustart
                self.assertEqual([str(e) for e in self.fehler], ["kaputt"])
                self.assertEqual((starts, enden), ([], []))
                self.fehler.clear()
        self.assertEqual(meldungen, ["fertig"])
        self.assertEqual((len(starts), len(enden)), (1, 1))

    def test_vorlagenvorschau_folgt_den_eingaben(self):
        d = self.vorlage_dialog()
        d.var["titel"].set("Honorarnote")
        self.lauf(1.2)
        self.assertIn("Honorarnote", PdfReader(io.BytesIO(d.vorschau.daten)).pages[0].extract_text())
        self.assertTrue(d.bausteine())  # jede Vorlage hat Bausteine
        # die Liste ist schon vor dem ersten Klick in die Vorschau gefüllt
        self.assertEqual(len(d.bausteinwahl["values"]), len(d.bausteine()))
        self.assertEqual(d.bausteinwahl.get(), "Bitte wählen …")
        self.assertEqual(d.vorlage["bausteine"], [])

    @staticmethod
    def nummer(d, typ):
        return next(i for i, b in enumerate(d.bausteine()) if b["typ"] == typ)

    def maus(self, d, ereignis, x, y, **mehr):
        v = d.vorschau
        v.flaeche.event_generate(ereignis, x=round(8 + x * v.mm), y=round(8 + y * v.mm), **mehr)
        self.lauf()

    def test_baustein_ziehen_und_textfeld(self):
        d = self.vorlage_dialog()
        v = d.vorschau
        anschrift = d.bausteine()[self.nummer(d, "anschrift")]
        x, y = anschrift["x"], anschrift["y"]
        self.maus(d, "<ButtonPress-1>", x + 10, y + 3)
        self.maus(d, "<B1-Motion>", x + 20, y + 13, state=256)
        self.maus(d, "<B1-Motion>", x + 11, y + 13, state=256)  # zurück an den Rand: Hilfslinie
        self.assertEqual(anschrift["x"], 20)
        self.assertTrue(v.flaeche.find_withtag("hilfslinie"))
        self.maus(d, "<B1-Motion>", x + 20, y + 13, state=256)
        self.maus(d, "<ButtonRelease-1>", x + 20, y + 13)
        self.assertFalse(v.flaeche.find_withtag("hilfslinie"))
        self.assertAlmostEqual(anschrift["x"], x + 10, delta=2)
        self.assertAlmostEqual(anschrift["y"], y + 10, delta=2)
        self.assertEqual(d.vorlage["bausteine"], d.bausteine())
        d.textfeld_hinzu()
        neu, unterste = d.bausteine()[-1], d.bausteine()[:-1]
        for i, b in enumerate(unterste):  # das neue Feld verdeckt nichts
            if b["typ"] != "positionen":
                self.assertGreaterEqual(neu["y"], b["y"] + d.vorschau.hoehe(i), b["typ"])
        d.eigenschaft(len(d.bausteine()) - 1, "text", "Mein Zusatz")
        self.lauf(1.2)
        self.assertIn("Mein Zusatz", PdfReader(io.BytesIO(v.daten)).pages[0].extract_text())
        d.speichern()
        gespeichert = next(x for x in self.sp.vorlagen() if x["name"] == "Neu")
        self.assertEqual(gespeichert["bausteine"][-1]["text"], "Mein Zusatz")

    def test_baustein_in_der_hoehe_ziehen(self):
        d = self.vorlage_dialog()
        i = self.nummer(d, "anschrift")
        d.vorschau.waehlen(i)
        x, y, b = (d.bausteine()[i][s] for s in ("x", "y", "b"))
        unten = y + d.vorschau.hoehe(i)
        self.maus(d, "<ButtonPress-1>", x + b / 2, unten - 0.5)
        self.maus(d, "<B1-Motion>", x + b / 2, unten + 12, state=256)
        self.maus(d, "<ButtonRelease-1>", x + b / 2, unten + 12)
        self.assertAlmostEqual(d.bausteine()[i]["h"], unten + 12 - y, delta=2.5)
        self.assertEqual(d.bausteine()[i]["b"], b)

    def test_zahlenfelder_und_pfeiltasten(self):
        d = self.vorlage_dialog()
        i = self.nummer(d, "anschrift")
        d.vorschau.waehlen(i)
        for schluessel, wert in (("x", "33,5"), ("y", "70"), ("b", "90"), ("h", "25")):
            d.zahlen[schluessel].set(wert)
            d.zahl_setzen(i, schluessel)
            self.lauf(0.5)
        b = d.bausteine()[i]
        self.assertEqual((b["x"], b["y"], b["b"], b["h"]), (34, 70, 90, 25))
        d.zahlen["h"].set("1")  # kleiner als der Inhalt geht nicht
        d.zahl_setzen(i, "h")
        self.assertGreater(d.bausteine()[i]["h"], 10)
        d.vorschau.flaeche.focus_force()
        self.lauf()
        d.vorschau.flaeche.event_generate("<Right>")
        d.vorschau.flaeche.event_generate("<Shift-Right>")
        self.lauf()
        self.assertEqual((d.bausteine()[i]["x"], d.bausteine()[i]["b"]), (35, 91))

    def test_firmendaten_der_vorlage_sind_ohne_haken_grau(self):
        self.sp.firma_speichern({**vorlagen.MUSTERFIRMA, "name": "Standard GmbH"})
        d = self.vorlage_dialog()
        feld = d.firmenfelder[0]
        self.assertIn("disabled", feld.state())
        self.assertEqual(d.fv["name"].get(), "Standard GmbH")
        d.var["eigene_firma"].set(True)
        d.firma_umschalten()
        self.assertNotIn("disabled", feld.state())
        d.fv["name"].set("Zweitfirma")
        d.var["eigene_firma"].set(False)
        d.firma_umschalten()
        self.assertEqual(d.fv["name"].get(), "Standard GmbH")
        self.assertEqual(d.sammeln()["firma"]["name"], "Zweitfirma")  # bleibt gemerkt
        d.var["eigene_firma"].set(True)
        d.firma_umschalten()
        self.assertEqual(d.fv["name"].get(), "Zweitfirma")
        d.destroy()

    def test_gestaltung_von_baustein_und_textbereich(self):
        d = self.vorlage_dialog()
        i = next(n for n, b in enumerate(d.bausteine()) if b["typ"] == "anschrift")
        d.vorschau.waehlen(i)
        felder = next(w for w in d.eigenschaften.winfo_children()
                      if isinstance(w, formatfelder.Formatfelder))
        felder.setzen("fett", "Ja")
        felder.farbe_setzen("#aa2200")
        d.bereich.current(list(kern.TEXTBEREICHE).index("summen"))
        d.bereich_zeigen()
        d.bereichsrahmen.winfo_children()[0].setzen("schrift", "Arial")
        self.lauf(1.2)
        v = d.sammeln()
        self.assertEqual((v["bausteine"][i]["fett"], v["bausteine"][i]["farbe"]), (True, "#aa2200"))
        self.assertEqual(v["stile"], {"summen": {"schrift": "Arial"}})
        felder.setzen("fett", "Standard")
        self.assertNotIn("fett", d.bausteine()[i])
        d.destroy()

    def test_firma_braucht_nur_den_namen(self):
        for wert in self.app.fv.values():
            wert.set("")
        with self.assertRaises(kern.Fehler):
            self.app.firma_speichern()
        self.app.fv["name"].set("Nur Name GmbH")
        self.app.firma_speichern()
        self.assertEqual(self.sp.firma()["name"], "Nur Name GmbH")


if __name__ == "__main__":
    unittest.main()
