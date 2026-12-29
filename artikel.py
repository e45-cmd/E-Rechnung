"""Reiter „Artikel“: wiederverwendbare Leistungen und Waren."""
import tkinter as tk
from tkinter import ttk

import kern
from dialoge import (Dialog, Textfeld, doppelklick, knoepfe, kontextmenue, mit_auswahl, nicht_geoeffnet,
                     offenes_fenster, tabelle)
import meldung as messagebox


class ArtikelDialog(Dialog):
    modal = False

    def __init__(self, app, artikel):
        super().__init__(app, "Artikel")
        self.artikel = artikel
        self.v = {}
        felder = (("nummer", "Artikelnummer", None), ("text", "Beschreibung *", None),
                  ("einheit", "Einheit", list(kern.EINHEITEN)), ("preis", "Preis netto *", None),
                  ("waehrung", "Standardwährung", list(kern.WAEHRUNGEN.values())),
                  ("satz", "USt % (0 = Reverse Charge EU)", kern.SAETZE))
        vorgabe = {"einheit": "Stück", "satz": "19"}
        for i, (s, titel, werte) in enumerate(felder):
            wert = artikel.get(s, vorgabe.get(s, ""))
            if s == "waehrung":
                wert = kern.WAEHRUNGEN[kern.waehrung(artikel)]
            ttk.Label(self.rahmen, text=titel).grid(row=i, column=0, sticky="w", pady=2, padx=(0, 10))
            self.v[s] = tk.StringVar(value=wert)
            if s == "text":
                feld = Textfeld(self.rahmen, self.v[s], width=50, height=4)
            elif werte:
                feld = ttk.Combobox(self.rahmen, textvariable=self.v[s], values=werte,
                                    state="readonly", width=16 if s == "waehrung" else 12)
            else:
                feld = ttk.Entry(self.rahmen, textvariable=self.v[s], width=44)
            feld.grid(row=i, column=1, sticky="w", pady=2)
        self.arbeit = tk.StringVar(value=artikel.get("arbeit", ""))
        ttk.Checkbutton(self.rahmen, text="Arbeitskosten (Lohn, Fahrt, Maschinen; kein Material)",
                        variable=self.arbeit, onvalue="1", offvalue="").grid(
            row=len(felder), column=1, sticky="w", pady=2)
        ttk.Button(self.rahmen, text="Speichern", command=self.speichern).grid(
            row=len(felder) + 1, column=1, sticky="e", pady=(10, 0))
        self.stand_merken()

    def schluessel(self):
        return "artikel", self.artikel.get("id")

    def stand(self):
        return [v.get() for v in self.v.values()], self.arbeit.get()

    def speichern(self):
        a = {s: v.get().strip() for s, v in self.v.items()}
        a["waehrung"] = kern.waehrung_von_auswahl(a["waehrung"])
        if a["waehrung"] == "EUR":
            del a["waehrung"]  # ohne Angabe gilt Euro, so bleiben ältere Artikel unverändert
        if self.arbeit.get():
            a["arbeit"] = "1"
        if self.artikel.get("id"):
            a["id"] = self.artikel["id"]
        self.app.speicher.artikel_speichern(a)
        self.destroy()
        self.app.laden()


def artikel_reiter(app, eltern):
    """Baut den Reiter und liefert die Tabelle zum Befüllen."""
    def gewaehlt():
        auswahl = tab.selection()
        if not auswahl:
            raise kern.Fehler("Bitte zuerst einen Artikel auswählen.")
        return next(a for a in app.speicher.artikel() if a["id"] == int(auswahl[0]))

    def bearbeiten():
        a = gewaehlt()
        if not offenes_fenster(app, "artikel", a["id"]):
            ArtikelDialog(app, a)

    def loeschen():
        a = gewaehlt()
        nicht_geoeffnet(app, "artikel", a["id"], "Dieser Artikel")
        if messagebox.askyesno("Artikel löschen", f"„{kern.einzeilig(a['text'])}“ endgültig löschen?"):
            app.speicher.artikel_loeschen(a["id"])
            app.laden()

    leiste = knoepfe(eltern, ("Neuer Artikel", lambda: ArtikelDialog(app, {})),
                     ("Bearbeiten", bearbeiten), ("Löschen", loeschen))
    leiste.pack(anchor="w")
    tab = tabelle(eltern, [("Nummer", 100, "w"), ("Beschreibung", 400, "w"), ("Einheit", 90, "w"),
                           ("Preis netto", 110, "e"), ("USt %", 60, "e")])
    tab.pack(fill="both", expand=True, pady=8)
    doppelklick(tab, bearbeiten)
    menue = kontextmenue(tab, ("Bearbeiten", bearbeiten), ("Löschen", loeschen))
    app.pruefer.append(mit_auswahl(tab, leiste.winfo_children()[1:], menue))
    return tab
