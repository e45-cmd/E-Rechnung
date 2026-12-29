"""Vorlagen verwalten und bearbeiten."""
import copy
import json
import os
import tempfile
import tkinter as tk
from tkinter import colorchooser, filedialog, ttk

import kern
import pdf
from baukasten import Baukasten
from dialoge import (Dialog, doppelklick, formular, knoepfe, kontextmenue, mit_auswahl, nicht_geoeffnet,
                     offenes_fenster, tabelle)
from formatfelder import Formatfelder
import meldung as messagebox

MUSTERFIRMA = {"name": "Ihre Firma GmbH", "strasse": "Musterstraße 1", "plz": "12345",
               "ort": "Musterstadt", "ustid": "DE123456789", "steuernr": "", "kontakt": "Max Muster",
               "telefon": "01234 5678", "email": "info@firma.example",
               "iban": "DE89 3704 0044 0532 0130 00", "bic": "", "kontoinhaber": ""}
MUSTERKUNDE = {"name": "Beispielkunde AG", "strasse": "Kundenweg 5", "plz": "54321",
               "ort": "Kundenstadt", "email": "eingang@kunde.example", "referenz": "K-100", "ustid": "DE987654321"}


def vorschau_pdf(vorlage, firma, info=None):
    """Beispielrechnung mit dieser Vorlage; fehlende Firmendaten werden ergänzt."""
    voll = {**MUSTERFIRMA, **{k: w for k, w in firma.items() if w not in ("", None)}}
    r = kern.neue_rechnung()
    r.update(betreff="Beispielauftrag", nummer="RE-MUSTER-0001", kleinunternehmer=firma.get("kleinunternehmer", False),
             positionen=[
                 {"text": "Beratung", "menge": "4", "preis": "95,00", "satz": "19", "einheit": "Stunde"},
                 {"text": "Handbuch", "menge": "2", "preis": "24,90", "satz": "7", "einheit": "Stück"}])
    if vorlage.get("art") == "angebot":
        r.update(art="angebot", notiz="")
    elif vorlage.get("art") == "storno":
        r.update(storno_zu={"nummer": "RE-MUSTER-0000", "datum": r["datum"]}, faellig=r["datum"],
                 notiz=f"Storno der Rechnung RE-MUSTER-0000 vom {r['datum']}.")
        for p in r["positionen"]:
            p["menge"] = "-" + p["menge"]
    return pdf.baue_pdf(r, voll, MUSTERKUNDE, vorlage, info)


KEIN_LOGO = "kein eigenes (es gilt das Logo aus „Meine Firma“)"

WIE_VORLAGE = "wie Vorlage"


