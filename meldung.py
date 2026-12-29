"""Meldungsfenster mit deutschen Knöpfen; die von Windows folgen der Sprache des Systems."""
import tkinter as tk
from tkinter import ttk


class Meldung(tk.Toplevel):
    """Zeigt Text und Knöpfe; antwort ist die Beschriftung des gedrückten Knopfs."""

    def __init__(self, eltern, titel, text, knoepfe, vorgabe, abbruch, bild):
        super().__init__(eltern)
        self.title(titel)
        self.resizable(False, False)
        self.antwort = abbruch
        oben = ttk.Frame(self, padding=(16, 16, 16, 8))
        oben.pack(fill="both", expand=True)
        ttk.Label(oben, image=f"::tk::icons::{bild}").pack(side="left", anchor="n", padx=(0, 14))
        ttk.Label(oben, text=text, wraplength=420, justify="left").pack(side="left", anchor="w")
        unten = ttk.Frame(self, padding=(16, 4, 16, 14))
        unten.pack(fill="x")
        self.knoepfe = {}
        for name in reversed(knoepfe):
            knopf = ttk.Button(unten, text=name, command=lambda n=name: self.waehlen(n))
            knopf.pack(side="right", padx=(6, 0))
            knopf.bind("<Return>", lambda _, n=name: self.waehlen(n))
            self.knoepfe[name] = knopf
        self.vorgabe = self.knoepfe[vorgabe or knoepfe[0]]
        self.protocol("WM_DELETE_WINDOW", lambda: self.waehlen(abbruch))
        self.bind("<Escape>", lambda _: self.waehlen(abbruch))

    def waehlen(self, name):
        self.antwort = name
        self.destroy()


def _aktives_fenster():
    """Sonst läge die Rückfrage am Hauptfenster und womöglich hinter einem Bearbeitungsfenster."""
    wurzel = tk._get_default_root()
    try:
        fokus = wurzel.focus_get()
    except (KeyError, tk.TclError):  # Fokus in einer aufgeklappten Liste
        fokus = None
    return fokus.winfo_toplevel() if fokus else wurzel


def frage(titel, text, knoepfe, vorgabe=None, abbruch=None, bild="question", parent=None):
    """Hält an, bis ein Knopf gedrückt ist, und liefert dessen Beschriftung."""
    eltern = parent or _aktives_fenster()
    davor = eltern.grab_current()
    fenster = Meldung(eltern, titel, text, knoepfe, vorgabe, abbruch or knoepfe[-1], bild)
    fenster.update_idletasks()
    ueber = eltern.winfo_toplevel()
    if ueber.winfo_viewable():  # beim Start ist das Hauptfenster noch verborgen
        fenster.transient(ueber)
        x = ueber.winfo_rootx() + (ueber.winfo_width() - fenster.winfo_reqwidth()) // 2
        y = ueber.winfo_rooty() + (ueber.winfo_height() - fenster.winfo_reqheight()) // 3
    else:
        x = (fenster.winfo_screenwidth() - fenster.winfo_reqwidth()) // 2
        y = (fenster.winfo_screenheight() - fenster.winfo_reqheight()) // 3
    fenster.geometry(f"+{max(x, 0)}+{max(y, 0)}")
    fenster.wait_visibility()
    fenster.grab_set()
    fenster.vorgabe.focus_force()
    fenster.wait_window()
    if davor is not None and davor.winfo_exists():  # der Dialog darunter bleibt gesperrt
        davor.grab_set()
    return fenster.antwort


def askyesno(titel, text, parent=None, icon="question", default="yes"):
    return frage(titel, text, ("Ja", "Nein"), "Nein" if default == "no" else "Ja", "Nein", icon,
                 parent) == "Ja"


def askokcancel(titel, text, parent=None, icon="question"):
    return frage(titel, text, ("OK", "Abbrechen"), bild=icon, parent=parent) == "OK"


def showinfo(titel, text, parent=None):
    frage(titel, text, ("OK",), bild="information", parent=parent)


def showwarning(titel, text, parent=None):
    frage(titel, text, ("OK",), bild="warning", parent=parent)


def showerror(titel, text, parent=None):
    frage(titel, text, ("OK",), bild="error", parent=parent)
