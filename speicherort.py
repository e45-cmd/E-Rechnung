"""Einstellungen → „Speicherorte“ und Auswahl, falls ein Ort beim Start fehlt."""
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

import kern
from dialoge import alle_geschlossen, knoepfe
import meldung as messagebox


def beim_start_oeffnen(app):
    while True:
        try:
            ordner, archiv = kern.orte()
            neu = not (ordner / "daten.db").exists()
            speicher = kern.Speicher(ordner, archiv, *kern.zusatzorte())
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
        bisher, zusatz = kern.einstellungen_lesen(), {}
        for schluessel, name in kern.ZUSATZORTE.items():  # eigene Ordner nicht vergessen
            pfad = bisher.get(schluessel)
            if pfad and not Path(pfad).is_dir():
                pfad = filedialog.askdirectory(title=f"{name} wählen", mustexist=True)
                if not pfad:
                    break
            zusatz[schluessel] = pfad
        else:
            kern.orte_speichern(ordner, archiv, **zusatz)
        app.deiconify()


def speicherort_reiter(app, eltern):
    db, archiv, angebote, stornos = (tk.StringVar() for _ in range(4))
    felder = (db, archiv, angebote, stornos)

    def jetzige():
        return [str(p) for p in app.speicher.alle_orte()]

    def anzeigen(*orte):
        for feld, ort in zip(felder, orte):
            feld.set(str(Path(ort).resolve()))
        standard = [kern.DATEN, kern.DATEN / "archiv", kern.DATEN / "archiv" / "Angebote",
                    kern.DATEN / "archiv"]
        neu = [f.get() for f in felder]
        unveraendert = neu == jetzige()
        aus_standard = neu == [str(p.resolve()) for p in standard]
        for knopf, aus in zip(leiste.winfo_children(), (unveraendert, aus_standard, unveraendert)):
            knopf.state(["disabled" if aus else "!disabled"])

    def mitziehen(alt_archiv, neu_archiv):
        """Angebote und Stornos, die am Standardort lagen, bleiben beim Rechnungsordner."""
        a = Path(neu_archiv) / "Angebote" if Path(angebote.get()) == Path(alt_archiv) / "Angebote" \
            else angebote.get()
        return a, neu_archiv if stornos.get() == alt_archiv else stornos.get()

    def db_waehlen():
        neu = filedialog.askdirectory(title="Ordner für die Datenbank", initialdir=db.get())
        if not neu:
            return
        # Lag der Rechnungsordner im Datenordner, zieht er mit um.
        rechnungen = (str(Path(neu).resolve() / "archiv") if Path(archiv.get()) == Path(db.get()) / "archiv"
                      else archiv.get())
        anzeigen(neu, rechnungen, *mitziehen(archiv.get(), rechnungen))

    def archiv_waehlen():
        neu = filedialog.askdirectory(title="Ordner für die Rechnungen", initialdir=archiv.get())
        if neu:
            neu = str(Path(neu).resolve())
            anzeigen(db.get(), neu, *mitziehen(archiv.get(), neu))

    def zusatz_waehlen(feld, titel):
        neu = filedialog.askdirectory(title=titel, initialdir=feld.get())
        if neu:
            anzeigen(*[neu if f is feld else f.get() for f in felder])

    def uebernehmen():
        alt = app.speicher
        neu = [f.get() for f in felder]
        if neu == jetzige():
            return
        alle_geschlossen(app, "die Speicherorte ändern")
        ordner, verschieben = Path(neu[0]), False
        if ordner != alt.ordner.resolve() and (ordner / "daten.db").is_file():
            if not messagebox.askokcancel("Speicherorte ändern",
                                          "In diesem Ordner liegt bereits eine Datenbank. Sie wird "
                                          "geöffnet; Ihre jetzigen Daten bleiben, wo sie sind."):
                return
        else:
            wahl = messagebox.frage(
                "Speicherorte ändern",
                "Was soll mit den Daten am bisherigen Ort geschehen?\n\n"
                "Kopieren: Die Daten kommen an den neuen Ort und bleiben zusätzlich am alten.\n"
                "Verschieben: Am alten Ort werden sie entfernt, sobald alles am neuen Ort liegt.\n\n"
                "Andere Dateien in den Ordnern werden nie gelöscht.",
                ("Kopieren", "Verschieben", "Abbrechen"))
            if wahl == "Abbrechen":
                return
            verschieben = wahl == "Verschieben"
        jetzt = kern.umziehen(alt, neu[0], neu[1], angebote=neu[2], stornos=neu[3],
                              verschieben=verschieben)
        app.speicher_wechseln(jetzt)
        aktuell()
        if jetzt.reste:
            liste = "\n".join(str(r) for r in jetzt.reste[:8])
            messagebox.showwarning("Speicherorte", "Die Daten liegen am neuen Ort. Diese alten Dateien "
                                   f"ließen sich nicht entfernen (noch geöffnet?):\n{liste}")
        else:
            messagebox.showinfo("Speicherorte", "Die Speicherorte wurden geändert.")

    for zeile, (titel, wert, befehl) in enumerate((
            ("Datenbank (Kunden, Firma, Vorlagen)", db, db_waehlen),
            ("Rechnungen (PDF und XML)", archiv, archiv_waehlen),
            ("Angebote (PDF)", angebote,
             lambda: zusatz_waehlen(angebote, "Ordner für die Angebote")),
            ("Stornorechnungen (PDF und XML)", stornos,
             lambda: zusatz_waehlen(stornos, "Ordner für die Stornorechnungen")))):
        ttk.Label(eltern, text=titel).grid(row=2 * zeile, column=0, sticky="w")
        ttk.Entry(eltern, textvariable=wert, width=80, state="readonly").grid(
            row=2 * zeile + 1, column=0, sticky="we", pady=(2, 12))
        ttk.Button(eltern, text="Ändern…", command=befehl).grid(
            row=2 * zeile + 1, column=1, padx=(8, 0), pady=(2, 12))
    def aktuell():
        anzeigen(*app.speicher.alle_orte())

    leiste = knoepfe(eltern, ("Übernehmen", uebernehmen),
                     ("Standard vorschlagen", lambda: anzeigen(
                         kern.DATEN, kern.DATEN / "archiv", kern.DATEN / "archiv" / "Angebote",
                         kern.DATEN / "archiv")),
                     ("Verwerfen", aktuell))
    leiste.grid(row=8, column=0, sticky="w")
    aktuell()
    return aktuell
