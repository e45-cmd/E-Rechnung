"""Desktop-Oberfläche (tkinter)."""
import base64
import os
import shutil
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import angebot
import erechnung
import kern
import pdf
import sicherung
from angebotsreiter import angebote_reiter
from artikel import artikel_reiter
import fensterlage
from datumsfeld import Datumsfeld
from dialoge import (Dialog, Textfeld, doppelklick, formular, knoepfe, kontextmenue, mit_auswahl,
                     nach_auswahl, tabelle)
from einstellungsreiter import einstellungen_reiter
from info import info_reiter
from protokollreiter import protokoll_reiter
from auswahlfeld import Auswahlfeld
from pruefreiter import pruef_reiter
from speicherort import beim_start_oeffnen, speicherort_reiter
from vorschau import Vorschau, entwurf_pdf
from vorlagen import vorlagen_reiter


class KundeDialog(Dialog):
    def __init__(self, app, kunde):
        super().__init__(app, "Kunde")
        self.kunde = kunde
        self.v = formular(self.rahmen, kern.KUNDE_FELDER, kunde)
        zeile = len(kern.KUNDE_FELDER)
        ttk.Label(self.rahmen, text="Land").grid(row=zeile, column=0, sticky="w", pady=2)
        self.laender = {f"{name} ({code})": code for code, name in kern.LAENDER.items()}
        self.land = ttk.Combobox(self.rahmen, values=list(self.laender), state="readonly", width=30)
        self.land.set(next(t for t, c in self.laender.items() if c == (kunde.get("land") or "DE")))
        self.land.grid(row=zeile, column=1, sticky="w", pady=2)
        ttk.Button(self.rahmen, text="Speichern", command=self.speichern).grid(
            row=zeile + 1, column=1, sticky="e", pady=(10, 0))
        self.stand_merken()

    def stand(self):
        return [v.get() for v in self.v.values()], self.land.get()

    def speichern(self):
        k = {s: v.get().strip() for s, v in self.v.items()}
        if not k["name"]:
            raise kern.Fehler("Bitte mindestens den Namen angeben.")
        if self.kunde.get("id"):
            k["id"] = self.kunde["id"]
        k["land"] = self.laender[self.land.get()]
        self.app.speicher.kunde_speichern(k)
        self.destroy()
        self.app.laden()


def kunde_beschriftung(k):
    zusatz = f"  ({k['referenz']})" if k.get("referenz") else ""
    return f"{k['name']}, {k.get('ort', '')}{zusatz}"


def artikel_beschriftung(a):
    text = kern.einzeilig(a["text"])
    return f"{a.get('nummer', '')}  {text}".strip() + f"  ({a['preis']} € / {a['einheit']})"


OHNE_ZIEL = "Ohne Zahlungsziel"


