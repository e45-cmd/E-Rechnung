"""Rückfrage vor dem endgültigen Löschen einer Testrechnung."""
import tkinter as tk
from tkinter import ttk

from dialoge import Dialog


class TestLoeschenDialog(Dialog):
    def __init__(self, app, rid):
        betroffen = app.speicher.test_verbund(rid)  # lehnt echte Rechnungen ab
        nummer = app.speicher.rechnung(rid)["nummer"]
        super().__init__(app, "Testrechnung löschen")
        self.rid, self.nummer = rid, nummer
        namen = " und ".join(r["nummer"] or "Storno-Entwurf" for r in betroffen)
        ttk.Label(self.rahmen, wraplength=430, foreground="#b00020", text=
                  f"{namen} wird endgültig gelöscht: Eintrag, Zahlungsvermerk und Dateien. Das lässt "
                  "sich nicht rückgängig machen. Vorhandene Sicherungen bleiben unberührt. Die Nummer "
                  "wird nicht erneut vergeben.").grid(row=0, column=0, columnspan=2, sticky="w")
        self.bestaetigung, self.grund = tk.StringVar(self), tk.StringVar(self)
        for zeile, titel, variable in ((1, f"Zur Bestätigung {nummer} eintippen", self.bestaetigung),
                                       (2, "Begründung (steht im Protokoll)", self.grund)):
            ttk.Label(self.rahmen, text=titel).grid(row=zeile, column=0, sticky="w", pady=(8, 0), padx=(0, 8))
            ttk.Entry(self.rahmen, textvariable=variable, width=28).grid(row=zeile, column=1, pady=(8, 0))
            variable.trace_add("write", self.pruefen)
        self.knopf = ttk.Button(self.rahmen, text="Endgültig löschen", command=self.loeschen)
        self.knopf.grid(row=3, column=1, sticky="e", pady=(12, 0))
        self.pruefen()

    def pruefen(self, *_):
        bereit = self.bestaetigung.get().strip() == self.nummer and self.grund.get().strip()
        self.knopf.state(["!disabled" if bereit else "disabled"])

    def loeschen(self):
        try:
            self.app.speicher.test_loeschen(self.rid, self.bestaetigung.get(), self.grund.get())
        finally:
            self.app.laden()
        self.destroy()
