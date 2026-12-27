"""Reiter „Angebote“."""
import os
import shutil
from tkinter import filedialog, messagebox, ttk

import angebot
import kern
from dialoge import knoepfe, kontextmenue, tabelle


def angebote_reiter(app, eltern, dialog):
    """Baut den Reiter und liefert die Funktion, die ihn neu befüllt. dialog ist die Klasse
    des Entwurfsfensters."""
    def gewaehlt():
        auswahl = tab.selection()
        if not auswahl:
            raise kern.Fehler("Bitte zuerst ein Angebot auswählen.")
        return app.speicher.angebot(int(auswahl[0]))

    def erstellt():
        a = gewaehlt()
        if not a["nummer"]:
            raise kern.Fehler("Bitte zuerst im Entwurf „Speichern und Angebot erstellen“.")
        return a

    def neu():
        if not app.speicher.kunden():
            raise kern.Fehler("Bitte zuerst im Reiter „Kunden“ einen Kunden anlegen.")
        dialog(app, kern.neues_angebot())

    def oeffnen(_=None):
        a = gewaehlt()
        if a["nummer"]:
            os.startfile(angebot.datei(app.speicher, a["nummer"]).parent)
        else:
            dialog(app, a)

    def duplizieren():
        dialog(app, kern.duplikat(gewaehlt()))

    def loeschen():
        a = gewaehlt()
        if a["nummer"]:
            raise kern.Fehler("Erstellte Angebote bleiben im Archiv.")
        if messagebox.askyesno("Entwurf löschen", "Diesen Angebotsentwurf endgültig löschen?"):
            app.speicher.angebot_loeschen(a["id"])
            app.laden()

    def umwandeln():
        a = erstellt()
        status = angebot.status(a, app.speicher.rechnungen())
        if status.startswith("Rechnung") and not messagebox.askyesno(
                "Noch eine Rechnung?", f"Aus {a['nummer']} gibt es schon eine Rechnung ({status}). "
                "Trotzdem eine weitere anlegen?", icon="warning", default="no"):
            return
        dialog(app, angebot.rechnung_aus(a))

    def speichern_unter():
        a = erstellt()
        quelle = angebot.datei(app.speicher, a["nummer"])
        ziel = filedialog.asksaveasfilename(initialfile=quelle.name, defaultextension=".pdf")
        if ziel:
            shutil.copyfile(quelle, ziel)

    eintraege = (("Öffnen", oeffnen), ("Duplizieren", duplizieren),
                 ("In Rechnung umwandeln", umwandeln), ("Entwurf löschen", loeschen))
    knoepfe(eltern, ("Neues Angebot", neu), *eintraege).pack(anchor="w")
    tab = tabelle(eltern, [("Nummer", 120, "w"), ("Datum", 90, "w"), ("Kunde", 240, "w"),
                           ("Betrag", 100, "e"), ("Gültig bis", 90, "w"), ("Status", 180, "w")])
    tab.pack(fill="both", expand=True, pady=8)
    tab.bind("<Double-1>", oeffnen)
    kontextmenue(tab, *eintraege)
    unten = ttk.Frame(eltern)
    unten.pack(fill="x")
    knoepfe(unten, ("PDF speichern…", speichern_unter)).pack(side="left")

    def laden():
        tab.delete(*tab.get_children())
        kunden = {k["id"]: k for k in app.speicher.kunden()}
        rechnungen = app.speicher.rechnungen()
        for a in app.speicher.angebote():
            fest = bool(a["nummer"])
            kunde = a["kunde"] if fest else kunden.get(a["kunde_id"], {})
            ku = a["kleinunternehmer"] if fest else app.speicher.absender_und_vorlage(a)[0].get(
                "kleinunternehmer", False)
            tab.insert("", "end", iid=str(a["id"]), values=(
                a["nummer"] or "–", a["datum"], kunde.get("name", "?"),
                kern.euro(kern.berechne(a, ku)["brutto"]), a["faellig"],
                angebot.status(a, rechnungen)))

    laden.tabelle = tab
    return laden
