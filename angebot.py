"""Angebote: als PDF festschreiben und in eine Rechnung übernehmen.

Ein Angebot ist keine Rechnung, deshalb entsteht hier keine E-Rechnung (XML)."""
import hashlib
import json
from datetime import date

import kern
from pdf import baue_pdf

# Mehr braucht ein Angebot nicht; die übrigen Pflichtangaben gelten erst für die Rechnung
PFLICHT = ("name", "strasse", "plz", "ort")


def pruefe(angebot, firma, kunde):
    fehlt = [f"Firma: {t.rstrip(' *')}" for k, t in kern.FIRMA_FELDER
             if k in PFLICHT and not firma.get(k, "").strip()]
    fehlt += [f"Kunde: {t.rstrip(' *')}" for k, t in kern.KUNDE_FELDER
              if k in PFLICHT and not kunde.get(k, "").strip()]
    if not angebot["positionen"]:
        fehlt.append("Mindestens eine Position")
    fehlt += [f"Position {i}: Beschreibung" for i, p in enumerate(angebot["positionen"], 1)
              if not p["text"].strip()]
    if fehlt:
        raise kern.Fehler("Bitte ergänzen oder korrigieren:\n• " + "\n• ".join(fehlt))
    kern.datum(angebot["datum"])
    kern.datum(angebot["faellig"])  # „gültig bis“


def erstellen(speicher, aid):
    """Vergibt die Angebotsnummer und legt das PDF unveränderlich im Archiv ab."""
    a = speicher.angebot(aid)
    if a["nummer"]:
        raise kern.Fehler("Dieses Angebot wurde bereits erstellt.")
    firma, vorlage = speicher.absender_und_vorlage(a)
    firma = {**{k: "" for k, _ in kern.FIRMA_FELDER}, **firma}
    kunde = speicher.kunde(a["kunde_id"])
    pruefe(a, firma, kunde)
    a["kleinunternehmer"] = firma.get("kleinunternehmer", False)
    a["nummer"] = speicher.naechste_angebotsnummer(kern.datum(a["datum"]).year)
    inhalt = baue_pdf(a, firma, kunde, vorlage)

    speicher.pruefe_ordner(a)
    ordner = speicher.ordner_von(a)
    if (ordner / "sha256.txt").exists():
        raise kern.Fehler(f"Dieses Angebot gibt es im Archiv bereits:\n{ordner}")
    ordner.mkdir(parents=True, exist_ok=True)
    name = f"{a['nummer']}_Angebot.pdf"
    (ordner / name).write_bytes(inhalt)
    (ordner / name).chmod(0o444)
    (ordner / "sha256.txt").write_text(f"{hashlib.sha256(inhalt).hexdigest()}  {name}\n", encoding="utf-8")

    a.update(firma=firma, kunde=kunde, vorlage={k: v for k, v in vorlage.items() if k != "id"})
    daten = json.dumps({x: y for x, y in a.items() if x not in ("id", "nummer")})
    with speicher.db:
        speicher.protokollieren("Angebot erstellt", "Angebot", a["nummer"])
        speicher.db.execute("UPDATE angebote SET nummer=?, j=? WHERE id=?", (a["nummer"], daten, aid))
    return a["nummer"]


def datei(speicher, nummer):
    return speicher.angebote_ordner / nummer / f"{nummer}_Angebot.pdf"


def rechnung_aus(angebot):
    """Rechnungsentwurf mit den Positionen des Angebots."""
    r = kern.neue_rechnung(angebot["kunde_id"])
    r["betreff"] = angebot.get("betreff", "")
    r["vorlage_id"] = angebot.get("vorlage_id")
    r["positionen"] = [dict(p) for p in angebot["positionen"]]
    if "waehrung" in angebot:
        r["waehrung"] = angebot["waehrung"]
    if "lohnhinweis" in angebot:
        r["lohnhinweis"] = angebot["lohnhinweis"]
    r["angebot"] = {"nummer": angebot["nummer"], "datum": angebot["datum"]}
    return r


def aktionen(angebot):
    """Was mit diesem Angebot gerade möglich ist."""
    return {"oeffnen", "duplizieren"} | ({"umwandeln", "pdf"} if angebot["nummer"] else {"loeschen"})


def status(angebot, rechnungen, heute=None):
    if not angebot["nummer"]:
        return "Entwurf"
    stornierte = kern.stornierte_nummern(rechnungen)
    dazu = [r for r in reversed(rechnungen) if (r.get("angebot") or {}).get("nummer") == angebot["nummer"]
            and not r.get("test") and r["nummer"] not in stornierte]
    if dazu:
        nummern = [r["nummer"] for r in dazu if r["nummer"]]
        return "Rechnung " + ", ".join(nummern) if nummern else "Rechnung im Entwurf"
    return "abgelaufen" if kern.datum(angebot["faellig"]) < (heute or date.today()) else "offen"
