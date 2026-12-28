"""Reiter „Speicherorte“ und Auswahl, falls ein Ort beim Start fehlt."""
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import kern
from dialoge import knoepfe


def beim_start_oeffnen(app):
    while True:
        try:
            ordner, archiv = kern.orte()
            neu = not (ordner / "daten.db").exists()
            speicher = kern.Speicher(ordner, archiv)
            if neu:
                speicher.beispieldaten()
            return speicher
        except (kern.Fehler, OSError) as e:
            fehler = e
        app.withdraw()
        if not messagebox.askyesno(
                "Speicherort fehlt",
                f"{fehler}\n\nIst ein Laufwerk nicht angeschlossen, bitte „Nein“ wählen, "
                "anschließen und neu starten.\n\nDie Ordner jetzt neu wählen?"):
            sys.exit(1)
        ordner = filedialog.askdirectory(title="Ordner mit der Datei daten.db", mustexist=True)
        if not ordner or not (Path(ordner) / "daten.db").is_file():
            continue
        archiv = Path(ordner) / "archiv"
        if not archiv.is_dir():
            gewaehlt = filedialog.askdirectory(title="Ordner mit den Rechnungen", mustexist=True)
            if not gewaehlt:
                continue
            archiv = Path(gewaehlt)
        kern.orte_speichern(ordner, archiv)
        app.deiconify()


def speicherort_reiter(app, eltern):
    db, archiv = tk.StringVar(), tk.StringVar()

    def anzeigen(ordner, rechnungen):
        db.set(str(Path(ordner).resolve()))
        archiv.set(str(Path(rechnungen).resolve()))
        jetzt = Path(db.get()), Path(archiv.get())
        unveraendert = jetzt == (app.speicher.ordner.resolve(), app.speicher.archiv.resolve())
        standard = jetzt == (kern.DATEN.resolve(), (kern.DATEN / "archiv").resolve())
        for knopf, aus in zip(leiste.winfo_children(), (unveraendert, standard, unveraendert)):
            knopf.state(["disabled" if aus else "!disabled"])

    def db_waehlen():
        neu = filedialog.askdirectory(title="Ordner für die Datenbank", initialdir=db.get())
        if not neu:
            return
        # Lag der Rechnungsordner im Datenordner, zieht er mit um.
        rechnungen = (Path(neu) / "archiv" if Path(archiv.get()) == Path(db.get()) / "archiv"
                      else archiv.get())
        anzeigen(neu, rechnungen)

    def archiv_waehlen():
        neu = filedialog.askdirectory(title="Ordner für die Rechnungen", initialdir=archiv.get())
        if neu:
            anzeigen(db.get(), neu)

    def uebernehmen():
        alt = app.speicher
        ordner, rechnungen = Path(db.get()), Path(archiv.get())
        if ordner == alt.ordner.resolve() and rechnungen == alt.archiv.resolve():
            return
        if ordner != alt.ordner.resolve() and (ordner / "daten.db").is_file():
            frage = ("In diesem Ordner liegt bereits eine Datenbank. Sie wird geöffnet; "
                     "Ihre jetzigen Daten werden nicht dorthin kopiert.")
        else:
            frage = "Die Daten werden an den neuen Ort kopiert. Am alten Ort bleiben sie liegen."
        if not messagebox.askokcancel("Speicherorte ändern", frage):
            return
        app.speicher_wechseln(kern.umziehen(alt, ordner, rechnungen))
        anzeigen(app.speicher.ordner, app.speicher.archiv)
        messagebox.showinfo("Speicherorte", "Die Speicherorte wurden geändert.")

    for zeile, (titel, wert, befehl) in enumerate((
            ("Datenbank (Kunden, Firma, Vorlagen)", db, db_waehlen),
            ("Rechnungen (PDF und XML)", archiv, archiv_waehlen))):
        ttk.Label(eltern, text=titel).grid(row=2 * zeile, column=0, sticky="w")
        ttk.Entry(eltern, textvariable=wert, width=80, state="readonly").grid(
            row=2 * zeile + 1, column=0, sticky="we", pady=(2, 12))
        ttk.Button(eltern, text="Ändern…", command=befehl).grid(
            row=2 * zeile + 1, column=1, padx=(8, 0), pady=(2, 12))
    def aktuell():
        anzeigen(app.speicher.ordner, app.speicher.archiv)

    leiste = knoepfe(eltern, ("Übernehmen", uebernehmen),
                     ("Standard vorschlagen", lambda: anzeigen(kern.DATEN, kern.DATEN / "archiv")),
                     ("Verwerfen", aktuell))
    leiste.grid(row=4, column=0, sticky="w")
    aktuell()
    return aktuell
