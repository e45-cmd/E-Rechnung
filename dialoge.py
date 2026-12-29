"""Gemeinsame Bausteine der Oberfläche."""
import tkinter as tk
from tkinter import ttk

import fensterlage
import kern
import meldung as messagebox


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
    """Rechtsklick auf eine Zeile wählt sie aus und öffnet das Menü. eintraege: (Text, Befehl),
    None ergibt eine Trennlinie."""
    menue = tk.Menu(tab, tearoff=False)
    for eintrag in eintraege:
        if eintrag is None:
            menue.add_separator()
        else:
            menue.add_command(label=eintrag[0], command=eintrag[1])

    def zeigen(ereignis):
        zeile = tab.identify_row(ereignis.y)
        if zeile:
            tab.selection_set(zeile)
            tab.focus(zeile)
            menue.tk_popup(ereignis.x_root, ereignis.y_root)

    tab.bind("<Button-3>", zeigen)
    return menue


def nach_auswahl(tab, knoepfe, menue, erlaubt):
    """Graut Knöpfe und Menüeinträge aus, die gerade nicht passen. knoepfe: Liste von Buttons,
    erlaubt() liefert die Beschriftungen, die anklickbar sind. Liefert die Funktion zum Auffrischen."""
    def pruefen(_=None):
        an = erlaubt()
        for knopf in knoepfe:
            knopf.state(["!disabled" if knopf.cget("text") in an else "disabled"])
        for i in range(menue.index("end") + 1):
            if menue.type(i) == "command":
                menue.entryconfig(i, state="normal" if menue.entrycget(i, "label") in an else "disabled")

    tab.bind("<<TreeviewSelect>>", pruefen, add="+")
    menue.config(postcommand=pruefen)
    pruefen()
    return pruefen


def mit_auswahl(tab, knoepfe, menue):
    """Für Listen, deren Aktionen nur eine gewählte Zeile brauchen (alles außer „Neu …“)."""
    return nach_auswahl(tab, knoepfe, menue, lambda: {
        menue.entrycget(i, "label") for i in range(menue.index("end") + 1)
        if menue.type(i) == "command"} if tab.selection() else set())


def doppelklick(tab, befehl):
    """Nur auf einer Zeile, nicht auf der Überschrift oder der leeren Fläche."""
    tab.bind("<Double-1>", lambda e: befehl() if tab.identify_row(e.y) else None)


def formular(eltern, felder, werte):
    variablen = {}
    for i, (schluessel, titel) in enumerate(felder):
        ttk.Label(eltern, text=titel).grid(row=i, column=0, sticky="w", pady=2, padx=(0, 10))
        v = tk.StringVar(value=werte.get(schluessel, ""))
        ttk.Entry(eltern, textvariable=v, width=44).grid(row=i, column=1, sticky="ew", pady=2)
        variablen[schluessel] = v
    return variablen


