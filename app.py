"""Desktop-Oberfläche (tkinter)."""
import base64
import os
import shutil
import sys
import tkinter as tk
from tkinter import filedialog, ttk

import anlagen
import angebot
import erechnung
import kern
import pdf
import sicherung
from angebotsreiter import angebote_reiter
from artikel import artikel_reiter
import fensterlage
from datumsfeld import Datumsfeld
from dialoge import (Dialog, Rollbereich, alle_geschlossen, doppelklick, formular, knoepfe, kontextmenue, mit_auswahl,
                     nach_auswahl, nicht_geoeffnet, offene_fenster, offenes_fenster, tabelle)
from einstellungsreiter import einstellungen_reiter
from info import info_reiter
from kundendialog import KundeDialog
from protokollreiter import protokoll_reiter
from pruefreiter import pruef_reiter
from rechnungsdialog import OHNE_ZIEL, RechnungDialog
from speicherort import beim_start_oeffnen, speicherort_reiter
from testdialog import TestLoeschenDialog
from vorlagen import vorlagen_reiter
import meldung as messagebox


class ZahlungDialog(Dialog):
    def __init__(self, app, rid, bisher):
        r = app.speicher.rechnung(rid)
        if not r["nummer"] or r.get("storno_zu") or r["nummer"] in kern.stornierte_nummern(
                app.speicher.rechnungen()):
            raise kern.Fehler("Nur festgeschriebene, nicht stornierte Rechnungen können bezahlt werden.")
        super().__init__(app, "Zahlung")
        self.rid, self.rechnungsdatum = rid, r["datum"]
        self.datum = tk.StringVar(self, value=bisher or kern.neue_rechnung()["datum"])
        ttk.Label(self.rahmen, text=f"{r['nummer']} bezahlt am").grid(row=0, column=0, padx=(0, 8))
        Datumsfeld(self.rahmen, self, self.datum).grid(row=0, column=1)
        ttk.Button(self.rahmen, text="Speichern", command=self.speichern).grid(
            row=1, column=1, sticky="e", pady=(10, 0))
        self.stand_merken()

    def stand(self):
        return self.datum.get()

    def speichern(self):
        tag = self.datum.get().strip()
        if kern.datum(tag) < kern.datum(self.rechnungsdatum) and not messagebox.askyesno(
                "Zahlung vor der Rechnung", f"{tag} liegt vor dem Rechnungsdatum "
                f"{self.rechnungsdatum}. Trotzdem speichern?", parent=self):
            return
        self.app.speicher.zahlung_speichern(self.rid, tag)
        self.destroy()
        self.app.laden()