class RechnungDialog(Dialog):
    def __init__(self, app, rechnung):
        self.angebot = rechnung.get("art") == "angebot"
        storno = rechnung.get("storno_zu")  # Kunde und Positionen stehen dann fest
        super().__init__(app, "Angebotsentwurf" if self.angebot else
                         "Stornoentwurf" if storno else "Rechnungsentwurf")
        self.r = rechnung
        self.geladen = None  # die Position, deren Werte gerade in den Eingabefeldern stehen
        self.gezogen = None  # Zeile, die gerade mit der Maus verschoben wird
        # Links die Eingabe, rechts die Vorschau
        f = ttk.Frame(self.rahmen)
        f.pack(side="left", fill="y")
        self.vorschau = Vorschau(self.rahmen, self.vorschau_pdf,
                                 hoehe=max(400, min(760, self.winfo_screenheight() - 160)))
        self.vorschau.pack(side="left", fill="both", expand=True, padx=(14, 0))
        kopf = ttk.Frame(f)
        kopf.pack(fill="x")
        ttk.Label(kopf, text="Kunde").grid(row=0, column=0, sticky="w")
        self.kunde = Auswahlfeld(kopf, self, app.speicher.kunden(), kern.KUNDE_SUCHFELDER,
                                 kunde_beschriftung, rechnung["kunde_id"],
                                 bei_wahl=lambda _: self.vorschau.aktualisieren())
        self.kunde.grid(row=0, column=1, columnspan=5, sticky="w", pady=2)
        if rechnung["kunde_id"] is None:
            self.after(100, self.kunde.focus_set)
        ttk.Label(kopf, text="Vorlage").grid(row=3, column=0, sticky="w")
        art = "angebot" if self.angebot else "storno" if storno else "rechnung"
        self.vorlagen = kern.vorlagen_auswahl(app.speicher.vorlagen(), art)
        self.vorlage = ttk.Combobox(kopf, values=list(self.vorlagen), state="readonly", width=44)
        self.vorlage.grid(row=3, column=1, columnspan=5, sticky="w", pady=2)
        self.vorlage.set(next((t for t, i in self.vorlagen.items() if i == rechnung.get("vorlage_id")),
                              next(iter(self.vorlagen))))
        self.vorlage.bind("<<ComboboxSelected>>", self.vorlage_gewaehlt)
        if storno and not any(v["art"] == "storno" for v in app.speicher.vorlagen()):
            self.vorlage.config(state="disabled")

        self.v = {s: tk.StringVar(self, value=rechnung[s])
                  for s in ("datum", "leistungsdatum", "faellig")}
        datumsfelder = ((1, 0, "datum", "Angebotsdatum"), (1, 2, "faellig", "Gültig bis")) \
            if self.angebot else ((1, 0, "datum", "Rechnungsdatum"),
                                  (1, 2, "leistungsdatum", "Leistungsdatum"),
                                  (2, 2, "faellig", "Fällig am"))
        for zeile, spalte, s, titel in datumsfelder:
            ttk.Label(kopf, text=titel).grid(row=zeile, column=spalte, sticky="w", padx=(0, 6))
            feld = Datumsfeld(kopf, self, self.v[s])
            feld.grid(row=zeile, column=spalte + 1, sticky="w", padx=(0, 16), pady=2)
            if storno and s == "leistungsdatum":
                feld.sperren()
        ziel_titel = ttk.Label(kopf, text="Zahlungsziel")
        ziel_titel.grid(row=2, column=0, sticky="w", padx=(0, 6))
        self.ziel = ttk.Combobox(kopf, state="readonly", width=14, values=[
            f"{t} Tage" for t in kern.ZAHLUNGSZIELE] + [OHNE_ZIEL, "Eigenes Datum"])
        self.ziel.config(width=18)
        self.ziel.grid(row=2, column=1, sticky="w", pady=2)
        self.ziel.bind("<<ComboboxSelected>>", self.faellig_berechnen)
        if self.angebot:  # ein Angebot hat kein Zahlungsziel
            ziel_titel.grid_remove()
            self.ziel.grid_remove()
        else:
            self.ziel_anzeigen()
            self.v["datum"].trace_add("write", self.faellig_berechnen)
            self.v["faellig"].trace_add("write", self.ziel_anzeigen)

        ttk.Label(kopf, text="Betreff").grid(row=4, column=0, sticky="w")
        self.betreff = tk.StringVar(self, value=rechnung.get("betreff", ""))
        betreff = ttk.Entry(kopf, textvariable=self.betreff, width=66)
        betreff.grid(row=4, column=1, columnspan=5, sticky="w", pady=2)
        if storno:
            self.kunde.sperren()
            betreff.state(["disabled"])
        ttk.Label(f, text="Anrede und Freitext vor den Positionen (leer = Einleitung der Vorlage)").pack(
            anchor="w", pady=(8, 0))
        self.freitext = tk.Text(f, height=6 if self.winfo_screenheight() >= 900 else 3, width=70, font=("Segoe UI", 9), wrap="word", undo=True)
        self.freitext.insert("1.0", rechnung.get("freitext", ""))
        self.freitext.pack(fill="x")

        # Vor der Tabelle gepackt: Wird es eng, schrumpft die Tabelle und nicht die Knöpfe
        unten = ttk.Frame(f)
        unten.pack(side="bottom", fill="x")
        self.tab = tabelle(f, [("Beschreibung", 300, "w"), ("Menge", 70, "e"), ("Einheit", 80, "w"),
                               ("Preis netto", 90, "e"), ("USt %", 60, "e")], 5)
        self.tab.pack(fill="both", expand=True, pady=(10, 6))
        self.tab.bind("<<TreeviewSelect>>", self.auswahl)
        if not storno:
            self.tab.bind("<ButtonPress-1>", self.ziehen_beginnen)
            self.tab.bind("<B1-Motion>", self.ziehen)
            self.tab.bind("<ButtonRelease-1>", self.ziehen_beenden)
            kontextmenue(self.tab, ("Nach oben", lambda: self.schieben(-1)),
                         ("Nach unten", lambda: self.schieben(1)), ("Entfernen", self.entfernen))

        wahl = ttk.Frame(unten)
        wahl.pack(fill="x", pady=(0, 6))
        ttk.Label(wahl, text="Artikel übernehmen").pack(side="left", padx=(0, 6))
        self.artikelwahl = Auswahlfeld(wahl, self, app.speicher.artikel(), kern.ARTIKEL_SUCHFELDER,
                                       artikel_beschriftung, bei_wahl=self.artikel_gewaehlt)
        self.artikelwahl.pack(side="left")

        ein = ttk.Frame(unten)
        ein.pack(fill="x")
        self.p = {s: tk.StringVar() for s in ("text", "menge", "preis", "einheit", "satz")}
        for i, titel in enumerate(("Beschreibung", "Menge", "Einheit", "Preis netto", "USt %")):
            ttk.Label(ein, text=titel).grid(row=0, column=i, sticky="w")
        self.beschreibung = Textfeld(ein, self.p["text"], width=44,
                                     height=3 if self.winfo_screenheight() >= 900 else 2)
        self.beschreibung.grid(row=1, column=0, rowspan=2, padx=(0, 4))
        ttk.Entry(ein, textvariable=self.p["menge"], width=9).grid(row=1, column=1, padx=(0, 4), sticky="n")
        ttk.Combobox(ein, textvariable=self.p["einheit"], values=list(kern.EINHEITEN),
                     state="readonly", width=9).grid(row=1, column=2, padx=(0, 4), sticky="n")
        ttk.Entry(ein, textvariable=self.p["preis"], width=12).grid(row=1, column=3, padx=(0, 4), sticky="n")
        ttk.Combobox(ein, textvariable=self.p["satz"], values=kern.SAETZE,
                     state="readonly", width=5).grid(row=1, column=4, sticky="n")
        ttk.Label(ein, text="0 % = Reverse Charge (EU)", foreground="gray").grid(
            row=2, column=3, columnspan=2, sticky="e")
        self.p["arbeit"] = tk.StringVar(self)
        ttk.Checkbutton(ein, text="Arbeitskosten", variable=self.p["arbeit"], onvalue="1",
                        offvalue="").grid(row=2, column=1, columnspan=2, sticky="nw")
        leiste = knoepfe(unten, ("Änderung speichern", self.aendern), ("Als neue Position", self.hinzu),
                         ("Entfernen", self.entfernen), ("↑ Nach oben", lambda: self.schieben(-1)),
                         ("↓ Nach unten", lambda: self.schieben(1)))
        leiste.pack(anchor="w", pady=6)
        k = leiste.winfo_children()
        self.nur_mit_auswahl = [k[0], *k[2:]]  # ohne gewählte Position ausgegraut
        if storno:
            for bereich in (wahl, ein, leiste):
                bereich.pack_forget()
            ttk.Label(unten, foreground="gray", text=f"Kunde und Positionen stammen aus {storno['nummer']} "
                      "und lassen sich nicht ändern.").pack(anchor="w", pady=(0, 6))

        ttk.Label(unten, text="Hinweistext am Ende").pack(anchor="w")
        self.notiz = tk.Text(unten, height=2, width=70, font=("Segoe UI", 9))
        self.notiz.insert("1.0", rechnung["notiz"])
        self.notiz.pack(fill="x")
        self.lohn = tk.BooleanVar(self, value=rechnung.get("lohnhinweis", True))
        if not self.angebot:
            ttk.Checkbutton(unten, text="Markierte Arbeitskosten ausweisen (§ 35a EStG)",
                            variable=self.lohn, command=self.lohn_geaendert).pack(anchor="w", pady=(4, 0))
        self.summe = ttk.Label(unten, font=("Segoe UI", 10, "bold"))
        self.summe.pack(anchor="e", pady=8)
        self.speicherknoepfe = knoepfe(unten, ("Entwurf speichern", self.speichern),
                ("Speichern und Angebot erstellen" if self.angebot else "Speichern und festschreiben",
                 self.abschliessen))
        self.speicherknoepfe.pack(anchor="e")
        for v in self.v.values():
            v.trace_add("write", self.vorschau.aktualisieren)
        self.notiz.bind("<KeyRelease>", self.vorschau.aktualisieren)
        self.notiz.bind("<<Paste>>", self.vorschau.aktualisieren, add="+")
        self.betreff.trace_add("write", self.vorschau.aktualisieren)
        for ereignis in ("<KeyRelease>", "<<Paste>>", "<<Cut>>"):
            self.freitext.bind(ereignis, self.vorschau.aktualisieren, add="+")
        self.leeren()
        self.zeigen()
        if not self.lage_gemerkt:  # eine selbst gewählte Position bleibt unangetastet
            self.ins_bild_ruecken()
        self.stand_merken()

    def stand(self):
        offen = self.geaendert() or (self.index() is None and bool(self.p["text"].get().strip()))
        return (self.kunde.text.get(), self.vorlage.get(), [v.get() for v in self.v.values()],
                self.texte(), self.lohn.get(), [dict(p) for p in self.r["positionen"]], offen)

    def ins_bild_ruecken(self):
        """Beim ersten Öffnen nicht über den rechten oder unteren Bildschirmrand ragen."""
        self.update_idletasks()
        x, y = self.anfangslage  # winfo_x() ist vor dem Anzeigen noch 0
        breite, hoehe = self.winfo_reqwidth(), self.winfo_reqheight()
        sb, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        if 0 <= x < sb and 0 <= y < sh:  # nur auf dem Hauptbildschirm
            self.geometry(f"+{max(0, min(x, sb - breite - 10))}+{max(0, min(y, sh - hoehe - 80))}")

    def texte(self):
        return {"betreff": self.betreff.get().strip(),
                "freitext": self.freitext.get("1.0", "end").strip(),
                "notiz": self.notiz.get("1.0", "end").strip()}

    def vorschau_pdf(self):
        entwurf = {**self.r, **self.texte(),
                   **{s: v.get().strip() for s, v in self.v.items()}}
        firma, vorlage = self.app.speicher.absender_und_vorlage(entwurf)
        kunde = self.app.speicher.kunde(self.kunde.wert_id) if self.kunde.wert_id else None
        return entwurf_pdf(entwurf, firma, kunde, vorlage, self.ku())

    def ku(self):
        if self.r.get("storno_zu"):
            return self.r["kleinunternehmer"]
        return self.app.speicher.absender_und_vorlage(self.r)[0].get("kleinunternehmer", False)

    def lohn_geaendert(self):
        if self.lohn.get():
            self.r.pop("lohnhinweis", None)
        else:
            self.r["lohnhinweis"] = False
        self.vorschau.aktualisieren()

    def vorlage_gewaehlt(self, _=None):
        self.r["vorlage_id"] = self.vorlagen[self.vorlage.get()]
        self.zeigen()

    def faellig_berechnen(self, *_):
        """Gewähltes Zahlungsziel auf das Rechnungsdatum anwenden."""
        if self.ziel.get() == OHNE_ZIEL:
            self.v["faellig"].set("")
        elif self.ziel.current() < len(kern.ZAHLUNGSZIELE):
            try:
                faellig = kern.faellig_am(self.v["datum"].get(), kern.ZAHLUNGSZIELE[self.ziel.current()])
            except (kern.Fehler, OverflowError):
                return  # Datum noch unvollständig
            self.v["faellig"].set(faellig)

    def ziel_anzeigen(self, *_):
        tage = kern.zahlungsziel(self.v["datum"].get(), self.v["faellig"].get())
        if not self.v["faellig"].get().strip():
            self.ziel.set(OHNE_ZIEL)
        else:
            self.ziel.set(f"{tage} Tage" if tage else "Eigenes Datum")

    def artikel_gewaehlt(self, a):
        """Füllt die Eingabefelder; die Position ist eine Kopie und bleibt änderbar."""
        self.abwaehlen()
        for s in ("text", "preis", "einheit", "satz"):
            self.p[s].set(a[s])
        self.p["arbeit"].set(a.get("arbeit", ""))
        self.p["menge"].set("1")

    def leeren(self):
        for s, wert in (("text", ""), ("menge", "1"), ("preis", ""), ("einheit", "Stunde"), ("satz", "19"),
                        ("arbeit", "")):
            self.p[s].set(wert)
        self.artikelwahl.setzen(None)
        self.abwaehlen()

    def zeigen(self):
        self.tab.delete(*self.tab.get_children())
        for i, p in enumerate(self.r["positionen"]):
            self.tab.insert("", "end", iid=str(i), values=(
                kern.einzeilig(p["text"]), p["menge"], p["einheit"], p["preis"], "–" if self.ku() else p["satz"]))
            if p is self.geladen:
                self.tab.selection_set(str(i))
                self.tab.see(str(i))
        s = kern.berechne(self.r, self.ku())
        self.summe["text"] = (f"Netto {kern.euro(s['netto'])}    USt {kern.euro(s['steuer'])}    "
                              f"Gesamt {kern.euro(s['brutto'])}")
        self.vorschau.aktualisieren()

    def index(self):
        a = self.tab.selection()
        return int(a[0]) if a else None

    def auswahl(self, _=None):
        i = self.index()
        if i is None:
            self.geladen = None
        elif self.r["positionen"][i] is not self.geladen:  # Verschieben behält Getipptes
            self.geladen = self.r["positionen"][i]
            for s, v in self.p.items():
                v.set(self.geladen.get(s, ""))
        self.knopfzustand()

    def knopfzustand(self):
        for knopf in self.nur_mit_auswahl:
            knopf.state(["!disabled" if self.geladen is not None else "disabled"])

    def abwaehlen(self):
        self.geladen = None
        self.tab.selection_remove(*self.tab.selection())
        self.knopfzustand()

    def geaendert(self):
        """Weichen die Eingabefelder von der gewählten Position ab?"""
        return self.geladen is not None and any(
            v.get().strip() != self.geladen.get(s, "") for s, v in self.p.items())

    def verschieben(self, von, nach):
        positionen = self.r["positionen"]
        if 0 <= nach < len(positionen) and nach != von:
            positionen.insert(nach, positionen.pop(von))
            self.zeigen()

    def schieben(self, schritt):
        i = self.index()
        if i is not None:
            self.auswahl()
            self.verschieben(i, i + schritt)

    def ziehen_beginnen(self, ereignis):
        zeile = self.tab.identify_row(ereignis.y)
        self.gezogen = int(zeile) if zeile else None

    def ziehen(self, ereignis):
        zeile = self.tab.identify_row(ereignis.y)
        if self.gezogen is None or not zeile or int(zeile) == self.gezogen:
            return
        self.tab.selection_set(str(self.gezogen))
        self.auswahl()
        self.tab.config(cursor="sb_v_double_arrow")
        self.verschieben(self.gezogen, int(zeile))
        self.gezogen = int(zeile)

    def ziehen_beenden(self, _=None):
        self.gezogen = None
        self.tab.config(cursor="")

    def eingabe(self):
        p = {s: v.get().strip() for s, v in self.p.items()}
        p["text"] = "\n".join(z.rstrip() for z in p["text"].splitlines())
        if not p["text"]:
            raise kern.Fehler("Bitte eine Beschreibung eingeben.")
        kern.zahl(p["menge"])
        kern.zahl(p["preis"])
        if not p["arbeit"]:
            del p["arbeit"]
        return p

    def hinzu(self):
        self.r["positionen"].append(self.eingabe())
        self.leeren()
        self.zeigen()

    def aendern(self):
        i = self.index()
        if i is not None:
            self.r["positionen"][i] = self.eingabe()
            self.leeren()
            self.zeigen()

    def entfernen(self):
        if self.index() is not None:
            del self.r["positionen"][self.index()]
            self.leeren()
            self.zeigen()

    def speichern(self, schliessen=True):
        # Eingetippte, noch nicht übernommene Position nicht stillschweigend verlieren
        if self.geaendert():
            raise kern.Fehler("Die Änderung an der gewählten Position ist noch nicht gespeichert "
                              "(„Änderung speichern“).")
        if self.index() is None and self.p["text"].get().strip():
            raise kern.Fehler("Die eingegebene Position ist noch nicht übernommen "
                              "(„Als neue Position“).")
        if self.kunde.wert_id is None:
            raise kern.Fehler("Bitte einen Kunden aus der Liste wählen.")
        self.r["kunde_id"] = self.kunde.wert_id
        for s, v in self.v.items():
            if not (s == "faellig" and not self.angebot and self.ziel.get() == OHNE_ZIEL):
                kern.datum(v.get())
            self.r[s] = v.get().strip()
        self.r.update(self.texte())
        sp = self.app.speicher
        self.r["id"] = (sp.angebot_speichern if self.angebot else sp.rechnung_speichern)(self.r)
        self.stand_merken()
        self.app.laden()
        if schliessen:
            self.destroy()

    def abschliessen(self):
        self.speichern(schliessen=False)
        erstellen = self.app.angebot_erstellen if self.angebot else self.app.festschreiben
        if erstellen(self.r["id"], self):
            self.destroy()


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
    "XRechnung speichern…": "export", "Archivordner öffnen": "ordner"}


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("E-Rechnung")
        self.geometry("860x600")
        fensterlage.merken(self, "Hauptfenster", (max((self.winfo_screenwidth() - 860) // 2, 0),
                                                  max((self.winfo_screenheight() - 600) // 3, 0)))
        self.speicher = beim_start_oeffnen(self)
        self.pruefer = []  # schalten die Knöpfe passend zur Auswahl
        buch = ttk.Notebook(self)
        buch.pack(fill="both", expand=True)
        # Manche Aktionen (Vorlagen, Sicherung) befüllen nicht alles neu
        buch.bind("<<NotebookTabChanged>>", lambda _: hasattr(self, "protokoll_laden") and self.protokoll_laden())
        r, an, k, ar, vl, f, pr, so, ei, pk, i = (ttk.Frame(buch, padding=12) for _ in range(11))
        buch.add(r, text="Rechnungen")
        buch.add(an, text="Angebote")
        buch.add(k, text="Kunden")
        buch.add(ar, text="Artikel")
        buch.add(vl, text="Vorlagen")
        buch.add(f, text="Meine Firma")
        buch.add(pr, text="Prüfen")
        buch.add(so, text="Speicherorte")
        buch.add(ei, text="Einstellungen")
        buch.add(pk, text="Protokoll")
        buch.add(i, text="Info")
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
        self.rtab = tabelle(r, [("Nummer", 120, "w"), ("Datum", 90, "w"), ("Kunde", 340, "w"),
                                ("Betrag", 110, "e"), ("Status", 200, "w")])
        self.rtab.tag_configure("überfällig", foreground="#b00020")
        rmenue = kontextmenue(
            self.rtab, ("Öffnen", self.oeffnen), ("Duplizieren", self.duplizieren),
            ("Festschreiben", self.abschliessen), ("Entwurf löschen", self.loeschen),
            ("Stornieren", self.storno), None, ("Als bezahlt markieren…", self.bezahlt),
            ("Zahlung zurücknehmen", self.zahlung_zuruecknehmen), None,
            ("ZUGFeRD-PDF speichern…", lambda: self.export("_ZUGFeRD.pdf")),
            ("XRechnung speichern…", lambda: self.export("_XRechnung.xml")),
            ("Archivordner öffnen", self.ordner))
        self.rtab.pack(fill="both", expand=True, pady=8)
        doppelklick(self.rtab, self.oeffnen)
        zahlung = ttk.Frame(r)
        zahlung.pack(fill="x", pady=(0, 8))
        zahlknoepfe = knoepfe(zahlung, ("Als bezahlt markieren…", self.bezahlt),
                              ("Zahlung zurücknehmen", self.zahlung_zuruecknehmen))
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
                a.get("nummer", ""), a["text"], a["einheit"], a["preis"], a["satz"]))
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
        offen, ueberfaellig = 0, 0
        for r in rechnungen:
            fest = bool(r["nummer"])
            kunde = r["kunde"] if fest else kunden.get(r["kunde_id"], {})
            ku = (r["kleinunternehmer"] if fest or r.get("storno_zu")
                  else self.speicher.absender_und_vorlage(r)[0].get("kleinunternehmer", False))
            status = kern.rechnungsstatus(r, zahlungen.get(r["id"]), stornierte)
            brutto = kern.berechne(r, ku)["brutto"]
            if status in ("offen", "überfällig"):
                offen += brutto
                ueberfaellig += brutto if status == "überfällig" else 0
            self.rtab.insert("", "end", iid=str(r["id"]), tags=(status,), values=(
                r["nummer"] or "–", r["datum"], kunde.get("name", "?"), kern.euro(brutto), status))
        self.offen["text"] = f"Offen: {kern.euro(offen)}" if offen else ""
        if ueberfaellig:
            self.offen["text"] += f", davon überfällig: {kern.euro(ueberfaellig)}"
        for tab, zeilen in auswahl:  # die Auswahl überlebt das Neubefüllen
            tab.selection_set([z for z in zeilen if tab.exists(z)])
        for pruefen in self.pruefer:
            pruefen()
        self.protokoll_laden()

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
        else:
            RechnungDialog(self, r)

    def loeschen(self):
        r = self.gewaehlt()
        if r["nummer"]:
            raise kern.Fehler("Festgeschriebene Rechnungen bleiben erhalten. Bitte stornieren.")
        if messagebox.askyesno("Entwurf löschen", "Diesen Entwurf endgültig löschen?"):
            self.speicher.entwurf_loeschen(r["id"])
            self.laden()

    def abschliessen(self):
        r = self.gewaehlt()
        if r["nummer"]:
            raise kern.Fehler("Bereits festgeschrieben.")
        self.festschreiben(r["id"], self)

    def festschreiben(self, rid, fenster):
        if not messagebox.askyesno(
                "Festschreiben", "Nummer vergeben und Rechnung festschreiben?\n"
                "Danach sind Änderungen nur noch über ein Storno möglich.", parent=fenster):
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
            shutil.copyfile(self.speicher.archiv / r["nummer"] / name, ziel)

    def ordner(self):
        r = self.gewaehlt()
        if r["nummer"]:
            os.startfile(self.speicher.archiv / r["nummer"])

    def kunde_bearbeiten(self):
        a = self.ktab.selection()
        if a:
            KundeDialog(self, self.speicher.kunde(int(a[0])))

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
