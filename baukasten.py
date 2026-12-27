"""Vorschau, auf der sich die Bausteine einer Vorlage mit Maus und Tastatur anordnen lassen."""
import kern
from vorschau import RAND, Vorschau

GRIFF = 8  # Pixel am rechten und unteren Rand, an denen man die Größe zieht
FARBE, GEWAEHLT, HILFSLINIE = "#7a9cc6", "#e8710a", "#e0007a"
ZEIGER = {"lage": "fleur", "breite": "sb_h_double_arrow", "hoehe": "sb_v_double_arrow",
          "ecke": "size_nw_se"}


class Baukasten(Vorschau):
    """erzeugen() liefert die PDF und setzt dabei anordnung, hoehen und inhalte.
    geaendert() wird nach jeder Änderung an einem Baustein aufgerufen."""

    def __init__(self, eltern, erzeugen, bei_wahl, geaendert, **optionen):
        super().__init__(eltern, erzeugen, **optionen)
        self.bei_wahl, self.geaendert = bei_wahl, geaendert
        self.anordnung, self.hoehen, self.inhalte = [], {}, {}
        self.gewaehlt, self.zug = None, None
        self.linien = ([], [])  # Hilfslinien: senkrechte x und waagerechte y in Millimetern
        for ereignis, befehl in (("<ButtonPress-1>", self.greifen), ("<B1-Motion>", self.ziehen),
                                 ("<ButtonRelease-1>", self.loslassen), ("<Motion>", self.zeiger)):
            self.flaeche.bind(ereignis, befehl)
        for taste, dx, dy in (("Left", -1, 0), ("Right", 1, 0), ("Up", 0, -1), ("Down", 0, 1)):
            self.flaeche.bind(f"<{taste}>", lambda _, x=dx, y=dy: self.schieben(x, y))
            self.flaeche.bind(f"<Shift-{taste}>", lambda _, x=dx, y=dy: self.groesse(x, y))

    @property
    def mm(self):
        """Pixel je Millimeter."""
        return self.breite / 210

    def punkt(self, ereignis):
        return ((self.flaeche.canvasx(ereignis.x) - RAND) / self.mm,
                (self.flaeche.canvasy(ereignis.y) - RAND) / self.mm)

    def hoehe(self, i):
        return self.hoehen.get(i, self.anordnung[i].get("h", 6))

    def kasten(self, i):
        """(links, oben, rechts, unten) eines Bausteins in Millimetern."""
        b = self.anordnung[i]
        if b["typ"] == "positionen":
            return 0, b["y"] - 2, 210, b["y"] + 2
        return b["x"], b["y"], b["x"] + b["b"], b["y"] + max(self.hoehe(i), 4)

    def treffer(self, x, y):
        """(Nummer, „lage“, „breite“, „hoehe“ oder „ecke“) des obersten Bausteins unter dem Punkt."""
        nah = GRIFF / self.mm
        reihenfolge = list(reversed(range(len(self.anordnung))))
        if self.gewaehlt is not None:  # der gewählte Kasten geht vor, auch wenn er verdeckt ist
            reihenfolge.insert(0, self.gewaehlt)
        for i in reihenfolge:
            links, oben, rechts, unten = self.kasten(i)
            if not (links <= x <= rechts and oben <= y <= unten):
                continue
            if self.anordnung[i]["typ"] == "positionen":
                return i, "lage"
            # Bei sehr kleinen Kästen bleibt die obere linke Hälfte zum Verschieben
            am_rand = x >= rechts - min(nah, (rechts - links) / 2)
            am_boden = y >= unten - min(nah, (unten - oben) / 2)
            return i, "ecke" if am_rand and am_boden else "breite" if am_rand else (
                "hoehe" if am_boden else "lage")
        return None, None

    def zeichnen(self):
        super().zeichnen()
        self.rahmen_zeichnen()

    def rahmen_zeichnen(self):
        self.flaeche.delete("baustein", "hilfslinie")
        for i, b in enumerate(self.anordnung):
            links, oben, rechts, unten = (RAND + w * self.mm for w in self.kasten(i))
            farbe, dicke = (GEWAEHLT, 2) if i == self.gewaehlt else (FARBE, 1)
            if b["typ"] == "positionen":
                mitte = (oben + unten) / 2
                self.flaeche.create_line(links, mitte, rechts, mitte, fill=farbe, width=dicke,
                                         dash=(6, 3), tags="baustein")
                self.flaeche.create_text(rechts - 4, mitte - 2, anchor="se", fill=farbe,
                                         text="ab hier: Einleitung und Positionen", tags="baustein")
                continue
            self.flaeche.create_rectangle(links, oben, rechts, unten, outline=farbe, width=dicke,
                                          tags="baustein")
            if i == self.gewaehlt:  # Griffe: rechts, unten, Ecke
                for x, y in ((rechts, (oben + unten) / 2), ((links + rechts) / 2, unten), (rechts, unten)):
                    self.flaeche.create_rectangle(x - 4, y - 4, x + 4, y + 4, fill=farbe, outline="",
                                                  tags="baustein")
        senkrecht, waagerecht = self.linien
        for x in senkrecht:
            px = RAND + x * self.mm
            self.flaeche.create_line(px, RAND, px, RAND + 297 * self.mm, fill=HILFSLINIE,
                                     tags="hilfslinie")
        for y in waagerecht:
            py = RAND + y * self.mm
            self.flaeche.create_line(RAND, py, RAND + 210 * self.mm, py, fill=HILFSLINIE,
                                     tags="hilfslinie")

    def waehlen(self, i):
        self.gewaehlt, self.linien = i, ([], [])
        self.rahmen_zeichnen()
        self.bei_wahl(i)

    def greifen(self, ereignis):
        self.flaeche.focus_set()
        x, y = self.punkt(ereignis)
        i, art = self.treffer(x, y)
        self.waehlen(i)
        if i is None:
            return
        b = self.anordnung[i]
        self.zug = (art, x - b.get("x", 0), y - b["y"], dict(b))
        if b["typ"] != "positionen":  # schon beim Greifen zeigen, womit er bündig ist
            probe = [dict(a) for a in self.anordnung]
            self.linien = kern.baustein_setzen(probe, i, b["x"], b["y"], False, self.hoehen)
            self.rahmen_zeichnen()

    def hoehe_setzen(self, i, wert):
        b = self.anordnung[i]
        # Beim Logo bestimmt der Kasten die Größe, sonst begrenzt der Inhalt nach unten
        minimum = 5 if b["typ"] == "logo" else self.inhalte.get(i, 4)
        linien = kern.baustein_hoehe(self.anordnung, i, wert, self.hoehen, minimum)
        self.hoehen[i] = b["h"]
        return linien

    def ziehen(self, ereignis):
        if self.zug is None or self.gewaehlt is None:
            return
        art, dx, dy, _ = self.zug
        x, y = self.punkt(ereignis)
        i = self.gewaehlt
        b = self.anordnung[i]
        if art == "lage":
            self.linien = kern.baustein_setzen(self.anordnung, i, x - dx, y - dy, hoehen=self.hoehen)
        else:
            senkrecht, waagerecht = [], []
            if art in ("breite", "ecke"):
                senkrecht = kern.baustein_breite(self.anordnung, i, x - b["x"])[0]
            if art in ("hoehe", "ecke"):
                waagerecht = self.hoehe_setzen(i, y - b["y"])[1]
            self.linien = senkrecht, waagerecht
        self.rahmen_zeichnen()

    def loslassen(self, _=None):
        veraendert = (self.zug is not None and self.gewaehlt is not None
                      and self.anordnung[self.gewaehlt] != self.zug[3])
        self.zug, self.linien = None, ([], [])
        self.rahmen_zeichnen()
        if veraendert:
            self.uebernehmen()

    def uebernehmen(self):
        self.geaendert()
        self.bei_wahl(self.gewaehlt)  # Zahlenfelder nachführen
        self.aktualisieren()

    def zeiger(self, ereignis):
        self.flaeche.config(cursor=ZEIGER.get(self.treffer(*self.punkt(ereignis))[1], ""))

    def schieben(self, dx, dy):
        """Pfeiltasten: Feinarbeit in Millimeterschritten, ohne Einrasten."""
        if self.gewaehlt is None:
            return
        b = self.anordnung[self.gewaehlt]
        self.linien = kern.baustein_setzen(self.anordnung, self.gewaehlt, b.get("x", 0) + dx,
                                           b["y"] + dy, False, self.hoehen)
        self.rahmen_zeichnen()
        self.uebernehmen()

    def groesse(self, dx, dy):
        """Umschalt + Pfeiltasten: Breite und Höhe in Millimeterschritten."""
        i = self.gewaehlt
        if i is None or self.anordnung[i]["typ"] == "positionen":
            return
        b = self.anordnung[i]
        if dx:
            b["b"] = min(max(b["b"] + dx, 15), 210 - b["x"])
        if dy:
            minimum = 5 if b["typ"] == "logo" else self.inhalte.get(i, 4)
            b["h"] = self.hoehen[i] = round(max(self.hoehe(i) + dy, minimum), 1)
        self.rahmen_zeichnen()
        self.uebernehmen()
