"""Führt die übersetzten Schematron-Stylesheets (regeln/) mit reinem Python aus.

Bewusst kein XSLT-Prozessor wie Saxon: dessen unsignierte DLL blockiert Smart App Control. Unterstützt
ist nur der Teil von XSLT, den diese Regelwerke verwenden; XPath wertet elementpath aus. Nach einem
Update der Regelwerke muss der Vergleich mit Saxon (test_regelwerk.py) bestehen."""
import re
from pathlib import Path
import elementpath
from elementpath import XPathContext
from elementpath.xpath31 import XPath31Parser
from lxml import etree

X = "{http://www.w3.org/1999/XSL/Transform}"
S = "{http://purl.oclc.org/dsdl/svrl}"
XS = "http://www.w3.org/2001/XMLSchema"
SICHER = dict(resolve_entities=False, no_network=True, load_dtd=False)


def teile(muster):
    """Zerlegt ein match-Muster an den äußeren „|“."""
    tief, start, zitat = 0, 0, ""
    for i, c in enumerate(muster):
        if zitat:
            zitat = "" if c == zitat else zitat
        elif c in "'\"":
            zitat = c
        elif c in "([":
            tief += 1
        elif c in ")]":
            tief -= 1
        elif c == "|" and not tief:
            yield muster[start:i].strip()
            start = i + 1
    yield muster[start:].strip()


