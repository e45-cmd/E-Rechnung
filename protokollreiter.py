"""Reiter „Protokoll“: Änderungen ansehen, durchsuchen, als CSV ausgeben."""
import tkinter as tk
from tkinter import filedialog, ttk

import protokoll
from dialoge import knoepfe, tabelle


def protokoll_reiter(app, eltern):
    """Baut den Reiter und liefert die Funktion, die ihn neu befüllt."""
    kopf = ttk.Frame(eltern)
    kopf.pack(fill="x")
    ttk.Label(kopf, text="Suchen").pack(side="left", padx=(0, 6))
    suche = tk.StringVar(app)
    ttk.Entry(kopf, textvariable=suche, width=32).pack(side="left")
    stand = ttk.Label(kopf)
    stand.pack(side="right")

    def speichern():
        ziel = filedialog.asksaveasfilename(initialfile="Protokoll.csv", defaultextension=".csv",
                                            filetypes=[("CSV", "*.csv")])
        if ziel:
            protokoll.als_csv(app.speicher.db, ziel, suche.get())

    knoepfe(eltern, ("Als CSV speichern…", speichern)).pack(side="bottom", anchor="w")
    liste = tabelle(eltern, [("Zeit", 130, "w"), ("Benutzer", 90, "w"), ("Aktion", 150, "w"),
                             ("Art", 100, "w"), ("Objekt", 110, "w"), ("Beschreibung", 220, "w")])
    liste.pack(fill="both", expand=True, pady=8)

    def zeigen(*_):
        liste.delete(*liste.get_children())
        for zeile in protokoll.eintraege(app.speicher.db, suche.get()):
            liste.insert("", "end", values=zeile)
        meldung = protokoll.pruefen(app.speicher.db)
        stand.config(text=meldung or "Prüfsummen in Ordnung", foreground="#b00020" if meldung else "gray")

    suche.trace_add("write", zeigen)
    return zeigen
