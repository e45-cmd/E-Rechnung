"""Entwurf einer Rechnung, eines Stornos oder Angebots bearbeiten, mit Vorschau."""
import tkinter as tk
from tkinter import ttk

import kern
from auswahlfeld import Auswahlfeld
from datumsfeld import Datumsfeld
from dialoge import Dialog, Textfeld, knoepfe, kontextmenue, tabelle
import meldung as messagebox
from vorschau import Vorschau, entwurf_pdf


def kunde_beschriftung(k):
    zusatz = f"  ({k['referenz']})" if k.get("referenz") else ""
    return f"{k['name']}, {k.get('ort', '')}{zusatz}"


def artikel_beschriftung(a):
    text = kern.einzeilig(a["text"])
    zeichen = kern.waehrungszeichen(kern.waehrung(a))
    return f"{a.get('nummer', '')}  {text}".strip() + f"  ({a['preis']} {zeichen} / {a['einheit']})"


OHNE_ZIEL = "Ohne Zahlungsziel"
KEIN_BEZUG = "kein Bezug"


class RechnungDialog(Dialog):
    modal = False

    def __init__(self, app, rechnung):
        self.angebot = rechnung.get("art") == "angebot"
        storno = rechnung.get("storno_zu")  # Kunde und Positionen stehen dann fest
        super().__init__(app, "Angebotsentwurf" if self.angebot else
                         "Stornoentwurf" if storno else "Rechnungsentwurf")
        self.r = rechnung
        self.geladen = None  # die Position, deren Werte gerade in den Eingabefeldern stehen
        self.gezogen = None  # Zeile, die gerade mit der Maus verschoben wird
        # Links die Eingabe, rechts die Vorschau
        f = ttk.Frame(self.rahmen)
        f.pack(side="left", fill="y")
        self.vorschau = Vorschau(self.rahmen, self.vorschau_pdf,
                                 hoehe=max(400, min(760, self.winfo_screenheight() - 160)))
        self.vorschau.pack(side="left", fill="both", expand=True, padx=(14, 0))
        kopf = ttk.Frame(f)
        kopf.pack(fill="x")
        ttk.Label(kopf, text="Kunde").grid(row=0, column=0, sticky="w")
        self.kunde = Auswahlfeld(kopf, self, app.speicher.kunden(), kern.KUNDE_SUCHFELDER,
                                 kunde_beschriftung, rechnung["kunde_id"],
                                 bei_wahl=lambda _: self.kunde_gewaehlt())
        self.kunde.grid(row=0, column=1, columnspan=5, sticky="w", pady=2)
        if rechnung["kunde_id"] is None:
            self.after(100, self.kunde.focus_set)
        ttk.Label(kopf, text="Vorlage").grid(row=3, column=0, sticky="w")
        art = "angebot" if self.angebot else "storno" if storno else "rechnung"
        self.vorlagen = kern.vorlagen_auswahl(app.speicher.vorlagen(), art)
        self.vorlage = ttk.Combobox(kopf, values=list(self.vorlagen), state="readonly", width=44)
        self.vorlage.grid(row=3, column=1, columnspan=5, sticky="w", pady=2)
        self.vorlage.set(next((t for t, i in self.vorlagen.items() if i == rechnung.get("vorlage_id")),
                              next(iter(self.vorlagen))))
        self.vorlage.bind("<<ComboboxSelected>>", self.vorlage_gewaehlt)
        if storno and not any(v["art"] == "storno" for v in app.speicher.vorlagen()):
            self.vorlage.config(state="disabled")

        self.v = {s: tk.StringVar(self, value=rechnung[s])
                  for s in ("datum", "leistungsdatum", "faellig")}
        datumsfelder = ((1, 0, "datum", "Angebotsdatum"), (1, 2, "faellig", "Gültig bis")) \
            if self.angebot else ((1, 0, "datum", "Rechnungsdatum"),
                                  (1, 2, "leistungsdatum", "Leistungsdatum"),
                                  (2, 2, "faellig", "Fällig am"))
        for zeile, spalte, s, titel in datumsfelder:
            ttk.Label(kopf, text=titel).grid(row=zeile, column=spalte, sticky="w", padx=(0, 6))
            feld = Datumsfeld(kopf, self, self.v[s])
            feld.grid(row=zeile, column=spalte + 1, sticky="w", padx=(0, 16), pady=2)
            if storno and s == "leistungsdatum":
                feld.sperren()
        ziel_titel = ttk.Label(kopf, text="Zahlungsziel")
        ziel_titel.grid(row=2, column=0, sticky="w", padx=(0, 6))
        self.ziel = ttk.Combobox(kopf, state="readonly", width=14, values=[
            f"{t} Tage" for t in kern.ZAHLUNGSZIELE] + [OHNE_ZIEL, "Eigenes Datum"])
        self.ziel.config(width=18)
        self.ziel.grid(row=2, column=1, sticky="w", pady=2)
        self.ziel.bind("<<ComboboxSelected>>", self.faellig_berechnen)
        if self.angebot:  # ein Angebot hat kein Zahlungsziel
            ziel_titel.grid_remove()
            self.ziel.grid_remove()
        else:
            self.ziel_anzeigen()
            self.v["datum"].trace_add("write", self.faellig_berechnen)
            self.v["faellig"].trace_add("write", self.ziel_anzeigen)

        ttk.Label(kopf, text="Betreff").grid(row=4, column=0, sticky="w")
        self.betreff = tk.StringVar(self, value=rechnung.get("betreff", ""))
        betreff = ttk.Entry(kopf, textvariable=self.betreff, width=66)
        betreff.grid(row=4, column=1, columnspan=5, sticky="w", pady=2)
        self.bezug_titel = ttk.Label(kopf, text="Zu Angebot")
        self.bezug = ttk.Combobox(kopf, state="readonly", width=44)
        self.bezug.bind("<<ComboboxSelected>>", self.bezug_gewaehlt)
        if not (self.angebot or storno):
            self.bezug_titel.grid(row=5, column=0, sticky="w")
            self.bezug.grid(row=5, column=1, columnspan=5, sticky="w", pady=2)
            self.bezug_zeigen()
        if storno:
            self.kunde.sperren()
            betreff.state(["disabled"])
        ttk.Label(f, text="Anrede und Freitext vor den Positionen (leer = Einleitung der Vorlage)").pack(
            anchor="w", pady=(8, 0))
        self.freitext = tk.Text(f, height=6 if self.winfo_screenheight() >= 900 else 3, width=70,
                                font=("Segoe UI", 9), wrap="word", undo=True)
        self.freitext.insert("1.0", rechnung.get("freitext", ""))
        self.freitext.pack(fill="x")

        # Vor der Tabelle gepackt: Wird es eng, schrumpft die Tabelle und nicht die Knöpfe
        unten = ttk.Frame(f)
        unten.pack(side="bottom", fill="x")
        self.tab = tabelle(f, [("Beschreibung", 300, "w"), ("Menge", 70, "e"), ("Einheit", 80, "w"),
                               ("Preis netto", 90, "e"), ("USt %", 60, "e")], 5)
        self.tab.pack(fill="both", expand=True, pady=(10, 6))
        self.tab.bind("<<TreeviewSelect>>", self.auswahl)
        if not storno:
            self.tab.bind("<ButtonPress-1>", self.ziehen_beginnen)
            self.tab.bind("<B1-Motion>", self.ziehen)
            self.tab.bind("<ButtonRelease-1>", self.ziehen_beenden)
            kontextmenue(self.tab, ("Nach oben", lambda: self.schieben(-1)),
                         ("Nach unten", lambda: self.schieben(1)), ("Entfernen", self.entfernen))

        wahl = ttk.Frame(unten)
        wahl.pack(fill="x", pady=(0, 6))
        ttk.Label(wahl, text="Artikel übernehmen").pack(side="left", padx=(0, 6))
        self.artikelwahl = Auswahlfeld(wahl, self, app.speicher.artikel(), kern.ARTIKEL_SUCHFELDER,
                                       artikel_beschriftung, bei_wahl=self.artikel_gewaehlt)
        self.artikelwahl.pack(side="left")

        ein = ttk.Frame(unten)
        ein.pack(fill="x")
        self.p = {s: tk.StringVar() for s in ("text", "menge", "preis", "einheit", "satz")}
        for i, titel in enumerate(("Beschreibung", "Menge", "Einheit", "Preis netto", "Währung", "USt %")):
            ttk.Label(ein, text=titel).grid(row=0, column=i, sticky="w")
        self.beschreibung = Textfeld(ein, self.p["text"], width=44,
                                     height=3 if self.winfo_screenheight() >= 900 else 2)
        self.beschreibung.grid(row=1, column=0, rowspan=2, padx=(0, 4))
        ttk.Entry(ein, textvariable=self.p["menge"], width=9).grid(row=1, column=1, padx=(0, 4), sticky="n")
        ttk.Combobox(ein, textvariable=self.p["einheit"], values=list(kern.EINHEITEN),
                     state="readonly", width=9).grid(row=1, column=2, padx=(0, 4), sticky="n")
        ttk.Entry(ein, textvariable=self.p["preis"], width=12).grid(row=1, column=3, padx=(0, 4), sticky="n")
        ttk.Combobox(ein, textvariable=self.p["satz"], values=kern.SAETZE,
                     state="readonly", width=5).grid(row=1, column=5, sticky="n")
        # Gilt für den ganzen Beleg: Eine E-Rechnung kennt nur eine Währung
        self.waehrung = tk.StringVar(self)
        ttk.Combobox(ein, textvariable=self.waehrung, values=list(kern.WAEHRUNGEN.values()),
                     state="readonly", width=13).grid(row=1, column=4, padx=(0, 4), sticky="n")
        ttk.Label(ein, text="0 % = Reverse Charge (EU)", foreground="gray").grid(
            row=2, column=3, columnspan=3, sticky="e")
        self.p["arbeit"] = tk.StringVar(self)
        ttk.Checkbutton(ein, text="Arbeitskosten", variable=self.p["arbeit"], onvalue="1",
                        offvalue="").grid(row=2, column=1, columnspan=2, sticky="nw")
        leiste = knoepfe(unten, ("Änderung speichern", self.aendern), ("Als neue Position", self.hinzu),
                         ("Entfernen", self.entfernen), ("↑ Nach oben", lambda: self.schieben(-1)),
                         ("↓ Nach unten", lambda: self.schieben(1)))
        leiste.pack(anchor="w", pady=6)
        k = leiste.winfo_children()
        self.nur_mit_auswahl = [k[0], *k[2:]]  # ohne gewählte Position ausgegraut
        if storno:
            for bereich in (wahl, ein, leiste):
                bereich.pack_forget()
            ttk.Label(unten, foreground="gray", text=f"Kunde und Positionen stammen aus {storno['nummer']} "
                      "und lassen sich nicht ändern.").pack(anchor="w", pady=(0, 6))

        ttk.Label(unten, text="Hinweistext am Ende").pack(anchor="w")
        self.notiz = tk.Text(unten, height=2, width=70, font=("Segoe UI", 9))
        self.notiz.insert("1.0", rechnung["notiz"])
        self.notiz.pack(fill="x")
        self.lohn = tk.BooleanVar(self, value=rechnung.get("lohnhinweis", True))
        self.test = tk.BooleanVar(self, value=rechnung.get("test", False))
        if not self.angebot:
            haken = ttk.Frame(unten)
            haken.pack(anchor="w", pady=(4, 0))
            ttk.Checkbutton(haken, text="Markierte Arbeitskosten ausweisen (§ 35a EStG)",
                            variable=self.lohn, command=self.lohn_geaendert).pack(side="left")
            test = ttk.Checkbutton(haken, text="Testrechnung (später löschbar)", variable=self.test,
                                   command=self.test_geaendert)
            test.pack(side="left", padx=(16, 0))
            if storno:  # ein Storno ist genau dann ein Test, wenn sein Original einer ist
                test.state(["disabled"])
        self.anlagenrahmen = ttk.Frame(unten)
        self.anlagenrahmen.pack(fill="x")
        self.anlagen_zeigen()
        self.kursrahmen = ttk.Frame(unten)
        self.kursrahmen.pack(anchor="e")
        self.kurs = tk.StringVar(self, value=rechnung.get("kurs", ""))
        self.kurs.trace_add("write", self.kurs_geaendert)
        self.summe = ttk.Label(unten, font=("Segoe UI", 10, "bold"))
        self.summe.pack(anchor="e", pady=8)
        self.speicherknoepfe = knoepfe(unten, ("Entwurf speichern", self.speichern),
                ("Speichern und Angebot erstellen" if self.angebot else "Speichern und festschreiben",
                 self.abschliessen))
        self.speicherknoepfe.pack(anchor="e")
        for v in self.v.values():
            v.trace_add("write", self.vorschau.aktualisieren)
        self.notiz.bind("<KeyRelease>", self.vorschau.aktualisieren)
        self.notiz.bind("<<Paste>>", self.vorschau.aktualisieren, add="+")
        self.betreff.trace_add("write", self.vorschau.aktualisieren)
        for ereignis in ("<KeyRelease>", "<<Paste>>", "<<Cut>>"):
            self.freitext.bind(ereignis, self.vorschau.aktualisieren, add="+")
        self.leeren()
        self.zeigen()
        if not self.lage_gemerkt:  # eine selbst gewählte Position bleibt unangetastet
            self.ins_bild_ruecken()
        self.stand_merken()

    def schluessel(self):
        return "angebot" if self.angebot else "rechnung", self.r.get("id")

    def aktualisieren(self):
        sp = self.app.speicher
        for feld, eintraege in ((self.kunde, sp.kunden()), (self.artikelwahl, sp.artikel())):
            feld.eintraege = eintraege
            if feld.wert_id is not None:
                feld.setzen(feld.wert_id)
        gewaehlt = self.vorlagen.get(self.vorlage.get())
        art = "angebot" if self.angebot else "storno" if self.r.get("storno_zu") else "rechnung"
        self.vorlagen = kern.vorlagen_auswahl(sp.vorlagen(), art)
        self.vorlage["values"] = list(self.vorlagen)
        self.vorlage.set(next((t for t, i in self.vorlagen.items() if i == gewaehlt),
                              next(iter(self.vorlagen))))
        if not (self.angebot or self.r.get("storno_zu")):
            self.bezug_zeigen()
        self.anlagen_zeigen()
        self.zeigen()

    def stand(self):
        offen = self.geaendert() or (self.index() is None and bool(self.p["text"].get().strip()))
        return (self.kunde.text.get(), self.vorlage.get(), [v.get() for v in self.v.values()],
                self.texte(), self.lohn.get(), self.test.get(), self.r.get("angebot"),
                self.r.get("ohne_anlagen", []), self.r.get("waehrung"), self.r.get("kurs"),
                [dict(p) for p in self.r["positionen"]], offen)

    def ins_bild_ruecken(self):
        """Beim ersten Öffnen nicht über den rechten oder unteren Bildschirmrand ragen."""
        self.update_idletasks()
        x, y = self.anfangslage  # winfo_x() ist vor dem Anzeigen noch 0
        breite, hoehe = self.winfo_reqwidth(), self.winfo_reqheight()
        sb, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        if 0 <= x < sb and 0 <= y < sh:  # nur auf dem Hauptbildschirm
            self.geometry(f"+{max(0, min(x, sb - breite - 10))}+{max(0, min(y, sh - hoehe - 80))}")

    def texte(self):
        return {"betreff": self.betreff.get().strip(),
                "freitext": self.freitext.get("1.0", "end").strip(),
                "notiz": self.notiz.get("1.0", "end").strip()}

    def vorschau_pdf(self):
        entwurf = {**self.r, **self.texte(),
                   **{s: v.get().strip() for s, v in self.v.items()}}
        firma, vorlage = self.app.speicher.absender_und_vorlage(entwurf)
        kunde = self.app.speicher.kunde(self.kunde.wert_id) if self.kunde.wert_id else None
        return entwurf_pdf(entwurf, firma, kunde, vorlage, self.ku())

    def ku(self):
        if self.r.get("storno_zu"):
            return self.r["kleinunternehmer"]
        return self.app.speicher.absender_und_vorlage(self.r)[0].get("kleinunternehmer", False)

    def bezug_zeigen(self):
        """Zur Wahl stehen die erstellten Angebote dieses Kunden."""
        self.bezuege = {KEIN_BEZUG: None}
        for a in self.app.speicher.angebote():
            if a["nummer"] and a["kunde_id"] == self.kunde.wert_id:
                self.bezuege[f"{a['nummer']} vom {a['datum']}"] = {"nummer": a["nummer"], "datum": a["datum"]}
        bisher = self.r.get("angebot")
        self.bezug["values"] = list(self.bezuege)
        self.bezug.set(f"{bisher['nummer']} vom {bisher['datum']}" if bisher else KEIN_BEZUG)

    def bezug_gewaehlt(self, _=None):
        wahl = self.bezuege.get(self.bezug.get())
        if wahl:
            self.r["angebot"] = wahl
        else:
            self.r.pop("angebot", None)
        self.vorschau.aktualisieren()

    def kunde_gewaehlt(self):
        if not (self.angebot or self.r.get("storno_zu")):
            self.bezug_zeigen()
            if self.bezug.get() not in self.bezuege:  # gehört zu einem anderen Kunden
                self.bezug.set(KEIN_BEZUG)
                self.r.pop("angebot", None)
        self.anlagen_zeigen()
        self.vorschau.aktualisieren()

    def anlagen_zeigen(self):
        """Die Dateien des Kunden als Haken: angehakt wird beim Festschreiben angehängt."""
        for kind in self.anlagenrahmen.winfo_children():
            kind.destroy()
        kunde = self.app.speicher.kunde(self.kunde.wert_id) if self.kunde.wert_id else None
        self.anlagenhaken = {}
        if self.angebot or not (kunde or {}).get("anlagen"):
            self.anlagenrahmen.config(height=1)  # sonst bliebe die alte Höhe stehen
            return
        ttk.Label(self.anlagenrahmen, text="Anlagen:").pack(side="left")
        for a in kunde["anlagen"]:
            haken = tk.BooleanVar(self, value=a["datei"] not in self.r.get("ohne_anlagen", []))
            ttk.Checkbutton(self.anlagenrahmen, text=a["titel"], variable=haken,
                            command=self.anlagen_geaendert).pack(side="left", padx=6)
            self.anlagenhaken[a["datei"]] = haken

    def anlagen_geaendert(self):
        ohne = [datei for datei, haken in self.anlagenhaken.items() if not haken.get()]
        if ohne:
            self.r["ohne_anlagen"] = ohne
        else:
            self.r.pop("ohne_anlagen", None)

    def test_geaendert(self):
        if self.test.get():
            self.r["test"] = True
        else:
            self.r.pop("test", None)
        self.vorschau.aktualisieren()

    def lohn_geaendert(self):
        if self.lohn.get():
            self.r.pop("lohnhinweis", None)
        else:
            self.r["lohnhinweis"] = False
        self.vorschau.aktualisieren()

    def vorlage_gewaehlt(self, _=None):
        self.r["vorlage_id"] = self.vorlagen[self.vorlage.get()]
        self.zeigen()

    def faellig_berechnen(self, *_):
        """Gewähltes Zahlungsziel auf das Rechnungsdatum anwenden."""
        if self.ziel.get() == OHNE_ZIEL:
            self.v["faellig"].set("")
        elif self.ziel.current() < len(kern.ZAHLUNGSZIELE):
            try:
                faellig = kern.faellig_am(self.v["datum"].get(), kern.ZAHLUNGSZIELE[self.ziel.current()])
            except (kern.Fehler, OverflowError):
                return  # Datum noch unvollständig
            self.v["faellig"].set(faellig)

    def ziel_anzeigen(self, *_):
        tage = kern.zahlungsziel(self.v["datum"].get(), self.v["faellig"].get())
        if not self.v["faellig"].get().strip():
            self.ziel.set(OHNE_ZIEL)
        else:
            self.ziel.set(f"{tage} Tage" if tage else "Eigenes Datum")

    def artikel_gewaehlt(self, a):
        """Füllt die Eingabefelder; die Position ist eine Kopie und bleibt änderbar."""
        self.abwaehlen()
        for s in ("text", "preis", "einheit", "satz"):
            self.p[s].set(a[s])
        self.p["arbeit"].set(a.get("arbeit", ""))
        self.p["menge"].set("1")
        self.waehrung.set(kern.WAEHRUNGEN[kern.waehrung(a)])

    def leeren(self):
        for s, wert in (("text", ""), ("menge", "1"), ("preis", ""), ("einheit", "Stunde"), ("satz", "19"),
                        ("arbeit", "")):
            self.p[s].set(wert)
        self.waehrung.set(kern.WAEHRUNGEN[kern.waehrung(self.r)])
        self.artikelwahl.setzen(None)
        self.abwaehlen()

    def zeigen(self):
        self.tab.delete(*self.tab.get_children())
        for i, p in enumerate(self.r["positionen"]):
            self.tab.insert("", "end", iid=str(i), values=(
                kern.einzeilig(p["text"]), p["menge"], p["einheit"], p["preis"], "–" if self.ku() else p["satz"]))
            if p is self.geladen:
                self.tab.selection_set(str(i))
                self.tab.see(str(i))
        s = kern.berechne(self.r, self.ku())
        code = kern.waehrung(self.r)
        self.summe["text"] = (f"Netto {kern.geld(s['netto'], code)}    USt {kern.geld(s['steuer'], code)}    "
                              f"Gesamt {kern.geld(s['brutto'], code)}")
        self.kurs_zeigen(s["steuer"])
        self.vorschau.aktualisieren()

    def kurs_zeigen(self, steuer):
        """Weist eine Rechnung in fremder Währung Steuer aus, muss sie auch in Euro darauf stehen."""
        code = kern.waehrung(self.r)
        if self.angebot or code == "EUR" or not steuer:
            for kind in self.kursrahmen.winfo_children():
                kind.destroy()
            self.kursrahmen.config(height=1)  # sonst bliebe die alte Höhe stehen
            return
        if not self.kursrahmen.winfo_children():
            ttk.Label(self.kursrahmen, text="Umrechnungskurs: 1 EUR =").pack(side="left")
            feld = ttk.Entry(self.kursrahmen, textvariable=self.kurs, width=10)
            feld.pack(side="left", padx=4)
            ttk.Label(self.kursrahmen).pack(side="left")
            if self.r.get("storno_zu"):  # der Kurs des Originals
                feld.state(["disabled"])
        self.kursrahmen.winfo_children()[2]["text"] = f"{code}  (für die USt in Euro)"

    def kurs_geaendert(self, *_):
        if self.kurs.get().strip():
            self.r["kurs"] = self.kurs.get().strip()
        else:
            self.r.pop("kurs", None)
        self.vorschau.aktualisieren()

    def waehrung_uebernehmen(self, andere):
        """Die in der Eingabe gewählte Währung für den ganzen Beleg übernehmen; False bei „Nein“."""
        neu = kern.waehrung_von_auswahl(self.waehrung.get())
        if neu == kern.waehrung(self.r):
            return True
        if andere and not messagebox.askyesno(
                "Währung ändern", "Ein Beleg kann nur eine Währung haben. Sollen alle Positionen "
                f"in {neu} gelten?\n\nDie Preise werden nicht umgerechnet, bitte prüfe sie.",
                parent=self):
            return False
        if neu == "EUR":
            self.r.pop("waehrung", None)
        else:
            self.r["waehrung"] = neu
        self.kurs.set("")  # ein Kurs gilt nur für seine Währung
        return True

    def index(self):
        a = self.tab.selection()
        return int(a[0]) if a else None

    def auswahl(self, _=None):
        i = self.index()
        if i is None:
            self.geladen = None
        elif self.r["positionen"][i] is not self.geladen:  # Verschieben behält Getipptes
            self.geladen = self.r["positionen"][i]
            for s, v in self.p.items():
                v.set(self.geladen.get(s, ""))
            self.waehrung.set(kern.WAEHRUNGEN[kern.waehrung(self.r)])
        self.knopfzustand()

    def knopfzustand(self):
        for knopf in self.nur_mit_auswahl:
            knopf.state(["!disabled" if self.geladen is not None else "disabled"])

    def abwaehlen(self):
        self.geladen = None
        self.tab.selection_remove(*self.tab.selection())
        self.knopfzustand()

    def geaendert(self):
        """Weichen die Eingabefelder von der gewählten Position ab?"""
        return self.geladen is not None and (
            self.waehrung.get() != kern.WAEHRUNGEN[kern.waehrung(self.r)]
            or any(v.get().strip() != self.geladen.get(s, "") for s, v in self.p.items()))

    def verschieben(self, von, nach):
        positionen = self.r["positionen"]
        if 0 <= nach < len(positionen) and nach != von:
            positionen.insert(nach, positionen.pop(von))
            self.zeigen()

    def schieben(self, schritt):
        i = self.index()
        if i is not None:
            self.auswahl()
            self.verschieben(i, i + schritt)

    def ziehen_beginnen(self, ereignis):
        zeile = self.tab.identify_row(ereignis.y)
        self.gezogen = int(zeile) if zeile else None

    def ziehen(self, ereignis):
        zeile = self.tab.identify_row(ereignis.y)
        if self.gezogen is None or not zeile or int(zeile) == self.gezogen:
            return
        self.tab.selection_set(str(self.gezogen))
        self.auswahl()
        self.tab.config(cursor="sb_v_double_arrow")
        self.verschieben(self.gezogen, int(zeile))
        self.gezogen = int(zeile)

    def ziehen_beenden(self, _=None):
        self.gezogen = None
        self.tab.config(cursor="")

    def eingabe(self):
        p = {s: v.get().strip() for s, v in self.p.items()}
        p["text"] = "\n".join(z.rstrip() for z in p["text"].splitlines())
        if not p["text"]:
            raise kern.Fehler("Bitte eine Beschreibung eingeben.")
        kern.zahl(p["menge"])
        kern.zahl(p["preis"])
        if not p["arbeit"]:
            del p["arbeit"]
        return p

    def hinzu(self):
        p = self.eingabe()
        if not self.waehrung_uebernehmen(andere=len(self.r["positionen"])):
            return
        self.r["positionen"].append(p)
        self.leeren()
        self.zeigen()

    def aendern(self):
        i = self.index()
        if i is not None:
            p = self.eingabe()
            if not self.waehrung_uebernehmen(andere=len(self.r["positionen"]) - 1):
                return
            self.r["positionen"][i] = p
            self.leeren()
            self.zeigen()

    def entfernen(self):
        if self.index() is not None:
            del self.r["positionen"][self.index()]
            self.leeren()
            self.zeigen()

    def speichern(self, schliessen=True):
        # Eingetippte, noch nicht übernommene Position nicht stillschweigend verlieren
        if self.geaendert():
            raise kern.Fehler("Die Änderung an der gewählten Position ist noch nicht gespeichert "
                              "(„Änderung speichern“).")
        if self.index() is None and self.p["text"].get().strip():
            raise kern.Fehler("Die eingegebene Position ist noch nicht übernommen "
                              "(„Als neue Position“).")
        if self.kunde.wert_id is None:
            raise kern.Fehler("Bitte einen Kunden aus der Liste wählen.")
        self.r["kunde_id"] = self.kunde.wert_id
        for s, v in self.v.items():
            if not (s == "faellig" and not self.angebot and self.ziel.get() == OHNE_ZIEL):
                kern.datum(v.get())
            self.r[s] = v.get().strip()
        self.r.update(self.texte())
        sp = self.app.speicher
        self.r["id"] = (sp.angebot_speichern if self.angebot else sp.rechnung_speichern)(self.r)
        self.stand_merken()
        self.app.laden()
        if schliessen:
            self.destroy()

    def abschliessen(self):
        self.speichern(schliessen=False)
        erstellen = self.app.angebot_erstellen if self.angebot else self.app.festschreiben
        if erstellen(self.r["id"], self):
            self.destroy()
