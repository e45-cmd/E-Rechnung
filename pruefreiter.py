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
        zeigen(text)

    def zeigen(text):
        feld.config(state="normal")
        feld.delete("1.0", "end")
        for nr, zeile in enumerate(text.split("\n")):
            marke = ("kopf" if nr == 0 or zeile.endswith(":") and not zeile.startswith(("•", " ")) else
                     {"✔": "ok", "✖": "fehler", "–": "offen"}.get(zeile[:1], ""))
            if zeile.startswith("      "):
                marke, zeile = "erklaerung", zeile.strip()
            feld.insert("end", zeile + "\n", marke)
        feld.config(state="disabled")

    ttk.Button(eltern, text="Datei wählen und prüfen…", command=waehlen).pack(anchor="w")
    ttk.Label(eltern, wraplength=780, text=(
        "Prüft ZUGFeRD/Factur-X-PDFs und XRechnungen (CII und UBL) auf Aufbau und Regeln. Der Bericht "
        "nennt, was geprüft wurde und was nicht. Die Prüfung läuft auf diesem Rechner und ersetzt nicht "
        "den amtlichen KoSIT-Validator.")).pack(anchor="w", pady=6)
    rahmen = ttk.Frame(eltern)
    rahmen.pack(fill="both", expand=True)
    leiste = ttk.Scrollbar(rahmen)
    leiste.pack(side="right", fill="y")
    feld = tk.Text(rahmen, wrap="word", state="disabled", font=("Segoe UI", 10),
                   yscrollcommand=leiste.set)
    feld.pack(side="left", fill="both", expand=True)
    leiste.config(command=feld.yview)
    feld.tag_configure("kopf", font=("Segoe UI", 10, "bold"))
    feld.tag_configure("ok", foreground="#1b6e1b")
    feld.tag_configure("fehler", foreground="#b00020")
    feld.tag_configure("offen", foreground="#6a6a6a")
    feld.tag_configure("erklaerung", foreground="#555555", lmargin1=18, lmargin2=18)
    zeigen("Noch keine Datei geprüft.\n\nNie geprüft – das bleibt immer deine Aufgabe:\n"
           + "\n".join(f"• {t}" for t in pruefung.NIE_GEPRUEFT + pruefung.NIE_BEIM_PDF))
    return feld