class Rollbereich(ttk.Frame):
    """Fläche, die senkrecht rollt, sobald ihr Inhalt nicht ins Fenster passt. Inhalt kommt in .innen."""

    def __init__(self, eltern, rand=12):
        super().__init__(eltern)
        farbe = ttk.Style(self).lookup("TFrame", "background") or None
        self.flaeche = tk.Canvas(self, highlightthickness=0, borderwidth=0, background=farbe,
                                 width=1, height=1, yscrollincrement=20)
        self.leiste = ttk.Scrollbar(self, orient="vertical", command=self.flaeche.yview)
        self.flaeche.config(yscrollcommand=self.leiste.set)
        self.flaeche.pack(side="left", fill="both", expand=True)
        self.innen = ttk.Frame(self.flaeche, padding=rand)
        fenster = self.flaeche.create_window(0, 0, window=self.innen, anchor="nw")
        self.flaeche.bind("<Configure>", lambda e: (self.flaeche.itemconfigure(fenster, width=e.width),
                                                    self.anpassen()))
        self.innen.bind("<Configure>", lambda _: self.anpassen())
        # am Fenster gebunden: Das Rad wirkt so über jedem Element im Bereich
        self.winfo_toplevel().bind("<MouseWheel>", self.rad, add="+")

    def rollbar(self):
        return self.innen.winfo_reqheight() > self.flaeche.winfo_height()

    def anpassen(self):
        self.flaeche.config(scrollregion=(0, 0, 0, self.innen.winfo_reqheight()))
        if self.rollbar():
            self.leiste.pack(side="right", fill="y", before=self.flaeche)
        else:
            self.leiste.pack_forget()
            self.flaeche.yview_moveto(0)

    def rad(self, ereignis):
        if str(ereignis.widget).startswith(f"{self}.") and self.rollbar():
            self.flaeche.yview_scroll(-ereignis.delta // 40, "units")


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


def offene_fenster(app):
    """Die Bearbeitungsfenster, neben denen das Hauptfenster benutzbar bleibt."""
    return [w for w in app.winfo_children() if isinstance(w, Dialog) and not w.modal and w.winfo_exists()]


def offenes_fenster(app, art, kennung):
    """Holt das Fenster zu diesem Datensatz nach vorn, falls es schon offen ist. Zwei Fenster zum
    selben Datensatz würden sich gegenseitig überschreiben."""
    for fenster in offene_fenster(app):
        if kennung is not None and fenster.schluessel() == (art, kennung):
            fenster.hervorholen()
            return fenster
    return None


def nicht_geoeffnet(app, art, kennung, was):
    if offenes_fenster(app, art, kennung):
        raise kern.Fehler(f"{was} ist noch in einem Fenster geöffnet. Bitte dieses zuerst schließen.")


def alle_geschlossen(app, vorhaben):
    """Vor allem, was die Datenbank wechselt oder das Programm neu startet."""
    if fenster := offene_fenster(app):
        fenster[0].hervorholen()
        raise kern.Fehler(f"Bitte zuerst alle Bearbeitungsfenster schließen, dann {vorhaben}.")


class Dialog(tk.Toplevel):
    modal = True  # Rückfragen sperren das Hauptfenster, Bearbeitungsfenster nicht

    def __init__(self, app, titel):
        super().__init__(app)
        self.app = app
        self.title(titel)
        if self.modal:
            self.transient(app)  # „transient“ nähme die Knöpfe zum Minimieren und Maximieren
        # Jede Dialogart merkt sich ihre eigene Position; anfangs über dem Hauptfenster
        self.anfangslage = (app.winfo_x() + 40, app.winfo_y() + 40)
        self.lage_gemerkt = fensterlage.merken(self, getattr(self, "lagename", type(self).__name__),
                                             self.anfangslage)
        gleiche = [w for w in offene_fenster(app) if w is not self and type(w) is type(self)]
        if gleiche and gleiche[-1].state() == "normal":  # versetzt, nicht deckungsgleich
            self.geometry(f"+{gleiche[-1].winfo_x() + 30}+{gleiche[-1].winfo_y() + 30}")
            self.lage_gemerkt = True
        self.rahmen = ttk.Frame(self, padding=14)
        self.rahmen.pack(fill="both", expand=True)
        self.after(50, self.grab_set if self.modal else self.focus_set)
        self.gemerkter_stand = None
        self.protocol("WM_DELETE_WINDOW", self.schliessen)
        self.bind("<Escape>", lambda _: self.schliessen())

    def schluessel(self):
        """(Art, Nummer in der Datenbank) des bearbeiteten Datensatzes, sonst None."""
        return None

    def hervorholen(self):
        if self.state() == "iconic":
            self.deiconify()
        self.lift()
        self.focus_force()

    def aktualisieren(self):
        """Übernimmt, was inzwischen im Hauptfenster geändert wurde."""

    def neu_laden(self):
        unveraendert = self.stand() == self.gemerkter_stand
        self.aktualisieren()
        if unveraendert:  # nur das Übernommene ist keine ungespeicherte Änderung
            self.stand_merken()

    def stand(self):
        """Die Eingaben, deren Verlust beim Schließen eine Rückfrage wert ist."""
        return None

    def stand_merken(self):
        self.gemerkter_stand = self.stand()

    def schliessen(self):
        if self.stand() != self.gemerkter_stand and not messagebox.askyesno(
                "Änderungen verwerfen?", "Die Änderungen sind nicht gespeichert. Trotzdem schließen?",
                parent=self, icon="warning", default="no"):
            return
        self.destroy()

    def report_callback_exception(self, *args):
        self.app.report_callback_exception(*args)