class Regelwerk:
    def __init__(self, datei):
        self.datei = Path(datei)
        wurzel = etree.parse(str(self.datei)).getroot()
        self.ns = {k: v for e in wurzel.iter(etree.Element) for k, v in e.nsmap.items() if k}
        self.ns.setdefault("xs", XS)
        # eigene Unterklasse: die Funktionen eines Regelwerks dürfen denen anderer nicht in die Quere kommen
        parser = type("Parser", (XPath31Parser,), {"symbol_table": dict(XPath31Parser.symbol_table)})
        self.parser = parser(namespaces=self.ns, base_uri=self.datei.parent.as_uri() + "/")
        self.tokens = {}
        self.globale = {}
        self.vorlagen, self.benannt = [], {}
        for e in wurzel:
            if e.tag in (X + "variable", X + "param"):
                self.globale[e.get("name")] = e
            elif e.tag == X + "template":
                if e.get("name"):
                    self.benannt[e.get("name")] = e
                if e.get("match"):
                    self.vorlagen.append(e)
            elif e.tag == X + "function":
                self.funktion(e)
        self.dokumente = {}
        for f in self.datei.parent.glob("*codedb.xml"):
            self.dokumente[f.as_uri()] = elementpath.get_node_tree(etree.parse(str(f)), uri=f.as_uri())

    def funktion(self, e):
        praefix, name = e.get("name").split(":")
        params = [p for p in e if p.tag == X + "param"]
        rumpf = [k for k in e if k.tag != X + "param"]

        def aufruf(*werte):
            lokal = {p.get("name"): self.typ(w, p.get("as")) for p, w in zip(params, werte)}
            return self.typ(self.folge(rumpf, self.baum, Bereich(self, lokal)), e.get("as"))

        self.parser.external_function(aufruf, name=name, prefix=praefix)

    def token(self, ausdruck):
        t = self.tokens.get(ausdruck)
        if t is None:
            text = ausdruck.replace("current()", "$xslt_current").replace("document(", "doc(")
            # elementpath wertet mehrere Variablen je „for“ falsch aus: verschachtelt schreiben
            text = re.sub(r"\bfor\s+\$.*?\breturn\b", lambda m: re.sub(
                r",\s*(?=\$[\w.\-]+\s+in\b)", " return for ", m.group(0)), text, flags=re.S)
            t = self.tokens[ausdruck] = self.parser.parse(text)
        return t

    def xpath(self, ausdruck, knoten, bereich):
        token = self.token(ausdruck)
        werte = Werte(bereich, knoten)
        kontext = XPathContext(root=self.baum, item=knoten, variables=werte.sammle(ausdruck),
                               documents=self.dokumente)
        return list(token.select(kontext))

    def typ(self, wert, als):
        if not als:
            return wert
        m = re.fullmatch(r"xs:(\w+)[?*+]?", als)
        if not m or m.group(1) in ("anyAtomicType",):
            return wert
        liste = wert if isinstance(wert, list) else [wert]
        return [list(self.token(f"$v cast as xs:{m.group(1)}").select(
            XPathContext(root=self.baum, variables={"v": x})))[0] for x in liste]

    def wert(self, e, knoten, bereich):
        """Wert einer Variablen oder eines Parameters."""
        if e.get("select") is not None:
            ergebnis = self.xpath(e.get("select"), knoten, bereich)
        elif len(e) == 0:
            return e.text or ""
        else:
            ergebnis = self.folge(list(e), knoten, Bereich(self, {}, bereich))
        return self.typ(ergebnis, e.get("as"))

    def text(self, e, knoten, bereich):
        stuecke = [e.text or ""]
        for k in e:
            if k.tag == X + "value-of":
                trenner = k.get("separator", " ")
                stuecke.append(trenner.join(self.zeichen(v) for v in self.xpath(k.get("select"), knoten, bereich)))
            elif k.tag == X + "text":
                stuecke.append(k.text or "")
            elif isinstance(k.tag, str) and k.tag.startswith(X):
                raise NotImplementedError(k.tag)
            stuecke.append(k.tail or "")
        return " ".join("".join(stuecke).split())

    def zeichen(self, v):
        return list(self.token("string($v)").select(XPathContext(root=self.baum, variables={"v": v})))[0]

    def wahr(self, ausdruck, knoten, bereich):
        return self.token("boolean($xslt_r)").evaluate(XPathContext(
            root=self.baum, variables={"xslt_r": self.xpath(ausdruck, knoten, bereich)}))

    def folge(self, anweisungen, knoten, bereich):
        ergebnis = []
        for e in anweisungen:
            t = e.tag
            if not isinstance(t, str):
                continue
            if t in (X + "variable", X + "param"):
                if t == X + "param" and e.get("name") in bereich.werte:
                    continue
                bereich.definiere(e.get("name"), e, knoten)
            elif t == X + "if":
                if self.wahr(e.get("test"), knoten, bereich):
                    ergebnis += self.folge(list(e), knoten, Bereich(self, {}, bereich))
            elif t == X + "choose":
                for zweig in e:
                    if not isinstance(zweig.tag, str):
                        continue
                    if zweig.tag == X + "otherwise" or self.wahr(zweig.get("test"), knoten, bereich):
                        ergebnis += self.folge(list(zweig), knoten, Bereich(self, {}, bereich))
                        break
            elif t == X + "for-each":
                for x in self.xpath(e.get("select"), knoten, bereich):
                    ergebnis += self.folge(list(e), x, Bereich(self, {}, bereich))
            elif t == X + "sequence":
                ergebnis += self.xpath(e.get("select"), knoten, bereich)
            elif t == X + "value-of":
                ergebnis.append(" ".join(self.zeichen(v) for v in self.xpath(e.get("select"), knoten, bereich)))
            elif t == X + "apply-templates":
                if e.get("select") in ("/", "root()"):
                    self.durchlauf(e.get("mode"))
            elif t == X + "next-match":
                self.naechste(bereich.kette, knoten, self.mitgabe(e, knoten, bereich))
            elif t == X + "call-template":
                self.folge(list(self.benannt[e.get("name")]), knoten, Bereich(self, {}))
            elif t in (S + "failed-assert", S + "successful-report"):
                self.meldung(e, knoten, bereich)
            elif t in (X + "comment", X + "attribute", X + "text", S + "fired-rule",
                       S + "suppressed-rule", S + "active-pattern", S + "ns-prefix-in-attribute-values"):
                continue
            elif not t.startswith(X):  # Ergebniselemente wie svrl:schematron-output
                ergebnis += self.folge(list(e), knoten, Bereich(self, {}, bereich))
            else:
                raise NotImplementedError(t)
        return ergebnis

    def mitgabe(self, e, knoten, bereich):
        return {p.get("name"): self.wert(p, knoten, bereich) for p in e if p.tag == X + "with-param"}

    def meldung(self, e, knoten, bereich):
        feld = {"id": e.get("id"), "flag": e.get("flag") or e.get("role")}
        text = ""
        lokal = Bereich(self, {}, bereich)
        for k in e:
            if k.tag == X + "attribute" and k.get("name") in ("id", "flag", "role"):
                name = "flag" if k.get("name") == "role" else k.get("name")
                feld[name] = k.get("select") and self.zeichen(self.xpath(k.get("select"), knoten, lokal)[0]) \
                    or (k.text or "").strip()
            elif k.tag == S + "text":
                text = self.text(k, knoten, lokal)
        self.meldungen.append((e.tag[len(S):], feld["id"] or "", feld["flag"] or "", text))

    def naechste(self, kette, knoten, parameter):
        if kette:
            vorlage, rest = kette[0], kette[1:]
            bereich = Bereich(self, dict(parameter))
            bereich.kette = rest
            self.folge(list(vorlage), knoten, bereich)

    def durchlauf(self, modus):
        regeln = [v for v in self.vorlagen if modus in (v.get("mode") or "").split()
                  and float(v.get("priority", "0")) >= 0]
        treffer = {}  # Knoten -> [(Priorität, Reihenfolge, Vorlage)]
        for i, v in enumerate(regeln):
            for m in teile(v.get("match")):
                letzter = re.sub(r"\[.*", "", m.rsplit("/", 1)[-1]) if "[" not in m else ""
                if re.fullmatch(r"(\w+:)?[\w.\-]+", letzter) and letzter.split(":")[-1] not in self.namen:
                    continue
                pfad = m if m.startswith("/") else "//" + m
                for k in self.xpath(pfad, self.baum, Bereich(self, {})):
                    treffer.setdefault(schluessel(k), (k, []))[1].append(
                        (float(v.get("priority", "0.5")), i, v))
        for k, liste in treffer.values():
            kette = [v for _, _, v in sorted(liste, key=lambda x: (x[0], x[1]), reverse=True)]
            self.naechste(kette, k, {})

    def pruefe(self, xml):
        dokument = etree.ElementTree(etree.fromstring(xml, etree.XMLParser(**SICHER)))
        self.baum = elementpath.get_node_tree(dokument, namespaces=self.ns)
        self.namen = {etree.QName(e).localname for e in dokument.iter(etree.Element)}
        self.meldungen = []
        self.oberste = Bereich(self, {}, oben=True)
        start = [v for v in self.vorlagen if v.get("match") == "/" and not v.get("mode")]
        if start:  # ISO-Schematron
            self.folge(list(start[0]), self.baum, Bereich(self, {}))
        else:  # SchXslt
            name = next(n for n in self.benannt if n != "schxslt.validate")
            self.folge(list(self.benannt[name]), self.baum, Bereich(self, {}))
        return self.meldungen


