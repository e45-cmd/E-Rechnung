"""Gemeinsame Bausteine der Oberfläche."""
import tkinter as tk
from tkinter import ttk

import fensterlage


def tabelle(eltern, spalten, hoehe=12):
    """spalten: Liste aus (Titel, Breite, Ausrichtung)"""
    t = ttk.Treeview(eltern, columns=[s[0] for s in spalten], show="headings",
                     height=hoehe, selectmode="browse")
    for titel, breite, anker in spalten:
        t.heading(titel, text=titel, anchor=anker)
        t.column(titel, width=breite, anchor=anker)
    return t


def knoepfe(eltern, *eintraege):
    f = ttk.Frame(eltern)
    for text, befehl in eintraege:
        ttk.Button(f, text=text, command=befehl).pack(side="left", padx=(0, 6))
    return f


def kontextmenue(tab, *eintraege):
    """Rechtsklick auf eine Zeile wählt sie aus und öffnet das Menü. eintraege: (Text, Befehl)"""
    menue = tk.Menu(tab, tearoff=False)
    for text, befehl in eintraege:
        menue.add_command(label=text, command=befehl)

    def zeigen(ereignis):
        zeile = tab.identify_row(ereignis.y)
        if zeile:
            tab.selection_set(zeile)
            tab.focus(zeile)
            menue.tk_popup(ereignis.x_root, ereignis.y_root)

    tab.bind("<Button-3>", zeigen)
    return menue


def formular(eltern, felder, werte):
    variablen = {}
    for i, (schluessel, titel) in enumerate(felder):
        ttk.Label(eltern, text=titel).grid(row=i, column=0, sticky="w", pady=2, padx=(0, 10))
        v = tk.StringVar(value=werte.get(schluessel, ""))
        ttk.Entry(eltern, textvariable=v, width=44).grid(row=i, column=1, sticky="ew", pady=2)
        variablen[schluessel] = v
    return variablen


class Textfeld(tk.Text):
    """Mehrzeiliges Eingabefeld, das mit einer StringVar verbunden ist. Tab springt weiter."""

    def __init__(self, eltern, variable, **optionen):
        super().__init__(eltern, font=("Segoe UI", 9), wrap="word", undo=True, **optionen)
        self.variable = variable
        variable.trace_add("write", self._aus_variable)
        self.bind("<<Modified>>", self._in_variable)
        self.bind("<Tab>", lambda _: self.tk_focusNext().focus_set() or "break")
        self.bind("<Shift-Tab>", lambda _: self.tk_focusPrev().focus_set() or "break")
        self._aus_variable()

    def _aus_variable(self, *_):
        if self.get("1.0", "end-1c") != self.variable.get():
            self.delete("1.0", "end")
            self.insert("1.0", self.variable.get())

    def _in_variable(self, _=None):
        if self.edit_modified():
            self.variable.set(self.get("1.0", "end-1c"))
            self.edit_modified(False)


class Dialog(tk.Toplevel):
    def __init__(self, app, titel):
        super().__init__(app)
        self.app = app
        self.title(titel)
        self.transient(app)
        # Jede Dialogart merkt sich ihre eigene Position; anfangs über dem Hauptfenster
        self.anfangslage = (app.winfo_x() + 40, app.winfo_y() + 40)
        self.lage_gemerkt = fensterlage.merken(self, getattr(self, "lagename", type(self).__name__),
                                             self.anfangslage)
        self.rahmen = ttk.Frame(self, padding=14)
        self.rahmen.pack(fill="both", expand=True)
        self.after(50, self.grab_set)

    def report_callback_exception(self, *args):
        self.app.report_callback_exception(*args)
