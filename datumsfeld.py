"""Datumsfeld (TT.MM.JJJJ) zum Tippen, mit aufklappbarem Kalender."""
import calendar
import tkinter as tk
from datetime import date
from tkinter import ttk

import kern

MONATE = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August",
          "September", "Oktober", "November", "Dezember")


class Datumsfeld(ttk.Frame):
    def __init__(self, eltern, fenster, variable):
        super().__init__(eltern)
        self.variable, self.fenster = variable, fenster
        self.feld = ttk.Entry(self, textvariable=variable, width=12)
        self.feld.pack(side="left")
        ttk.Button(self, text="▾", width=2, takefocus=False, command=self.umschalten).pack(side="left")
        self.klappe = ttk.Frame(fenster, relief="solid", borderwidth=1, padding=4)
        self.feld.bind("<Escape>", self.abbrechen)
        self.feld.bind("<Down>", lambda _: self.oeffnen())
        self.winfo_toplevel().bind("<Button-1>", self.daneben_geklickt, add="+")

    def offen(self):
        return bool(self.klappe.winfo_manager())

    def umschalten(self):
        self.schliessen() if self.offen() else self.oeffnen()

    def sperren(self):
        for kind in self.winfo_children():
            kind.state(["disabled"])

    def abbrechen(self, _=None):
        if self.offen():
            self.schliessen()
            return "break"  # sonst schlösse Esc auch das Fenster

    def oeffnen(self):
        if self.feld.instate(["disabled"]):
            return
        try:
            tag = kern.datum(self.variable.get())
        except kern.Fehler:
            tag = date.today()
        self.zeichnen(tag.year, tag.month)
        self.klappe.update_idletasks()
        # Reicht der Platz nach rechts nicht, klappt der Kalender nach links auf
        links = self.winfo_rootx() - self.fenster.winfo_rootx()
        if links + self.klappe.winfo_reqwidth() > self.fenster.winfo_width():
            self.klappe.place(in_=self, relx=1, rely=1, anchor="ne")
        else:
            self.klappe.place(in_=self, relx=0, rely=1, anchor="nw")
        self.klappe.lift()

    def zeichnen(self, jahr, monat):
        for kind in self.klappe.winfo_children():
            kind.destroy()

        def blaettern(monate):
            j, m = divmod(jahr * 12 + monat - 1 + monate, 12)
            if 1 <= j <= 9999:
                self.zeichnen(j, m + 1)

        for spalte, text, schritt in ((0, "«", -12), (1, "‹", -1), (5, "›", 1), (6, "»", 12)):
            ttk.Button(self.klappe, text=text, width=3, style="Toolbutton",
                       command=lambda s=schritt: blaettern(s)).grid(row=0, column=spalte)
        ttk.Label(self.klappe, text=f"{MONATE[monat - 1]} {jahr}", anchor="center").grid(
            row=0, column=2, columnspan=3, sticky="ew")
        for i, name in enumerate(("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")):
            ttk.Label(self.klappe, text=name, anchor="center").grid(row=1, column=i)
        for z, woche in enumerate(calendar.monthcalendar(jahr, monat), 2):
            for i, tag in enumerate(woche):
                if tag:
                    ttk.Button(self.klappe, text=str(tag), width=3, style="Toolbutton",
                               command=lambda t=tag: self.waehlen(date(jahr, monat, t))
                               ).grid(row=z, column=i)
        ttk.Button(self.klappe, text="Heute", command=lambda: self.waehlen(date.today())).grid(
            row=8, column=0, columnspan=7, pady=(4, 0))

    def waehlen(self, tag):
        self.variable.set(f"{tag:%d.%m.%Y}")
        self.schliessen()

    def schliessen(self):
        self.klappe.place_forget()

    def daneben_geklickt(self, ereignis):
        pfad = str(ereignis.widget)
        if self.winfo_exists() and not any(
                pfad == str(w) or pfad.startswith(str(w) + ".") for w in (self, self.klappe)):
            self.schliessen()