def schluessel(k):
    return id(k)


class Bereich:
    """Sichtbare Variablen; ausgewertet erst bei Bedarf."""

    def __init__(self, rw, werte, eltern=None, oben=False):
        self.rw, self.werte, self.eltern = rw, dict(werte), eltern
        self.offen = {}
        self.kette = eltern.kette if eltern else []

    def definiere(self, name, element, knoten):
        self.offen[name] = (element, knoten)

    def finde(self, name):
        b = self
        while b:
            if name in b.werte:
                return True, b.werte[name]
            if name in b.offen:
                element, knoten = b.offen.pop(name)
                b.werte[name] = self.rw.wert(element, knoten, b)
                return True, b.werte[name]
            b = b.eltern
        g = self.rw.globale.get(name)
        if g is not None:
            oben = self.rw.oberste
            if name not in oben.werte:
                oben.werte[name] = self.rw.wert(g, self.rw.baum, oben)
            return True, oben.werte[name]
        return False, None


class Werte:
    def __init__(self, bereich, knoten):
        self.bereich, self.knoten = bereich, knoten

    def sammle(self, ausdruck):
        werte = {}
        for name in set(re.findall(r"\$([A-Za-z_][\w.\-]*(?::[A-Za-z_][\w.\-]*)?)", ausdruck)):
            gefunden, wert = self.bereich.finde(name)
            if gefunden:
                werte[name] = wert
        if "current()" in ausdruck:
            werte["xslt_current"] = self.knoten
        return werte
