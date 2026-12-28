"""Prüft das Programm samt Paketen mit Testdaten: app --selbsttest <Ordner>"""
import copy
import tempfile
import traceback
from pathlib import Path
from tkinter import messagebox

from PIL import Image, ImageDraw

import erechnung
import fensterlage
import kern
import pdf
import pruefung
import vorlagen

# Gültig nach Schema, aber unvollständig
UBL_MINIMAL = (
    '<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"'
    ' xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"'
    ' xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2">'
    '<cbc:ID>1</cbc:ID><cbc:IssueDate>2026-01-01</cbc:IssueDate>'
    '<cac:AccountingSupplierParty/><cac:AccountingCustomerParty/>'
    '<cac:LegalMonetaryTotal><cbc:PayableAmount currencyID="EUR">1</cbc:PayableAmount>'
    '</cac:LegalMonetaryTotal><cac:InvoiceLine><cbc:ID>1</cbc:ID>'
    '<cbc:LineExtensionAmount currencyID="EUR">1</cbc:LineExtensionAmount><cac:Item/>'
    '</cac:InvoiceLine></Invoice>')


def lauf(ziel):
    ziel = Path(ziel)
    ziel.mkdir(parents=True, exist_ok=True)
    bericht = ziel / "selbsttest.txt"
    try:
        sp = kern.Speicher(tempfile.mkdtemp())
        firma = {**vorlagen.MUSTERFIRMA, "kleinunternehmer": False}
        sp.firma_speichern(firma)
        bild = Image.new("RGB", (480, 140), "#0b6e4f")
        ImageDraw.Draw(bild).ellipse((30, 25, 120, 115), fill="white")
        bild.save(ziel / "logo.png")
        v = {**copy.deepcopy(kern.VORLAGE_STANDARD), "name": "Test", "standard": True,
             "farbe": "#0b6e4f", "schrift": "Calibri", "tabellenstil": "gestreift",
             "logo": pdf.lade_logo(ziel / "logo.png"), "einleitung": "Guten Tag,\nwir berechnen:",
             "schlusstext": "Vielen Dank, {kunde}!",
             "fusszeile": ["Ihre Firma GmbH\nMusterstraße 1", "HRB 1234\nGeschäftsführung: M. Muster", ""]}
        sp.vorlage_speichern(v)
        r = kern.neue_rechnung(sp.kunde_speichern(dict(vorlagen.MUSTERKUNDE)))
        r["positionen"] = [{"text": "Beratung E-Rechnung", "menge": "4", "preis": "95,00",
                            "satz": "19", "einheit": "Stunde"},
                           {"text": "Handbuch", "menge": "2", "preis": "24,90",
                            "satz": "7", "einheit": "Stück"}]
        nr, hinweise = erechnung.festschreiben(sp, sp.rechnung_speichern(r))
        for datei in (sp.archiv / nr).glob(f"{nr}_*"):
            (ziel / datei.name.replace(nr, "beispiel")).write_bytes(datei.read_bytes())

        # Dateiprüfung: eigene Ausgabe besteht, und die UBL-Schemas und -Regeln sind vorhanden
        for name in ("beispiel_XRechnung.xml", "beispiel_ZUGFeRD.pdf"):
            assert pruefung.pruefe_datei(ziel / name)["status"] == "ok", name
        (ziel / "ubl.xml").write_text(UBL_MINIMAL, encoding="utf-8")
        ubl = pruefung.pruefe_datei(ziel / "ubl.xml")
        assert "BR-" in " ".join(ubl["fehler"]), ubl  # Schema besteht, Regeln melden Lücken

        # Oberfläche einmal aufbauen, inklusive Vorlagen- und Rechnungsdialog
        import app
        app.beim_start_oeffnen = lambda _: sp  # nie die echten Daten anfassen
        fensterlage.DATEI = ziel / "fenster.json"
        messagebox.showinfo = lambda *a, **k: None
        fenster = app.App()
        d = vorlagen.VorlageDialog(fenster, sp.vorlage())
        d.update()
        d.speichern()
        entwurf = app.RechnungDialog(fenster, kern.neue_rechnung())
        entwurf.vorschau.rendern()
        assert entwurf.vorschau.seiten, "Vorschau leer"
        # Selbst gewählte Fenstergröße und -position gelten beim nächsten Öffnen wieder
        entwurf.update()
        entwurf.geometry("900x600+60+40")
        entwurf.update()
        entwurf.destroy()
        entwurf = app.RechnungDialog(fenster, kern.neue_rechnung())
        entwurf.update()
        assert entwurf.geometry() == "900x600+60+40", entwurf.geometry()
        # Auch in einem niedrigen Fenster bleiben die Speichern-Knöpfe sichtbar
        knoepfe = entwurf.speicherknoepfe
        unterkante = knoepfe.winfo_rooty() + knoepfe.winfo_height() - entwurf.winfo_rooty()
        assert knoepfe.winfo_height() > 20 and unterkante <= entwurf.winfo_height(), unterkante
        entwurf.destroy()
        fenster.update()
        fenster.destroy()
        bericht.write_text(f"OK {nr} Hinweise={hinweise} Daten={kern.DATEN}\n", encoding="utf-8")
    except Exception:
        bericht.write_text(traceback.format_exc(), encoding="utf-8")