class VorlageDialog(Dialog):
    modal = False

    lagename = "VorlagenEditor"  # eigene Fenstermaße, seit die Vorschau dazugehört

    def __init__(self, app, vorlage):
        super().__init__(app, f"Vorlage für {kern.VORLAGEN_ARTEN[vorlage.get('art', 'rechnung')]}")
        self.vorlage = copy.deepcopy(vorlage)
        v, f = self.vorlage, self.rahmen
        self.var = {}

        # Links die Einstellungen, rechts die Vorschau
        links = ttk.Frame(f)
        links.pack(side="left", fill="y")
        self.vorschau = Baukasten(
            f, self.vorschau_bytes, self.baustein_gewaehlt, self.festhalten,
            hoehe=max(400, min(760, self.winfo_screenheight() - 160)),
            breite=max(300, min(560, self.winfo_screenwidth() - 760)))
        self.vorschau.pack(side="left", fill="both", expand=True, padx=(14, 0))
        f = links
        oben = ttk.Frame(f)
        oben.pack(fill="x")
        ttk.Label(oben, text="Name der Vorlage").pack(side="left")
        ttk.Entry(oben, textvariable=self.neu("name"), width=30).pack(side="left", padx=8)
        ttk.Checkbutton(oben, text="Standardvorlage", variable=self.neu("standard")).pack(side="left")
        artzeile = ttk.Frame(f)
        artzeile.pack(fill="x", pady=(6, 0))
        ttk.Label(artzeile, text="Vorlage für").pack(side="left")
        self.art = ttk.Combobox(artzeile, values=list(kern.VORLAGEN_ARTEN.values()), width=12,
                                state="disabled" if v.get("id") else "readonly")
        self.art.set(kern.VORLAGEN_ARTEN[v["art"]])
        self.art.pack(side="left", padx=8)
        self.art.bind("<<ComboboxSelected>>", self.art_gewaehlt)

        buch = ttk.Notebook(f)
        buch.pack(fill="both", expand=True, pady=10)
        bausteine, layout, logo, texte, fuss, firma = (ttk.Frame(buch, padding=10) for _ in range(6))
        self.buch = buch
        for seite, titel in ((bausteine, "Bausteine"), (layout, "Aussehen"), (logo, "Logo"), (texte, "Texte"),
                             (fuss, "Fußzeile"), (firma, "Firmendaten")):
            buch.add(seite, text=titel)

        z = 0

        def zeile(seite, titel, element):
            nonlocal z
            ttk.Label(seite, text=titel).grid(row=z, column=0, sticky="w", pady=3, padx=(0, 10))
            element.grid(row=z, column=1, sticky="w", pady=3)
            z += 1

        def wahl(seite, schluessel, werte):
            return ttk.Combobox(seite, textvariable=self.neu(schluessel), values=werte,
                                state="readonly", width=18)

        def haken(seite, schluessel, titel):
            nonlocal z
            ttk.Checkbutton(seite, text=titel, variable=self.neu(schluessel)).grid(
                row=z, column=1, sticky="w", pady=3)
            z += 1

        schriften = pdf.vorhandene_schriften()
        zeile(layout, "Schriftart", wahl(layout, "schrift", schriften))
        zeile(layout, "Schriftgröße", wahl(layout, "schriftgroesse", list(kern.SCHRIFTGROESSEN)))
        for schluessel, titel in (("textfarbe", "Textfarbe"), ("farbe", "Akzentfarbe")):
            zeile(layout, titel, self.farbwahl(layout, schluessel))
        zeile(layout, "Seitenrand (mm)", wahl(layout, "rand", ["15", "20", "25"]))
        zeile(layout, "Tabellenstil", wahl(layout, "tabellenstil", ["linien", "gestreift", "ohne Linien"]))
        haken(layout, "spalte_pos", "Positionsnummern anzeigen")

        ttk.Separator(layout).grid(row=z, column=0, columnspan=2, sticky="ew", pady=8)
        z += 1
        self.bereich = ttk.Combobox(layout, state="readonly", width=38,
                                    values=list(kern.TEXTBEREICHE.values()))
        self.bereich.current(0)
        self.bereich.bind("<<ComboboxSelected>>", self.bereich_zeigen)
        zeile(layout, "Textbereich", self.bereich)
        self.bereichsrahmen = ttk.Frame(layout)
        self.bereichsrahmen.grid(row=z, column=0, columnspan=2, sticky="w")
        self.bereich_zeigen()
        z += 1
        ttk.Label(layout, foreground="gray", wraplength=520, text="Firmenname, Anschrift, Angaben, "
                  "Überschrift und eigene Texte gestaltest du unter „Bausteine“.").grid(
            row=z, column=0, columnspan=2, sticky="w", pady=(6, 0))

        self.baukasten_aufbauen(bausteine)

        z = 0
        self.logotext = ttk.Label(logo, text=v["logo_name"] or KEIN_LOGO)
        zeile(logo, "Datei", self.logotext)
        zeile(logo, "", knoepfe(logo, ("Logo wählen…", self.logo_waehlen), ("Entfernen", self.logo_weg)))
        ttk.Label(logo, foreground="gray", wraplength=420, text="Lage und Größe stellst du beim "
                  "Baustein „Logo“ ein.").grid(row=z, column=0, columnspan=2, sticky="w", pady=(6, 0))

        z = 0
        zeile(texte, "Überschrift", ttk.Entry(texte, textvariable=self.neu("titel"), width=40))
        zeile(texte, "Unter dem Firmennamen", ttk.Entry(texte, textvariable=self.neu("unterzeile"), width=40))
        self.felder = {}
        for schluessel, titel in (("leistungen", "Leistungsangebot\nim Kopf"),
                                  ("einleitung", "Einleitung"), ("schlusstext", "Schlusstext"),
                                  ("lohnhinweis", "Arbeitskosten-\nHinweis (§ 35a)")):
            self.felder[schluessel] = self.textfeld(texte, v[schluessel], 56, 4)
            zeile(texte, titel, self.felder[schluessel])
        ttk.Label(texte, text="Platzhalter: {nummer} {datum} {faellig} {betrag} {kunde}\n"
                  "in der Überschrift: {nummer} (fehlt er, steht die Nummer dahinter)\n"
                  "im Arbeitskosten-Hinweis: {lohn_netto} {lohn_ust} {lohn_brutto}").grid(
            row=z, column=1, sticky="w")

        ttk.Label(fuss, text="Bis zu drei Spalten. Bleiben alle leer, wird die Fußzeile aus den "
                             "Firmendaten erzeugt.", wraplength=520).grid(row=0, column=0, columnspan=3,
                                                                         sticky="w", pady=(0, 6))
        self.spalten = []
        for i, titel in enumerate(("Links", "Mitte", "Rechts")):
            ttk.Label(fuss, text=titel).grid(row=1, column=i, sticky="w")
            feld = self.textfeld(fuss, v["fusszeile"][i], 24, 8)
            feld.grid(row=2, column=i, padx=(0, 6))
            self.spalten.append(feld)
        ttk.Checkbutton(fuss, text="Trennlinie", variable=self.neu("fusslinie")).grid(
            row=3, column=0, sticky="w", pady=6)

        ttk.Checkbutton(firma, text="Diese Vorlage hat eigene Firmendaten", variable=self.neu("eigene_firma"),
                        command=self.firma_umschalten).grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(firma, foreground="gray", wraplength=520, text="Ohne Haken gelten die Angaben aus "
                  "„Meine Firma“, sie werden hier nur angezeigt.").grid(row=1, column=0, sticky="w")
        innen = ttk.Frame(firma)
        innen.grid(row=2, column=0, columnspan=2, sticky="w", pady=6)
        standard = app.speicher.firma()
        self.eigene_daten = dict(v["firma"] or standard)
        self.fv = formular(innen, kern.FIRMA_FELDER, self.eigene_daten if v["eigene_firma"] else standard)
        self.ku = tk.BooleanVar(self, value=(self.eigene_daten if v["eigene_firma"] else standard).get(
            "kleinunternehmer", False))
        ttk.Checkbutton(innen, text="Kleinunternehmer nach § 19 UStG", variable=self.ku).grid(
            row=len(kern.FIRMA_FELDER), column=1, sticky="w")
        self.firmenfelder = [w for w in innen.winfo_children() if not isinstance(w, ttk.Label)]
        self.firma_sperren()

        knoepfe(f, ("PDF öffnen", self.pdf_oeffnen), ("Speichern", self.speichern)).pack(anchor="e")

        # Jede Änderung zeichnet die Vorschau neu
        for var in [*self.var.values(), *self.fv.values(), self.ku]:
            var.trace_add("write", self.vorschau.aktualisieren)
        for feld in [*self.felder.values(), *self.spalten]:
            for ereignis in ("<KeyRelease>", "<<Paste>>", "<<Cut>>"):
                feld.bind(ereignis, self.vorschau.aktualisieren, add="+")
        self.stand_merken()
        self.vorschau.aktualisieren()
        if not self.lage_gemerkt:
            self.update_idletasks()
            x, y = self.anfangslage
            sb, sh = self.winfo_screenwidth(), self.winfo_screenheight()
            if 0 <= x < sb and 0 <= y < sh:  # nicht über den Bildschirmrand ragen
                self.geometry(f"+{max(0, min(x, sb - self.winfo_reqwidth() - 10))}"
                              f"+{max(0, min(y, sh - self.winfo_reqheight() - 80))}")

    # ---------- Bausteine

    def baukasten_aufbauen(self, seite):
        ttk.Label(seite, wraplength=420, text="In der Vorschau ziehen oder hier Werte eintragen. "
                  "Pfeiltasten verschieben, Umschalt + Pfeiltasten ändern die Größe (je 1 mm)."
                  ).pack(anchor="w", pady=(0, 8))
        knoepfe(seite, ("Textfeld hinzufügen", self.textfeld_hinzu),
                ("Telefon/E-Mail", lambda: self.block_hinzu("kontakt")),
                ("Leistungsangebot", lambda: self.block_hinzu("leistungen")),
                ("Anordnung zurücksetzen", self.zuruecksetzen)).pack(anchor="w")
        ttk.Label(seite, text="Baustein zum Einstellen").pack(anchor="w", pady=(10, 0))
        self.bausteinwahl = ttk.Combobox(seite, state="readonly", width=34)
        self.bausteinwahl.pack(anchor="w")
        self.bausteinwahl.bind("<<ComboboxSelected>>",
                               lambda _: self.vorschau.waehlen(self.bausteinwahl.current()))
        self.eigenschaften = ttk.Frame(seite)
        self.eigenschaften.pack(anchor="w", fill="x", pady=8)
        self.zahlen = {}

    def bausteine(self):
        """Die gerade gültige Anordnung: die gespeicherte oder die automatische."""
        return self.vorschau.anordnung

    def festhalten(self):
        """Ab der ersten eigenen Änderung gehört die Anordnung zur Vorlage."""
        self.vorlage["bausteine"] = self.vorschau.anordnung

    def beschriftung(self, b):
        name = kern.BAUSTEIN_NAMEN[b["typ"]]
        return f"{name}: {kern.einzeilig(b.get('text', ''))[:24]}" if b["typ"] == "text" else name

    def liste_fuellen(self):
        """Alle Bausteine zur Wahl stellen, auch bevor einer in der Vorschau angeklickt wurde."""
        self.bausteinwahl["values"] = [self.beschriftung(b) for b in self.bausteine()]
        if self.vorschau.gewaehlt is None:
            self.bausteinwahl.set("Bitte wählen …")

    def baustein_gewaehlt(self, i):
        """Liste und Eigenschaften passend zur Auswahl zeigen."""
        bausteine = self.bausteine()
        self.liste_fuellen()
        # Nach dem Ziehen nur die Zahlen nachführen, damit ein Textfeld nicht den Cursor verliert
        if i is not None and self.zahlen and self.gezeigt == (i, bausteine[i]["typ"]):
            self.zahlen_zeigen(i)
            return
        for element in self.eigenschaften.winfo_children():
            element.destroy()
        self.zahlen, self.gezeigt = {}, None
        if i is None:
            return
        self.bausteinwahl.current(i)
        b = bausteine[i]
        typ = b["typ"]
        self.gezeigt = (i, typ)

        masse = ttk.Frame(self.eigenschaften)
        masse.pack(anchor="w")
        felder = (("y", "Von oben"),) if typ == "positionen" else (
            ("x", "Von links"), ("y", "Von oben"), ("b", "Breite"), ("h", "Höhe"))
        for n, (schluessel, titel) in enumerate(felder):
            ttk.Label(masse, text=f"{titel} (mm)").grid(row=n // 2, column=n % 2 * 2, sticky="w",
                                                        padx=(0, 6), pady=2)
            var = tk.StringVar(self)
            feld = ttk.Spinbox(masse, textvariable=var, from_=0, to=297, increment=1, width=7,
                               command=lambda s=schluessel: self.zahl_setzen(i, s))
            feld.grid(row=n // 2, column=n % 2 * 2 + 1, sticky="w", padx=(0, 14))
            for ereignis in ("<Return>", "<FocusOut>"):
                feld.bind(ereignis, lambda _, s=schluessel: self.zahl_setzen(i, s))
            self.zahlen[schluessel] = var
        self.zahlen_zeigen(i)

        def auswahl(titel, schluessel, werte, vorgabe):
            zeile = ttk.Frame(self.eigenschaften)
            zeile.pack(anchor="w", pady=2)
            ttk.Label(zeile, text=titel, width=12).pack(side="left")
            box = ttk.Combobox(zeile, state="readonly", width=8, values=werte)
            box.set(b.get(schluessel, vorgabe))
            box.pack(side="left")
            box.bind("<<ComboboxSelected>>", lambda _: self.eigenschaft(i, schluessel, box.get()))

        if typ == "logo":
            auswahl("Waagerecht", "ausrichtung", ["links", "mitte", "rechts"], "links")
        elif typ != "positionen":
            Formatfelder(self.eigenschaften, b, self.gestaltet).pack(anchor="w", pady=(4, 2))
            auswahl("Senkrecht", "senkrecht", ["oben", "mitte", "unten"], "oben")
        if typ == "text":
            feld = self.textfeld(self.eigenschaften, b.get("text", ""), 56, 3)
            feld.pack(anchor="w")
            uebernehmen = lambda: self.eigenschaft(i, "text", feld.get("1.0", "end").strip())
            feld.bind("<KeyRelease>", lambda _: uebernehmen())
            feld.bind("<<Paste>>", lambda _: self.after_idle(uebernehmen), add="+")
            ttk.Label(self.eigenschaften, text="Platzhalter: {nummer} {datum} {faellig} {betrag} {kunde}",
                      foreground="gray").pack(anchor="w")
        if typ not in kern.BAUSTEINE_PFLICHT:
            ttk.Button(self.eigenschaften, text="Baustein entfernen",
                       command=lambda: self.entfernen(i)).pack(anchor="w", pady=(8, 0))
        else:
            ttk.Label(self.eigenschaften, text="Pflichtangabe: lässt sich nicht entfernen.",
                      foreground="gray").pack(anchor="w", pady=(8, 0))

    def zahlen_zeigen(self, i):
        b = self.bausteine()[i]
        for schluessel, var in self.zahlen.items():
            wert = self.vorschau.hoehe(i) if schluessel == "h" else b[schluessel]
            var.set(f"{round(wert, 1):g}".replace(".", ","))

    def zahl_setzen(self, i, schluessel):
        """Eingetragenen Wert übernehmen; unmögliche Werte werden auf das Erlaubte begrenzt."""
        bausteine = self.bausteine()
        if i >= len(bausteine) or schluessel not in self.zahlen:
            return
        b = bausteine[i]
        bisher = self.vorschau.hoehe(i) if schluessel == "h" else b[schluessel]
        try:
            wert = float(kern.zahl(self.zahlen[schluessel].get()))
        except kern.Fehler:
            wert = bisher
        if abs(wert - bisher) < 0.05:
            self.zahlen_zeigen(i)
            return
        if schluessel in ("x", "y"):
            lage = {"x": b.get("x", 0), "y": b["y"], schluessel: wert}
            kern.baustein_setzen(bausteine, i, lage["x"], lage["y"], False, self.vorschau.hoehen)
        elif schluessel == "b":
            b["b"] = round(min(max(wert, 15), 210 - b["x"]), 1)
        else:
            minimum = 5 if b["typ"] == "logo" else self.vorschau.inhalte.get(i, 4)
            b["h"] = self.vorschau.hoehen[i] = round(min(max(wert, minimum), 200), 1)
        self.vorschau.rahmen_zeichnen()
        self.vorschau.uebernehmen()

    def eigenschaft(self, i, schluessel, wert):
        self.bausteine()[i][schluessel] = wert
        self.festhalten()
        self.vorschau.aktualisieren()

    def gestaltet(self):
        self.festhalten()
        self.vorschau.aktualisieren()

    def block_hinzu(self, typ):
        """Leistungsangebot bzw. Telefon und E-Mail als eigener Baustein."""
        if any(b["typ"] == typ for b in self.bausteine()):
            raise kern.Fehler(f"„{kern.BAUSTEIN_NAMEN[typ]}“ gibt es schon.")
        self.textfeld_hinzu(typ)

    def textfeld_hinzu(self, typ="text"):
        bausteine = self.bausteine()
        # Unter den untersten Baustein, damit nichts verdeckt wird; die Positionen rücken mit
        linie = next(b for b in bausteine if b["typ"] == "positionen")
        unten = max((b["y"] + self.vorschau.hoehe(i) for i, b in enumerate(bausteine) if b is not linie),
                    default=5)
        y = min(round(unten) + 2, 220)
        linie["y"] = max(linie["y"], y + 8)
        neu = {"typ": typ, "x": 20, "y": y, "b": 80, "ausrichtung": "links"}
        if typ == "text":
            neu["text"] = "Neuer Text"
        bausteine.append(neu)
        self.festhalten()
        self.vorschau.waehlen(len(bausteine) - 1)
        self.vorschau.aktualisieren()

    def entfernen(self, i):
        del self.bausteine()[i]
        self.festhalten()
        self.vorschau.hoehen, self.vorschau.inhalte = {}, {}  # Nummern haben sich verschoben
        self.vorschau.waehlen(None)
        self.vorschau.aktualisieren()

    def zuruecksetzen(self):
        if messagebox.askyesno("Anordnung zurücksetzen", "Zur automatischen Anordnung zurückkehren "
                               "und eigene Textfelder entfernen?", parent=self):
            self.vorlage["bausteine"] = []
            self.vorschau.waehlen(None)
            self.vorschau.aktualisieren()

    def art_gewaehlt(self, _=None):
        """Neue Vorlage: mit der mitgelieferten Gestaltung der gewählten Art neu öffnen."""
        art = next(a for a, titel in kern.VORLAGEN_ARTEN.items() if titel == self.art.get())
        if art != self.vorlage["art"]:
            app = self.app
            self.destroy()
            VorlageDialog(app, neue_vorlage(app.speicher, art))

    def neu(self, schluessel):
        wert = self.vorlage[schluessel]
        typ = tk.BooleanVar if isinstance(wert, bool) else tk.StringVar
        self.var[schluessel] = typ(self, value=wert)
        return self.var[schluessel]

    def textfeld(self, eltern, inhalt, breite, hoehe):
        t = tk.Text(eltern, width=breite, height=hoehe, font=("Segoe UI", 9), wrap="word", undo=True)
        t.insert("1.0", inhalt)
        return t

    def farbwahl(self, eltern, schluessel):
        zeile = ttk.Frame(eltern)
        feld = tk.Label(zeile, width=4, bg=self.vorlage[schluessel], relief="solid", borderwidth=1)
        feld.pack(side="left", padx=(0, 8))

        def waehlen():
            gewaehlt = colorchooser.askcolor(self.vorlage[schluessel], parent=self)[1]
            if gewaehlt:
                self.vorlage[schluessel] = gewaehlt
                feld.config(bg=gewaehlt)
                self.vorschau.aktualisieren()

        ttk.Button(zeile, text="Wählen…", command=waehlen).pack(side="left")
        return zeile

    def bereich_zeigen(self, _=None):
        for element in self.bereichsrahmen.winfo_children():
            element.destroy()
        name = list(kern.TEXTBEREICHE)[self.bereich.current()]
        werte = self.vorlage["stile"].setdefault(name, {})
        # in der Tabelle geben die Spalten die Ausrichtung vor
        Formatfelder(self.bereichsrahmen, werte, lambda: self.vorschau.aktualisieren(),
                     ausrichtung=name not in ("tabellenkopf", "positionen")).pack(anchor="w")

    def schluessel(self):
        return "vorlage", self.vorlage.get("id")

    def aktualisieren(self):
        if not self.var["eigene_firma"].get():  # angezeigt wird „Meine Firma“
            firma = self.app.speicher.firma()
            for schluessel, variable in self.fv.items():
                variable.set(firma.get(schluessel, ""))
            self.ku.set(firma.get("kleinunternehmer", False))
        self.vorschau.aktualisieren()

    def firma_sperren(self):
        an = self.var["eigene_firma"].get()
        for feld in self.firmenfelder:
            feld.state(["!disabled" if an else "disabled"])

    def firma_umschalten(self):
        """Ohne Haken die Standardangaben zeigen; die eigenen bleiben für später gemerkt."""
        an = self.var["eigene_firma"].get()
        if not an:
            self.eigene_daten = self.firmendaten()
        daten = self.eigene_daten if an else self.app.speicher.firma()
        for schluessel, variable in self.fv.items():
            variable.set(daten.get(schluessel, ""))
        self.ku.set(daten.get("kleinunternehmer", False))
        self.firma_sperren()

    def firmendaten(self):
        return {**{s: x.get().strip() for s, x in self.fv.items()}, "kleinunternehmer": self.ku.get()}

    def logo_waehlen(self):
        pfad = filedialog.askopenfilename(parent=self,
                                          filetypes=[("Bilder", "*.png *.jpg *.jpeg *.gif *.bmp")])
        if pfad:
            self.vorlage["logo"] = pdf.lade_logo(pfad)
            self.vorlage["logo_name"] = os.path.basename(pfad)
            self.logotext["text"] = self.vorlage["logo_name"]

    def logo_weg(self):
        self.vorlage["logo"] = self.vorlage["logo_name"] = ""
        self.logotext["text"] = KEIN_LOGO

    def sammeln(self):
        """Eingaben in die Vorlage übernehmen, noch ohne Prüfung."""
        v = self.vorlage
        for schluessel, var in self.var.items():
            v[schluessel] = var.get()
        for schluessel, feld in self.felder.items():
            v[schluessel] = feld.get("1.0", "end").strip()
        v["fusszeile"] = [t.get("1.0", "end").strip() for t in self.spalten]
        v["firma"] = self.firmendaten() if v["eigene_firma"] else self.eigene_daten
        v["stile"] = {name: werte for name, werte in v["stile"].items() if werte}
        return v

    def stand(self):
        return json.dumps(self.sammeln(), sort_keys=True)

    def lesen(self):
        v = self.sammeln()
        v["name"] = v["name"].strip()
        if not v["name"]:
            raise kern.Fehler("Bitte einen Namen für die Vorlage angeben.")
        return v

    def vorschau_bytes(self):
        v, info = self.sammeln(), {}
        inhalt = vorschau_pdf(v, v["firma"] if v["eigene_firma"] else self.app.speicher.firma(), info)
        # Gespeicherte Anordnung weiterbearbeiten, sonst die eben automatisch erzeugte
        self.vorschau.anordnung = v["bausteine"] or info["bausteine"]
        self.vorschau.hoehen, self.vorschau.inhalte = info["hoehen"], info["inhalte"]
        if self.vorschau.gewaehlt is not None:
            self.baustein_gewaehlt(self.vorschau.gewaehlt)
        else:
            self.liste_fuellen()
        return inhalt

    def pdf_oeffnen(self):
        self.lesen()
        inhalt = self.vorschau_bytes()
        with tempfile.NamedTemporaryFile(delete=False, prefix="vorschau_", suffix=".pdf") as datei:
            datei.write(inhalt)
        os.startfile(datei.name)

    def speichern(self):
        v = self.lesen()
        # Probelauf: eine Vorlage, die keine PDF ergibt, nicht speichern
        vorschau_pdf(v, v["firma"] if v["eigene_firma"] else self.app.speicher.firma())
        self.app.speicher.vorlage_speichern(v)
        self.destroy()
        self.app.laden()


def neue_vorlage(speicher, art="rechnung"):
    """Die erste Vorlage einer Art wird gleich deren Standardvorlage."""
    name = "Neue Vorlage" if art == "rechnung" else kern.VORLAGEN_ARTEN[art]
    return {**copy.deepcopy(kern.VORLAGEN_VORGABEN[art]), "name": name,
            "standard": not any(v["art"] == art for v in speicher.vorlagen())}


def vorlagen_reiter(app, eltern):
    def gewaehlt():
        a = tab.selection()
        if not a:
            raise kern.Fehler("Bitte zuerst eine Vorlage auswählen.")
        return next(v for v in app.speicher.vorlagen() if v["id"] == int(a[0]))

    def neu():
        VorlageDialog(app, neue_vorlage(app.speicher))

    def duplizieren():
        v = gewaehlt()
        v.pop("id")
        app.speicher.vorlage_speichern({**v, "name": v["name"] + " (Kopie)", "standard": False})
        app.laden()

    def loeschen():
        v = gewaehlt()
        nicht_geoeffnet(app, "vorlage", v["id"], "Diese Vorlage")
        if messagebox.askyesno("Vorlage löschen", f"Vorlage „{v['name']}“ löschen?\n"
                               "Bereits festgeschriebene Rechnungen bleiben unverändert."):
            app.speicher.vorlage_loeschen(v["id"])
            app.laden()

    def bearbeiten():
        v = gewaehlt()
        if not offenes_fenster(app, "vorlage", v["id"]):
            VorlageDialog(app, v)

    leiste = knoepfe(eltern, ("Neue Vorlage", neu), ("Bearbeiten", bearbeiten),
                     ("Duplizieren", duplizieren), ("Löschen", loeschen))
    leiste.pack(anchor="w")
    tab = tabelle(eltern, [("Vorlage", 260, "w"), ("Für", 90, "w"), ("Firmendaten", 270, "w"),
                           ("Standard", 90, "w")])
    tab.pack(fill="both", expand=True, pady=8)
    doppelklick(tab, bearbeiten)
    menue = kontextmenue(tab, ("Bearbeiten", bearbeiten), ("Duplizieren", duplizieren),
                         ("Löschen", loeschen))
    app.pruefer.append(mit_auswahl(tab, leiste.winfo_children()[1:], menue))
    return tab
