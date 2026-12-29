"""Eingabefelder für die Gestaltung eines Bausteins oder Textbereichs."""
import tkinter as tk
from tkinter import colorchooser, ttk

import kern
import pdf

STANDARD = "Standard"
JA_NEIN = {STANDARD: None, "Ja": True, "Nein": False}
AUSRICHTUNGEN = ("links", "mitte", "rechts", "blocksatz")


class Formatfelder(ttk.Frame):
    """Schreibt nur Abweichungen in werte; „Standard“ entfernt den Eintrag wieder.
    geaendert() wird nach jeder Änderung aufgerufen."""

    def __init__(self, eltern, werte, geaendert, ausrichtung=True, groessen=kern.BAUSTEIN_GROESSEN):
        super().__init__(eltern)
        self.werte, self.geaendert = werte, geaendert
        self.boxen = {}
        felder = [("Schriftart", "schrift", [STANDARD, *pdf.vorhandene_schriften()]),
                  ("Größe", "groesse", [STANDARD, *groessen]),
                  ("Fett", "fett", list(JA_NEIN)), ("Kursiv", "kursiv", list(JA_NEIN)),
                  ("Unterstrichen", "unterstrichen", list(JA_NEIN)),
                  ("Großbuchstaben", "grossbuchstaben", list(JA_NEIN))]
        if ausrichtung:
            felder.append(("Ausrichtung", "ausrichtung", [STANDARD, *AUSRICHTUNGEN]))
        for n, (titel, schluessel, auswahl) in enumerate(felder):
            self._beschriftung(n, titel)
            box = ttk.Combobox(self, state="readonly", width=17 if schluessel == "schrift" else 10,
                               values=auswahl)
            box.set(self._anzeige(schluessel))
            box.grid(row=n // 2, column=n % 2 * 2 + 1, sticky="w", pady=2, padx=(0, 14))
            box.bind("<<ComboboxSelected>>", lambda _, s=schluessel: self.setzen(s, self.boxen[s].get()))
            self.boxen[schluessel] = box

        n = len(felder)
        self._beschriftung(n, "Textfarbe")
        zeile = ttk.Frame(self)
        zeile.grid(row=n // 2, column=n % 2 * 2 + 1, sticky="w", pady=2)
        self.farbfeld = tk.Label(zeile, width=3, relief="solid", borderwidth=1)
        self.farbfeld.pack(side="left", padx=(0, 4))
        ttk.Button(zeile, text="Wählen…", width=8, command=self.farbe_waehlen).pack(side="left")
        ttk.Button(zeile, text=STANDARD, width=8, command=lambda: self.farbe_setzen(None)).pack(side="left")
        self._farbe_zeigen()

    def _beschriftung(self, n, titel):
        ttk.Label(self, text=titel).grid(row=n // 2, column=n % 2 * 2, sticky="w", padx=(0, 6), pady=2)

    def _anzeige(self, schluessel):
        wert = self.werte.get(schluessel)
        if wert is None or wert == "":
            return STANDARD
        if isinstance(wert, bool):
            return "Ja" if wert else "Nein"
        return wert

    def setzen(self, schluessel, anzeige):
        wert = JA_NEIN.get(anzeige, anzeige) if anzeige != STANDARD else None
        if wert is None:
            self.werte.pop(schluessel, None)
        else:
            self.werte[schluessel] = wert
        self.geaendert()

    def _farbe_zeigen(self):
        farbe = self.werte.get("farbe")
        self.farbfeld.config(bg=farbe or "#f0f0f0", text="" if farbe else "–")

    def farbe_setzen(self, farbe):
        if farbe:
            self.werte["farbe"] = farbe
        else:
            self.werte.pop("farbe", None)
        self._farbe_zeigen()
        self.geaendert()

    def farbe_waehlen(self):
        gewaehlt = colorchooser.askcolor(self.werte.get("farbe") or "#000000", parent=self)[1]
        if gewaehlt:
            self.farbe_setzen(gewaehlt)