# Beschriftung von Knopf bzw. Menüeintrag -> Aktion aus kern.rechnung_aktionen
RECHNUNG_AKTIONEN = {
    "Öffnen": "oeffnen", "Entwurf löschen": "loeschen", "Festschreiben": "festschreiben",
    "Stornieren": "stornieren", "Duplizieren": "duplizieren", "Als bezahlt markieren…": "bezahlt",
    "Zahlung zurücknehmen": "zuruecknehmen", "ZUGFeRD-PDF speichern…": "export",
    "XRechnung speichern…": "export", "Archivordner öffnen": "ordner",
    "Testrechnung löschen…": "testloeschen"}


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("E-Rechnung")
        self.geometry("860x600")
        fensterlage.merken(self, "Hauptfenster", (max((self.winfo_screenwidth() - 860) // 2, 0),
                                                  max((self.winfo_screenheight() - 600) // 3, 0)))
        self.speicher = beim_start_oeffnen(self)
        self.protocol("WM_DELETE_WINDOW", self.beenden)
        self.pruefer = []  # schalten die Knöpfe passend zur Auswahl
        buch = ttk.Notebook(self)
        buch.pack(fill="both", expand=True)
        # Manche Aktionen (Vorlagen, Sicherung) befüllen nicht alles neu
        buch.bind("<<NotebookTabChanged>>",
                  lambda _: hasattr(self, "protokoll_laden") and self.protokoll_laden())
        r, an, k, ar, vl, f, pr, pk = (ttk.Frame(buch, padding=12) for _ in range(8))
        rollen = self.einstellungen = Rollbereich(buch)
        ei, so, i = (ttk.LabelFrame(rollen.innen, padding=10, text=titel) if titel else
                     ttk.Frame(rollen.innen) for titel in ("", "Speicherorte", "Info und Updates"))
        ei.pack(fill="x")
        so.pack(fill="x", pady=(12, 0))
        i.pack(fill="x", pady=(12, 0))
        buch.add(r, text="Rechnungen")
        buch.add(an, text="Angebote")
        buch.add(k, text="Kunden")
        buch.add(ar, text="Artikel")
        buch.add(vl, text="Vorlagen")
        buch.add(f, text="Meine Firma")
        buch.add(pr, text="Prüfen")
        buch.add(pk, text="Protokoll")
        buch.add(rollen, text="Einstellungen")
        self.vtab = vorlagen_reiter(self, vl)
        self.atab = artikel_reiter(self, ar)
        pruef_reiter(self, pr)
        self.speicherorte_zeigen = speicherort_reiter(self, so)
        info_reiter(self, i)
        self.protokoll_laden = protokoll_reiter(self, pk)
        self.einstellungen_laden = einstellungen_reiter(self, ei)
        self.angebote_laden = angebote_reiter(self, an, RechnungDialog)

        oben = knoepfe(r, ("Neue Rechnung", self.neu), ("Öffnen", self.oeffnen),
                       ("Entwurf löschen", self.loeschen), ("Festschreiben", self.abschliessen),
                       ("Stornieren", self.storno), ("Duplizieren", self.duplizieren))
        oben.pack(anchor="w")
        # erscheint nur, wenn eine Sicherung fällig ist; bewusst ohne Meldungsfenster
        self.sicherungshinweis = ttk.Label(r, foreground="#a04000")
        self.rtab = tabelle(r, [("Nummer", 120, "w"), ("Datum", 90, "w"), ("Kunde", 230, "w"),
                                ("Betrag", 110, "e"), ("Status", 200, "w"), ("Angebot", 110, "w")])
        self.rtab.tag_configure("überfällig", foreground="#b00020")
        rmenue = kontextmenue(
            self.rtab, ("Öffnen", self.oeffnen), ("Duplizieren", self.duplizieren),
            ("Festschreiben", self.abschliessen), ("Entwurf löschen", self.loeschen),
            ("Stornieren", self.storno), None, ("Als bezahlt markieren…", self.bezahlt),
            ("Zahlung zurücknehmen", self.zahlung_zuruecknehmen),
            ("Testrechnung löschen…", self.test_loeschen), None,
            ("ZUGFeRD-PDF speichern…", lambda: self.export("_ZUGFeRD.pdf")),
            ("XRechnung speichern…", lambda: self.export("_XRechnung.xml")),
            ("Archivordner öffnen", self.ordner))
        self.rtab.pack(fill="both", expand=True, pady=8)
        doppelklick(self.rtab, self.oeffnen)
        zahlung = ttk.Frame(r)
        zahlung.pack(fill="x", pady=(0, 8))
        zahlknoepfe = knoepfe(zahlung, ("Als bezahlt markieren…", self.bezahlt),
                              ("Zahlung zurücknehmen", self.zahlung_zuruecknehmen),
                              ("Testrechnung löschen…", self.test_loeschen))
        zahlknoepfe.pack(side="left")
        self.offen = ttk.Label(zahlung, font=("Segoe UI", 10, "bold"))
        self.offen.pack(side="right")
        unten = knoepfe(r, ("ZUGFeRD-PDF speichern…", lambda: self.export("_ZUGFeRD.pdf")),
                        ("XRechnung speichern…", lambda: self.export("_XRechnung.xml")),
                        ("Archivordner öffnen", self.ordner),
                        ("Datenordner öffnen", lambda: os.startfile(self.speicher.ordner)))
        unten.pack(anchor="w")
        self.pruefer.append(nach_auswahl(
            self.rtab, [b for leiste in (oben, zahlknoepfe, unten) for b in leiste.winfo_children()
                        if b.cget("text") in RECHNUNG_AKTIONEN], rmenue, self.rechnung_erlaubt))

        kleiste = knoepfe(k, ("Neuer Kunde", lambda: KundeDialog(self, {})),
                          ("Bearbeiten", self.kunde_bearbeiten), ("Löschen", self.kunde_loeschen))
        kleiste.pack(anchor="w")
        self.ktab = tabelle(k, [("Name", 280, "w"), ("Ort", 180, "w"), ("E-Mail", 300, "w")])
        self.ktab.pack(fill="both", expand=True, pady=8)
        doppelklick(self.ktab, self.kunde_bearbeiten)
        kmenue = kontextmenue(self.ktab, ("Bearbeiten", self.kunde_bearbeiten),
                              ("Löschen", self.kunde_loeschen), ("Neue Rechnung", self.rechnung_fuer_kunde),
                              ("Neues Angebot", self.angebot_fuer_kunde))
        self.pruefer.append(mit_auswahl(self.ktab, kleiste.winfo_children()[1:], kmenue))

        firma = self.speicher.firma()
        self.fv = formular(f, kern.FIRMA_FELDER, firma)
        self.ku = tk.BooleanVar(value=firma.get("kleinunternehmer", False))
        n = len(kern.FIRMA_FELDER)
        ttk.Checkbutton(f, text="Kleinunternehmer nach § 19 UStG (ohne Umsatzsteuer)",
                        variable=self.ku).grid(row=n, column=1, sticky="w", pady=6)
        ttk.Button(f, text="Speichern", command=self.firma_speichern).grid(row=n + 1, column=1, sticky="e")
        ttk.Label(f, foreground="gray", wraplength=520, text=
                  "* Pflicht zum Speichern. Zum Festschreiben einer Rechnung braucht es zusätzlich "
                  "Anschrift, Ansprechperson, E-Mail, Festnetz oder Mobil, IBAN sowie USt-IdNr. "
                  "oder Steuernummer.").grid(row=n + 2, column=0, columnspan=3, sticky="w", pady=(8, 0))

        logo = ttk.LabelFrame(f, text="Logo", padding=10)
        logo.grid(row=0, column=2, rowspan=8, sticky="nw", padx=(20, 0))
        self.logobild = ttk.Label(logo, anchor="center")
        self.logobild.pack(pady=(0, 6))
        lleiste = knoepfe(logo, ("Logo wählen…", self.logo_waehlen), ("Entfernen", self.logo_setzen))
        lleiste.pack()
        self.logo_weg_knopf = lleiste.winfo_children()[1]
        self.logo_setzen(firma.get("logo", ""), firma.get("logo_name", ""))
        self.laden()

    def report_callback_exception(self, typ, fehler, spur):
        if isinstance(fehler, kern.Fehler):
            messagebox.showwarning("Hinweis", str(fehler))
        else:
            messagebox.showerror("Unerwarteter Fehler", f"{typ.__name__}: {fehler}")

    def laden(self):
        tabellen = (self.rtab, self.ktab, self.atab, self.vtab, self.angebote_laden.tabelle)
        auswahl = [(t, t.selection()) for t in tabellen]
        self.einstellungen_laden()
        text = sicherung.hinweis(self.speicher)
        if text:
            self.sicherungshinweis["text"] = text + " Sichern im Reiter „Einstellungen“."
            self.sicherungshinweis.pack(anchor="w", pady=(6, 0), before=self.rtab)
        else:
            self.sicherungshinweis.pack_forget()
        kunden = {k["id"]: k for k in self.speicher.kunden()}
        self.ktab.delete(*self.ktab.get_children())
        for i, k in kunden.items():
            self.ktab.insert("", "end", iid=str(i),
                             values=(k["name"], k.get("ort", ""), k.get("email", "")))
        self.atab.delete(*self.atab.get_children())
        for a in self.speicher.artikel():
            self.atab.insert("", "end", iid=str(a["id"]), values=(
                a.get("nummer", ""), a["text"], a["einheit"],
                f"{a['preis']} {kern.waehrungszeichen(kern.waehrung(a))}", a["satz"]))
        self.vtab.delete(*self.vtab.get_children())
        for v in self.speicher.vorlagen():
            absender = ("Wie Originalrechnung" if v["art"] == "storno" else
                        v["firma"].get("name", "") if v["eigene_firma"] else "Meine Firma")
            self.vtab.insert("", "end", iid=str(v["id"]), values=(
                v["name"], kern.VORLAGEN_ARTEN[v["art"]], absender,
                "ja" if v["standard"] else ""))
        self.angebote_laden()
        self.rtab.delete(*self.rtab.get_children())
        rechnungen, zahlungen = self.speicher.rechnungen(), self.speicher.zahlungen()
        stornierte = kern.stornierte_nummern(rechnungen)
        offen, ueberfaellig = {}, {}  # je Währung, verschiedene Währungen addiert man nicht
        for r in rechnungen:
            fest = bool(r["nummer"])
            kunde = r["kunde"] if fest else kunden.get(r["kunde_id"], {})
            ku = (r["kleinunternehmer"] if fest or r.get("storno_zu")
                  else self.speicher.absender_und_vorlage(r)[0].get("kleinunternehmer", False))
            status = kern.rechnungsstatus(r, zahlungen.get(r["id"]), stornierte)
            brutto = kern.berechne(r, ku)["brutto"]
            if status in ("offen", "überfällig"):
                code = kern.waehrung(r)
                offen[code] = offen.get(code, 0) + brutto
                if status == "überfällig":
                    ueberfaellig[code] = ueberfaellig.get(code, 0) + brutto
            self.rtab.insert("", "end", iid=str(r["id"]), tags=(status,), values=(
                r["nummer"] or "–", r["datum"], kunde.get("name", "?"),
                kern.geld(brutto, kern.waehrung(r)), status,
                (r.get("angebot") or {}).get("nummer", "")))
        def liste(summen):  # Euro zuerst
            return " + ".join(kern.geld(w, c) for c, w in sorted(summen.items(), key=lambda x: x[0] != "EUR"))

        self.offen["text"] = f"Offen: {liste(offen)}" if offen else ""
        if ueberfaellig:
            self.offen["text"] += f", davon überfällig: {liste(ueberfaellig)}"
        for tab, zeilen in auswahl:  # die Auswahl überlebt das Neubefüllen
            tab.selection_set([z for z in zeilen if tab.exists(z)])
        for pruefen in self.pruefer:
            pruefen()
        self.protokoll_laden()
        for fenster in offene_fenster(self):
            fenster.neu_laden()

    def rechnung_erlaubt(self):
        a = self.rtab.selection()
        if not a:
            return set()
        r = self.speicher.rechnung(int(a[0]))
        aktionen = kern.rechnung_aktionen(r, self.speicher.rechnungen(), r["id"] in self.speicher.zahlungen())
        return {text for text, aktion in RECHNUNG_AKTIONEN.items() if aktion in aktionen}

    def gewaehlt(self):
        a = self.rtab.selection()
        if not a:
            raise kern.Fehler("Bitte zuerst eine Rechnung auswählen.")
        return self.speicher.rechnung(int(a[0]))

    def neu(self):
        if not self.speicher.kunden():
            raise kern.Fehler("Bitte zuerst im Reiter „Kunden“ einen Kunden anlegen.")
        RechnungDialog(self, kern.neue_rechnung())

    def rechnung_fuer_kunde(self):
        a = self.ktab.selection()
        if a:
            RechnungDialog(self, kern.neue_rechnung(int(a[0])))

    def angebot_fuer_kunde(self):
        a = self.ktab.selection()
        if a:
            RechnungDialog(self, kern.neues_angebot(int(a[0])))

    def oeffnen(self):
        r = self.gewaehlt()
        if r["nummer"]:
            self.ordner()
        elif not offenes_fenster(self, "rechnung", r["id"]):
            RechnungDialog(self, r)

    def loeschen(self):
        r = self.gewaehlt()
        if r["nummer"]:
            raise kern.Fehler("Festgeschriebene Rechnungen bleiben erhalten. Bitte stornieren.")
        nicht_geoeffnet(self, "rechnung", r["id"], "Dieser Entwurf")
        if messagebox.askyesno("Entwurf löschen", "Diesen Entwurf endgültig löschen?"):
            self.speicher.entwurf_loeschen(r["id"])
            self.laden()

    def abschliessen(self):
        r = self.gewaehlt()
        if r["nummer"]:
            raise kern.Fehler("Bereits festgeschrieben.")
        nicht_geoeffnet(self, "rechnung", r["id"], "Dieser Entwurf")  # dort kann Ungespeichertes stehen
        self.festschreiben(r["id"], self)

    def festschreiben(self, rid, fenster):
        r = self.speicher.rechnung(rid)
        warnungen = anlagen.warnungen(self.speicher, r, self.speicher.kunde(r["kunde_id"]))
        frage = ("Nummer vergeben und Rechnung festschreiben?\n"
                 "Danach sind Änderungen nur noch über ein Storno möglich.")
        if r.get("test"):
            frage = ("Als TESTRECHNUNG festschreiben?\nSie ist keine gültige Rechnung, bekommt eine "
                     "TEST-Nummer und lässt sich später löschen.")
        if warnungen:
            frage = "Achtung, Anlagen:\n• " + "\n• ".join(warnungen) + "\n\n" + frage
        if not messagebox.askyesno("Festschreiben", frage, parent=fenster,
                                   icon="warning" if warnungen else "question"):
            return False
        fenster.config(cursor="watch")
        fenster.update()
        try:
            nummer, hinweise = erechnung.festschreiben(self.speicher, rid)
        finally:
            fenster.config(cursor="")
        self.laden()
        self.rtab.selection_set(str(rid))
        text = f"{nummer} wurde erstellt und geprüft."
        if hinweise:
            text += "\n\nHinweise der Prüfregeln:\n• " + "\n• ".join(hinweise)
        messagebox.showinfo("Fertig", text, parent=fenster)
        return True

    def duplizieren(self):
        RechnungDialog(self, kern.duplikat(self.gewaehlt()))

    def bezahlt(self):
        r = self.gewaehlt()
        ZahlungDialog(self, r["id"], self.speicher.zahlungen().get(r["id"]))

    def zahlung_zuruecknehmen(self):
        r = self.gewaehlt()
        if r["id"] in self.speicher.zahlungen() and messagebox.askyesno(
                "Zahlung zurücknehmen", f"{r['nummer']} wieder als offen führen?"):
            self.speicher.zahlung_speichern(r["id"], None)
            self.laden()

    def test_loeschen(self):
        rid = self.gewaehlt()["id"]
        for r in self.speicher.test_verbund(rid):  # auch ein offener Storno-Entwurf würde gelöscht
            nicht_geoeffnet(self, "rechnung", r["id"], "Der zugehörige Entwurf")
        TestLoeschenDialog(self, rid)

    def angebot_erstellen(self, aid, fenster):
        if not messagebox.askyesno(
                "Angebot erstellen", "Angebotsnummer vergeben und PDF ablegen?\n"
                "Änderungen sind danach nur noch über „Duplizieren“ möglich.", parent=fenster):
            return False
        nummer = angebot.erstellen(self.speicher, aid)
        self.laden()
        self.angebote_laden.tabelle.selection_set(str(aid))
        messagebox.showinfo("Fertig", f"{nummer} wurde erstellt. Speichern über „PDF speichern…“.",
                            parent=fenster)
        return True

    def storno(self):
        r = self.gewaehlt()
        if not r["nummer"] or r.get("storno_zu"):
            raise kern.Fehler("Nur festgeschriebene Rechnungen (keine Stornos) können storniert werden.")
        if any((x.get("storno_zu") or {}).get("nummer") == r["nummer"]
               for x in self.speicher.rechnungen()):
            raise kern.Fehler("Zu dieser Rechnung gibt es bereits ein Storno.")
        if r["id"] in self.speicher.zahlungen() and not messagebox.askyesno(
                "Bezahlte Rechnung stornieren", f"{r['nummer']} ist als bezahlt vermerkt. Den Betrag musst "
                "du gegebenenfalls erstatten.\n\nStorno-Entwurf anlegen?"):
            return
        sid = self.speicher.rechnung_speichern(kern.storno_entwurf(r))
        self.laden()
        self.rtab.selection_set(str(sid))
        messagebox.showinfo("Storno", "Storno-Entwurf angelegt. Bitte prüfen und festschreiben.")

    def export(self, endung):
        r = self.gewaehlt()
        if not r["nummer"]:
            raise kern.Fehler("Bitte die Rechnung zuerst festschreiben.")
        name = r["nummer"] + endung
        ziel = filedialog.asksaveasfilename(initialfile=name, defaultextension=name[-4:])
        if ziel:
            shutil.copyfile(self.speicher.ordner_von(r) / name, ziel)

    def ordner(self):
        r = self.gewaehlt()
        if r["nummer"]:
            os.startfile(self.speicher.ordner_von(r))

    def kunde_bearbeiten(self):
        a = self.ktab.selection()
        if a:
            if not offenes_fenster(self, "kunde", int(a[0])):
                KundeDialog(self, self.speicher.kunde(int(a[0])))

    def beenden(self):
        """Schließen des Hauptfensters: erst jedes Bearbeitungsfenster, mit dessen Rückfrage."""
        for fenster in offene_fenster(self):
            if fenster.stand() != fenster.gemerkter_stand:
                fenster.hervorholen()
            fenster.schliessen()
            if fenster.winfo_exists():
                return
        self.destroy()

    def speicher_wechseln(self, speicher):
        self.speicher.db.close()
        self.speicher = speicher
        for tab in (self.rtab, self.ktab, self.atab, self.vtab, self.angebote_laden.tabelle):
            tab.selection_set([])  # die Nummern gehören zur alten Datenbank
        self.speicherorte_zeigen()
        firma = speicher.firma()
        for schluessel, v in self.fv.items():
            v.set(firma.get(schluessel, ""))
        self.ku.set(firma.get("kleinunternehmer", False))
        self.logo_setzen(firma.get("logo", ""), firma.get("logo_name", ""))
        self.laden()

    def logo_setzen(self, logo="", name=""):
        """Merkt das Logo (PNG als Base64) und zeigt es an; gespeichert wird mit „Speichern“."""
        self.logo = (logo, name)
        if logo:
            bild = tk.PhotoImage(master=self, data=logo)
            teiler = max(1, -(-bild.width() // 200), -(-bild.height() // 100))
            self.vorschaubild = bild.subsample(teiler)
            self.logobild.config(image=self.vorschaubild, text="")
        else:
            self.logobild.config(image="", text="kein Logo")
        self.logo_weg_knopf.state(["!disabled" if logo else "disabled"])

    def logo_waehlen(self):
        pfad = filedialog.askopenfilename(filetypes=[("Bilder", "*.png *.jpg *.jpeg *.gif *.bmp")])
        if pfad:
            self.logo_setzen(pdf.lade_logo(pfad), os.path.basename(pfad))

    def kunde_loeschen(self):
        a = self.ktab.selection()
        if a:
            nicht_geoeffnet(self, "kunde", int(a[0]), "Dieser Kunde")
        if a and messagebox.askyesno(
                "Kunde löschen", f"„{self.speicher.kunde(int(a[0]))['name']}“ wirklich endgültig löschen?",
                icon="warning", default="no"):
            self.speicher.kunde_loeschen(int(a[0]))
            self.laden()

    def firma_speichern(self):
        f = {s: v.get().strip() for s, v in self.fv.items()}
        if not f["name"]:
            raise kern.Fehler("Bitte mindestens den Firmennamen angeben.")
        f["kleinunternehmer"] = self.ku.get()
        f["logo"], f["logo_name"] = self.logo
        self.speicher.firma_speichern(f)
        self.laden()
        messagebox.showinfo("Gespeichert", "Firmendaten gespeichert.")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--selbsttest"]:
        import selbsttest
        selbsttest.lauf(sys.argv[2])
    else:
        App().mainloop()
