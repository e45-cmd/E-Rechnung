"""Dialog zum Anlegen und Bearbeiten eines Kunden."""
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

import anlagen
import kern
from datumsfeld import Datumsfeld
from dialoge import Dialog, formular, knoepfe, tabelle


class KundeDialog(Dialog):
    modal = False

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
        self.anlagen_aufbauen(zeile + 1)
        ttk.Button(self.rahmen, text="Speichern", command=self.speichern).grid(
            row=zeile + 2, column=1, sticky="e", pady=(10, 0))
        self.stand_merken()

    def schluessel(self):
        return "kunde", self.kunde.get("id")

    def anlagen_aufbauen(self, zeile):
        self.anlagen = [dict(a) for a in self.kunde.get("anlagen", [])]
        rahmen = ttk.LabelFrame(self.rahmen, text="Diese Dateien immer an Rechnungen anhängen (PDF)",
                                padding=8)
        rahmen.grid(row=zeile, column=0, columnspan=2, sticky="we", pady=(10, 0))
        self.liste = tabelle(rahmen, [("Bezeichnung", 210, "w"), ("Datei", 190, "w"),
                                      ("gültig bis", 90, "w")], 3)
        self.liste.pack(fill="x")
        felder = ttk.Frame(rahmen)
        felder.pack(fill="x", pady=6)
        self.titel, self.gueltig = tk.StringVar(self), tk.StringVar(self)
        ttk.Label(felder, text="Bezeichnung").pack(side="left")
        ttk.Entry(felder, textvariable=self.titel, width=28).pack(side="left", padx=(6, 12))
        ttk.Label(felder, text="gültig bis (optional)").pack(side="left")
        Datumsfeld(felder, self, self.gueltig).pack(side="left", padx=6)
        leiste = knoepfe(rahmen, ("Datei hinzufügen…", self.datei_waehlen),
                         ("Entfernen", self.datei_entfernen))
        leiste.pack(anchor="w")
        self.liste.bind("<<TreeviewSelect>>", self.anlage_gewaehlt)
        self.titel.trace_add("write", self.anlage_geaendert)
        self.gueltig.trace_add("write", self.anlage_geaendert)
        self.anlagen_zeigen()

    def anlagen_zeigen(self):
        self.liste.delete(*self.liste.get_children())
        for i, a in enumerate(self.anlagen):
            self.liste.insert("", "end", iid=str(i), values=(a["titel"], a["name"], a.get("gueltig_bis", "")))

    def anlage_index(self):
        a = self.liste.selection()
        return int(a[0]) if a else None

    def anlage_gewaehlt(self, _=None):
        i = self.anlage_index()
        if i is not None:
            a = dict(self.anlagen[i])
            self.titel.set(a["titel"])
            self.gueltig.set(a.get("gueltig_bis", ""))

    def anlage_geaendert(self, *_):
        i = self.anlage_index()
        if i is not None:
            a = self.anlagen[i]
            a["titel"], a["gueltig_bis"] = self.titel.get(), self.gueltig.get()
            self.liste.item(str(i), values=(a["titel"], a["name"], a["gueltig_bis"]))

    def datei_waehlen(self):
        pfad = filedialog.askopenfilename(parent=self, filetypes=[("PDF", "*.pdf")])
        if pfad:
            self.anlage_hinzu(pfad)

    def anlage_hinzu(self, pfad):
        name = Path(pfad).name
        self.anlagen.append({"titel": Path(pfad).stem, "name": name, "gueltig_bis": "", "quelle": str(pfad)})
        self.anlagen_zeigen()
        self.liste.selection_set(str(len(self.anlagen) - 1))

    def datei_entfernen(self):
        i = self.anlage_index()
        if i is not None:
            self.liste.selection_set([])
            del self.anlagen[i]
            self.titel.set("")
            self.gueltig.set("")
            self.anlagen_zeigen()

    def stand(self):
        return ([v.get() for v in self.v.values()], self.land.get(), [dict(a) for a in self.anlagen])

    def speichern(self):
        k = {s: v.get().strip() for s, v in self.v.items()}
        if not k["name"]:
            raise kern.Fehler("Bitte mindestens den Namen angeben.")
        if self.kunde.get("id"):
            k["id"] = self.kunde["id"]
        k["land"] = self.laender[self.land.get()]
        if self.anlagen:
            k["anlagen"] = anlagen.uebernehmen(self.app.speicher, self.anlagen)
        self.app.speicher.kunde_speichern(k)
        self.destroy()
        self.app.laden()
