"""Reiter „Einstellungen“: Nummernkreis und Sicherung."""
import tkinter as tk
from datetime import date
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import kern
import sicherung
from dialoge import knoepfe


def einstellungen_reiter(app, eltern):
    """Baut den Reiter und liefert die Funktion, die ihn neu befüllt."""
    nummern = ttk.LabelFrame(eltern, text="Nummernkreise", padding=10)
    nummern.pack(fill="x")
    muster, start, storno, angebot = (tk.StringVar(app) for _ in range(4))
    vorschau = ttk.Label(nummern, font=("Segoe UI", 10, "bold"))
    for zeile, (titel, variable, breite) in enumerate(
            (("Format", muster, 30), ("Nächste laufende Nummer mindestens", start, 8),
             ("Format der Stornonummern", storno, 30), ("Format der Angebotsnummern", angebot, 30))):
        ttk.Label(nummern, text=titel).grid(row=zeile, column=0, sticky="w", pady=2, padx=(0, 10))
        ttk.Entry(nummern, textvariable=variable, width=breite).grid(row=zeile, column=1, sticky="w")
    ttk.Label(nummern, foreground="gray", wraplength=640, text=
              "{JJJJ} = Jahr, {JJ} = Jahr zweistellig, {NNNN} = laufende Nummer (so viele Stellen wie N). "
              "Steht das Jahr im Format, beginnt die Zählung jedes Jahr neu. Die Mindestnummer gilt "
              "für das laufende Jahr, zum Beispiel beim Umstieg von einem anderen Programm.").grid(
        row=4, column=0, columnspan=2, sticky="w", pady=4)
    vorschau.grid(row=5, column=0, columnspan=2, sticky="w")

    def eingabe():
        wert = start.get().strip() or "1"
        if not wert.isdigit() or int(wert) < 1:
            raise kern.Fehler("Die laufende Nummer muss eine ganze Zahl ab 1 sein.")
        return {"format": muster.get().strip(), "start": int(wert), "jahr": date.today().year}

    def zeigen(*_):
        try:
            jahr, format = date.today().year, storno.get().strip()
            text = (f"Nächste Rechnung: {app.speicher.naechste_nummer(jahr, eingabe())}    "
                    "Storno: " + app.speicher.naechste_nummer(jahr, {"format": format}, storno=True)
                    + "    Angebot: " + app.speicher.naechste_angebotsnummer(jahr, angebot.get().strip()))
        except kern.Fehler as e:
            text = str(e)
        vorschau["text"] = text

    def nummern_speichern():
        kreis = eingabe()
        app.speicher.nummernkreise_speichern(kreis, storno.get().strip(),
                                             angebot.get().strip())  # prüft die Formate
        zeigen()
        messagebox.showinfo("Gespeichert", vorschau["text"])

    muster.trace_add("write", zeigen)
    start.trace_add("write", zeigen)
    storno.trace_add("write", zeigen)
    angebot.trace_add("write", zeigen)
    ttk.Button(nummern, text="Speichern", command=nummern_speichern).grid(row=5, column=2, padx=10)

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
        kreis = app.speicher.einstellung("nummernkreis", {})
        muster.set(kreis.get("format", kern.NUMMERNFORMAT))
        storno.set(app.speicher.nummernformate()[1])
        angebot.set(app.speicher.angebotsformat())
        start.set(str(kreis.get("start", 1) if kreis.get("jahr") == date.today().year
                      or "{JJ" not in muster.get() else 1))
        zeigen()
        letzte = app.speicher.einstellung("sicherung", {})
        stand["text"] = (f"Letzte Sicherung: {date.fromisoformat(letzte['datum']):%d.%m.%Y} "
                         f"nach {letzte['ordner']}" if letzte.get("datum") else "Noch nie gesichert.")

    return laden
