"""Einstellungen: Nummernkreise und Sicherung."""
import tkinter as tk
from datetime import date
from pathlib import Path
from tkinter import filedialog, ttk

import kern
import sicherung
from dialoge import alle_geschlossen, knoepfe
import meldung as messagebox


# Name der Einstellung -> (Titel, Vorgabe); Reihenfolge wie bei nummernkreise_speichern
KREISE = {"nummernkreis": ("Rechnungsnummern", kern.NUMMERNFORMAT),
          "stornokreis": ("Stornonummern", kern.STORNOFORMAT),
          "angebotskreis": ("Angebotsnummern", kern.ANGEBOTSFORMAT)}


def einstellungen_reiter(app, eltern):
    """Baut den Reiter und liefert die Funktion, die ihn neu befüllt."""
    nummern = ttk.LabelFrame(eltern, text="Nummernkreise", padding=10)
    nummern.pack(fill="x")
    # je Kreis: (Format, nächste laufende Nummer)
    felder = {name: (tk.StringVar(app), tk.StringVar(app)) for name in KREISE}
    for zeile, (name, (titel, _)) in enumerate(KREISE.items()):
        muster, start = felder[name]
        ttk.Label(nummern, text=f"Format der {titel}").grid(row=zeile, column=0, sticky="w", pady=2)
        ttk.Entry(nummern, textvariable=muster, width=24).grid(row=zeile, column=1, sticky="w", padx=8)
        ttk.Label(nummern, text="Nächste laufende Nummer mindestens").grid(row=zeile, column=2,
                                                                          sticky="w", padx=(8, 8))
        ttk.Entry(nummern, textvariable=start, width=8).grid(row=zeile, column=3, sticky="w")
    ttk.Label(nummern, foreground="gray", wraplength=720, text=
              "{JJJJ} = Jahr, {JJ} = Jahr zweistellig, {NNNN} = laufende Nummer (so viele Stellen wie N). "
              "Steht das Jahr im Format, beginnt die Zählung jedes Jahr neu. Die Mindestnummer gilt "
              "für das laufende Jahr, zum Beispiel beim Umstieg von einem anderen Programm.").grid(
        row=3, column=0, columnspan=4, sticky="w", pady=4)
    vorschau = ttk.Label(nummern, font=("Segoe UI", 10, "bold"))
    vorschau.grid(row=4, column=0, columnspan=3, sticky="w")

    def eingabe(name):
        muster, start = felder[name]
        wert = start.get().strip() or "1"
        if not wert.isdigit() or int(wert) < 1:
            raise kern.Fehler("Die laufende Nummer muss eine ganze Zahl ab 1 sein.")
        return {"format": muster.get().strip(), "start": int(wert), "jahr": date.today().year}

    def zeigen(*_):
        try:
            jahr = date.today().year
            text = ("Nächste Rechnung: " + app.speicher.naechste_nummer(jahr, eingabe("nummernkreis"))
                    + "    Storno: "
                    + app.speicher.naechste_nummer(jahr, eingabe("stornokreis"), storno=True)
                    + "    Angebot: "
                    + app.speicher.naechste_angebotsnummer(jahr, eingabe("angebotskreis")))
        except kern.Fehler as e:
            text = str(e)
        vorschau["text"] = text

    def nummern_speichern():
        app.speicher.nummernkreise_speichern(*(eingabe(name) for name in KREISE))  # prüft die Formate
        zeigen()
        messagebox.showinfo("Gespeichert", vorschau["text"])

    for paar in felder.values():
        for variable in paar:
            variable.trace_add("write", zeigen)
    ttk.Button(nummern, text="Speichern", command=nummern_speichern).grid(row=4, column=3, sticky="e")

    rahmen = ttk.LabelFrame(eltern, text="Sicherung", padding=10)
    rahmen.pack(fill="x", pady=(12, 0))
    stand = ttk.Label(rahmen)
    stand.pack(anchor="w")
    ttk.Label(rahmen, foreground="gray", wraplength=720, text=
              "Sichert Datenbank und alle Rechnungen in eine ZIP-Datei. Am besten auf ein anderes "
              "Laufwerk, einen USB-Stick oder einen Cloud-Ordner. Die Datei ist nicht verschlüsselt.").pack(
        anchor="w", pady=6)

    def jetzt_sichern():
        bisher = app.speicher.einstellung("sicherung", {}).get("ordner", "")
        ordner = filedialog.askdirectory(title="Wohin sichern?", mustexist=True,
                                         initialdir=bisher if Path(bisher).is_dir() else None)
        if ordner:
            datei = sicherung.sichern(app.speicher, ordner)
            app.laden()
            messagebox.showinfo("Gesichert", f"Sicherung erstellt:\n{datei}")

    def zurueckholen():
        alle_geschlossen(app, "die Sicherung wiederherstellen")
        datei = filedialog.askopenfilename(title="Sicherung wählen", filetypes=[("Sicherung", "*.zip")])
        if not datei:
            return
        ziel = filedialog.askdirectory(title="Leeren Ordner für die wiederhergestellten Daten wählen")
        if not ziel or not messagebox.askyesno(
                "Wiederherstellen", "Das Programm arbeitet danach mit dem Stand aus der Sicherung.\n"
                "Rechnungen, die erst später entstanden sind, fehlen darin, und ihre Nummern würden "
                "erneut vergeben.\n\nDie jetzigen Daten bleiben an ihrem Ort erhalten.\nFortfahren?",
                icon="warning", default="no"):
            return
        sicherung.wiederherstellen(datei, ziel)
        archiv = Path(ziel) / "archiv"
        kern.orte_speichern(ziel, archiv)
        neu = kern.Speicher(ziel, archiv)
        with neu.db:  # im wiederhergestellten Stand: mit dem arbeitet das Programm weiter
            neu.protokollieren("Sicherung wiederhergestellt", "Sicherung", Path(datei).name, f"nach {ziel}")
        app.speicher_wechseln(neu)
        messagebox.showinfo("Wiederhergestellt", f"Die Daten liegen jetzt in:\n{ziel}")

    knoepfe(rahmen, ("Jetzt sichern…", jetzt_sichern), ("Wiederherstellen…", zurueckholen)).pack(anchor="w")

    def laden():
        for name, (_, vorgabe) in KREISE.items():
            kreis = app.speicher.einstellung(name, {})
            muster, start = felder[name]
            muster.set(kreis.get("format", vorgabe))
            start.set(str(kreis.get("start", 1) if kreis.get("jahr") == date.today().year
                          or "{JJ" not in muster.get() else 1))
        zeigen()
        letzte = app.speicher.einstellung("sicherung", {})
        stand["text"] = (f"Letzte Sicherung: {date.fromisoformat(letzte['datum']):%d.%m.%Y} "
                         f"nach {letzte['ordner']}" if letzte.get("datum") else "Noch nie gesichert.")

    return laden
