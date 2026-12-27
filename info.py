"""Reiter „Info“: Version, Update-Prüfung, Lizenzen."""
import os
import shutil
import sys
import threading
import tkinter as tk
import webbrowser
from tkinter import messagebox, ttk

import kern
import update
from dialoge import knoepfe
from version import REPO, VERSION


def aktualisieren(app, neu):
    """Lädt und prüft im Hintergrund; das Wartefenster sperrt solange alle Eingaben."""
    warten = tk.Toplevel(app)
    warten.title("Update")
    warten.transient(app)
    warten.resizable(False, False)
    warten.protocol("WM_DELETE_WINDOW", lambda: None)
    ttk.Label(warten, padding=20, text=f"Version {neu.version} wird geladen und geprüft …\n"
                                       "Dabei können kurz Fenster aufblinken.").pack()
    balken = ttk.Progressbar(warten, mode="indeterminate", length=320)
    balken.pack(padx=20, pady=(0, 20))
    balken.start()
    warten.grab_set()
    ergebnis = []

    def arbeiten():
        try:
            update.installiere(neu, sys.executable)
            ergebnis.append(None)
        except Exception as e:  # im Hauptfaden melden
            ergebnis.append(e)

    def nachsehen():
        if not ergebnis:
            app.after(200, nachsehen)
            return
        warten.destroy()
        if ergebnis[0] is not None:
            raise ergebnis[0]
        messagebox.showinfo("Update", f"Version {neu.version} ist installiert. Das Programm startet neu.")
        update.neustart(sys.executable)
        app.destroy()

    threading.Thread(target=arbeiten, daemon=True).start()
    app.after(200, nachsehen)


def info_reiter(app, eltern):
    def pruefen():
        app.config(cursor="watch")
        app.update_idletasks()
        try:
            neu = update.suche()
        finally:
            app.config(cursor="")
        if neu is None:
            messagebox.showinfo("Update", f"Version {VERSION} ist aktuell.")
            return
        frage = f"Version {neu.version} ist verfügbar (installiert: {VERSION}).\n"
        if getattr(sys, "frozen", False):
            if messagebox.askyesno("Update", frage + "Jetzt herunterladen und installieren? "
                                   "Deine Daten bleiben unverändert."):
                aktualisieren(app, neu)
        elif messagebox.askyesno("Update", frage + "Download-Seite im Browser öffnen?"):
            webbrowser.open(neu.seite)

    def lizenzen():
        # aus dem Programmpaket in den Datenordner kopieren, damit sie erhalten bleiben
        ziel = app.speicher.ordner / "lizenzen"
        shutil.copytree(kern.BASIS / "lizenzen", ziel, dirs_exist_ok=True)
        shutil.copyfile(kern.BASIS / "LICENSE", ziel / "LICENSE-E-Rechnung.txt")
        os.startfile(ziel)

    ttk.Label(eltern, text=f"E-Rechnung {VERSION}", font=("Segoe UI", 14, "bold")).pack(anchor="w")
    ttk.Label(eltern, text="Freie Software unter der Apache-Lizenz 2.0.\n"
                           f"Quellcode: https://github.com/{REPO}\n\n"
                           "Nur auf Knopfdruck fragt das Programm bei GitHub nach einer neueren Version\n"
                           "und lädt sie erst nach deiner Zustimmung.").pack(anchor="w", pady=10)
    knoepfe(eltern, ("Nach Updates suchen", pruefen), ("Lizenzen anzeigen", lizenzen),
            ("Projektseite öffnen", lambda: webbrowser.open(f"https://github.com/{REPO}"))).pack(anchor="w")
