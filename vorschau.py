"""Zeigt die Rechnungs-PDF im Fenster an und zeichnet sie nach Änderungen neu."""
import tkinter as tk
from tkinter import ttk

import pypdfium2
from PIL import ImageTk

import kern
import pdf

BREITE = 560   # Startbreite in Pixeln
WARTEN = 300   # Millisekunden: mehrere Änderungen kurz hintereinander nur einmal zeichnen
RAND = 8


def entwurf_pdf(rechnung, firma, kunde, vorlage, kleinunternehmer):
    """PDF eines unfertigen Entwurfs; was noch fehlt, bleibt leer."""
    leer = {schluessel: "" for schluessel, _ in kern.FIRMA_FELDER}
    empfaenger = kunde or {"name": "(Kunde wählen)", "strasse": "", "plz": "", "ort": ""}
    r = {**rechnung, "nummer": "ENTWURF", "kleinunternehmer": kleinunternehmer}
    return pdf.baue_pdf(r, {**leer, **firma}, empfaenger, vorlage)


def seitenbilder(daten, breite):
    dokument = pypdfium2.PdfDocument(daten)
    try:
        bilder = []
        for seite in dokument:
            bilder.append(seite.render(scale=breite / seite.get_width()).to_pil())
        return bilder
    finally:
        dokument.close()


class Vorschau(ttk.Frame):
    def __init__(self, eltern, erzeugen, hoehe, breite=BREITE):
        """erzeugen() liefert die PDF als Bytes."""
        super().__init__(eltern)
        self.erzeugen, self.auftrag, self.daten, self.breite = erzeugen, None, None, breite
        self.seiten = []
        self.flaeche = tk.Canvas(self, width=breite + 2 * RAND, height=hoehe, bg="#8a8a8a",
                                 highlightthickness=0, yscrollincrement=30)
        leiste = ttk.Scrollbar(self, orient="vertical", command=self.flaeche.yview)
        self.flaeche.config(yscrollcommand=leiste.set)
        leiste.pack(side="right", fill="y")
        self.flaeche.pack(side="left", fill="both", expand=True)
        self.flaeche.bind("<MouseWheel>", lambda e: self.flaeche.yview_scroll(-e.delta // 40, "units"))
        self.flaeche.bind("<Configure>", self.groesse_geaendert)
        self.bind("<Destroy>", lambda _: self.abbrechen())

    def abbrechen(self):
        if self.auftrag:
            self.after_cancel(self.auftrag)
            self.auftrag = None

    def aktualisieren(self, *_):
        self.abbrechen()
        self.auftrag = self.after(WARTEN, self.rendern)

    def rendern(self):
        self.abbrechen()
        try:
            self.daten = self.erzeugen()
            self.zeichnen()
        except Exception as e:  # die Vorschau darf die Eingabe nie blockieren
            self.daten, self.seiten = None, []
            self.flaeche.delete("all")
            self.flaeche.create_text(RAND * 2, RAND * 2, anchor="nw", width=self.breite - 2 * RAND,
                                     fill="white", text=f"Vorschau nicht möglich:\n{e}")
            self.flaeche.config(scrollregion=(0, 0, self.breite, 0))

    def zeichnen(self):
        stelle = self.flaeche.yview()[0]
        self.seiten = [ImageTk.PhotoImage(b, master=self) for b in seitenbilder(self.daten, self.breite)]
        self.flaeche.delete("all")
        y = RAND
        for bild in self.seiten:
            self.flaeche.create_image(RAND, y, anchor="nw", image=bild)
            y += bild.height() + RAND
        self.flaeche.config(scrollregion=(0, 0, self.breite + 2 * RAND, y))
        self.flaeche.yview_moveto(stelle)

    def groesse_geaendert(self, ereignis):
        """Seitenbreite an das Fenster anpassen."""
        breite = max(ereignis.width - 2 * RAND, 200)
        if abs(breite - self.breite) > 4:
            self.breite = breite
            if self.daten:
                self.abbrechen()
                self.auftrag = self.after(WARTEN, self.zeichnen)
