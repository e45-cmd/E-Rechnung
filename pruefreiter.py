"""Reiter „Prüfen“."""
import tkinter as tk
from tkinter import filedialog, ttk

import pruefung


def pruef_reiter(app, eltern):
    def waehlen():
        pfad = filedialog.askopenfilename(
            title="E-Rechnung prüfen", initialdir=app.speicher.archiv,
            filetypes=[("E-Rechnungen", "*.pdf *.xml"), ("Alle Dateien", "*.*")])
        if not pfad:
            return
        app.config(cursor="watch")
        app.update()
        try:
            text = pruefung.bericht(pfad, pruefung.pruefe_datei(pfad))
        finally:
            app.config(cursor="")
        feld.config(state="normal")
        feld.delete("1.0", "end")
        feld.insert("1.0", text)
        feld.config(state="disabled")

    ttk.Button(eltern, text="Datei wählen und prüfen…", command=waehlen).pack(anchor="w")
    ttk.Label(eltern, wraplength=780, text=(
        "Prüft ZUGFeRD/Factur-X-PDFs sowie XML in CII und UBL (XRechnung) auf Schema und "
        "Geschäftsregeln. Nicht geprüft werden PDF/A und die inhaltliche Richtigkeit. "
        "Kein Ersatz für den amtlichen KoSIT-Validator.")).pack(anchor="w", pady=6)
    rahmen = ttk.Frame(eltern)
    rahmen.pack(fill="both", expand=True)
    leiste = ttk.Scrollbar(rahmen)
    leiste.pack(side="right", fill="y")
    feld = tk.Text(rahmen, wrap="word", state="disabled", font=("Segoe UI", 10),
                   yscrollcommand=leiste.set)
    feld.pack(side="left", fill="both", expand=True)
    leiste.config(command=feld.yview)
    return feld
