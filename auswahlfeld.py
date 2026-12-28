"""Auswahlfeld: scrollbare Liste zum Aufklappen, in der man durch Tippen suchen kann."""
import tkinter as tk
from tkinter import ttk

import kern

ZEILEN = 8  # sichtbare Zeilen, der Rest ist per Scrollen erreichbar


class Auswahlfeld(ttk.Frame):
    """Klick oder Pfeil klappt alle Einträge auf, ab drei Zeichen wird gefiltert.
    wert_id ist nur gesetzt, wenn wirklich ein Eintrag gewählt wurde."""

    def __init__(self, eltern, fenster, eintraege, felder, beschriftung,
                 wert_id=None, bei_wahl=None, breite=60):
        super().__init__(eltern)
        self.eintraege, self.felder, self.beschriftung = eintraege, felder, beschriftung
        self.bei_wahl, self.wert_id, self.treffer = bei_wahl, None, []
        self.text, self.still = tk.StringVar(), False
        self.feld = ttk.Entry(self, textvariable=self.text, width=breite)
        self.feld.pack(side="left", fill="x", expand=True)
        ttk.Button(self, text="▾", width=2, takefocus=False, command=self.umschalten).pack(side="left")

        # Liegt über dem Fensterinhalt, damit sich beim Aufklappen nichts verschiebt
        self.klappe = ttk.Frame(fenster, relief="solid", borderwidth=1)
        self.liste = tk.Listbox(self.klappe, activestyle="none", exportselection=False,
                                borderwidth=0, highlightthickness=0, font=("Segoe UI", 9))
        self.leiste = ttk.Scrollbar(self.klappe, orient="vertical", command=self.liste.yview)
        self.liste.config(yscrollcommand=self.leiste.set)
        self.liste.pack(side="left", fill="both", expand=True)

        self.text.trace_add("write", self.getippt)
        self.feld.bind("<Button-1>", lambda _: self.oeffnen())
        self.feld.bind("<Down>", lambda _: self.bewegen(1))
        self.feld.bind("<Up>", lambda _: self.bewegen(-1))
        self.feld.bind("<Return>", self.uebernehmen)
        self.feld.bind("<Tab>", lambda _: self.uebernehmen() and None)  # Fokus wandert weiter
        self.feld.bind("<Escape>", self.abbrechen)
        self.feld.bind("<FocusOut>", lambda _: self.after(150, self.fokus_verloren))
        self.liste.bind("<ButtonRelease-1>", self.uebernehmen)
        self.winfo_toplevel().bind("<Button-1>", self.daneben_geklickt, add="+")
        self.setzen(wert_id)

    def sperren(self):
        self.schliessen()
        for kind in self.winfo_children():
            kind.state(["disabled"])

    def focus_set(self):
        self.feld.focus_set()

    def setzen(self, wert_id):
        """Zeigt den Eintrag mit dieser ID an; bei None wird das Feld leer."""
        eintrag = next((e for e in self.eintraege if e["id"] == wert_id), None)
        self.still = True
        self.text.set(self.beschriftung(eintrag) if eintrag else "")
        self.still = False
        self.wert_id = eintrag["id"] if eintrag else None
        self.schliessen()

    def offen(self):
        return bool(self.klappe.winfo_manager())

    def getippt(self, *_):
        if self.still:
            return
        self.wert_id = None
        if self.offen() or len(self.text.get().strip()) >= kern.SUCHE_AB:
            self.oeffnen()

    def oeffnen(self):
        if self.feld.instate(["disabled"]):
            return
        # Steht schon eine Auswahl im Feld, ist das kein Suchtext: alles anzeigen
        suche = "" if self.wert_id is not None else self.text.get().strip()
        self.treffer = kern.suchen(self.eintraege, suche, self.felder)
        self.liste.delete(0, "end")
        for e in self.treffer:
            self.liste.insert("end", self.beschriftung(e))
        if not self.treffer:
            self.liste.insert("end", "Keine Treffer")
        self.liste.config(height=min(self.liste.size(), ZEILEN))
        if self.liste.size() > ZEILEN:  # Scrollleiste nur, wenn es etwas zu scrollen gibt
            self.leiste.pack(side="right", fill="y", before=self.liste)
        else:
            self.leiste.pack_forget()
        self.klappe.place(in_=self, x=0, rely=1, relwidth=1)
        self.klappe.lift()
        if self.wert_id is not None:
            self.markieren(next(i for i, e in enumerate(self.treffer) if e["id"] == self.wert_id))
        elif self.treffer and len(suche) >= kern.SUCHE_AB:
            self.markieren(0)  # nur bei einer Suche ist der erste Treffer vorgemerkt

    def markieren(self, zeile):
        self.liste.selection_clear(0, "end")
        self.liste.selection_set(zeile)
        self.liste.see(zeile)

    def umschalten(self):
        self.feld.focus_set()
        if self.offen():
            self.schliessen()
        else:
            self.oeffnen()

    def bewegen(self, schritt):
        if not self.offen():
            self.oeffnen()
        elif self.treffer:
            jetzt = self.liste.curselection()
            neu = jetzt[0] + schritt if jetzt else 0
            self.markieren(min(max(neu, 0), len(self.treffer) - 1))
        return "break"

    def uebernehmen(self, _=None):
        jetzt = self.liste.curselection()
        if not self.offen() or not jetzt or jetzt[0] >= len(self.treffer):
            return None
        eintrag = self.treffer[jetzt[0]]
        self.setzen(eintrag["id"])
        self.feld.icursor("end")
        if self.bei_wahl:
            self.bei_wahl(eintrag)
        return "break"

    def abbrechen(self, _=None):
        if self.offen():
            self.schliessen()
            return "break"

    def schliessen(self):
        self.klappe.place_forget()

    def daneben_geklickt(self, ereignis):
        pfad = str(ereignis.widget)
        if self.winfo_exists() and not any(
                pfad == str(w) or pfad.startswith(str(w) + ".") for w in (self, self.klappe)):
            self.schliessen()

    def fokus_verloren(self):
        if self.winfo_exists():
            aktiv = str(self.focus_get())
            if not aktiv.startswith((str(self), str(self.klappe))):
                self.schliessen()
