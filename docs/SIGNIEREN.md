# Windows-Signatur (Stand Dezember 2026)

Ohne Signatur warnt SmartScreen; Smart App Control kann die .exe ganz blockieren.
Eine Signatur nennt den Herausgeber. **Kein Zertifikat beseitigt die Warnung sofort**:
SmartScreen baut den Ruf erst über Downloads auf. EV-Zertifikate bringen keinen Sofortbonus mehr.

| Weg | Kosten | Voraussetzungen |
|---|---|---|
| SignPath Foundation | kostenlos | öffentliches Repo, OSI-Lizenz (Apache-2.0 passt), automatisierter Build, Antrag und Annahme; Herausgeber ist „SignPath Foundation“ |
| Certum Open Source Code Signing | ab ca. 69 € (Variante prüfen), 1 Jahr | Identitätsprüfung, Schlüssel auf Karte oder in der Cloud |
| Azure Artifact Signing | ca. 9,99 USD/Monat | in der EU nur für Organisationen, kostenpflichtiges Azure-Abo |
| OV-Zertifikat (Sectigo, DigiCert …) | ca. 150–300 USD/Jahr | Identitätsprüfung |
| Microsoft Store (MSIX) | Signatur durch Microsoft | Programm als MSIX verpacken, Store-Prüfung; vermeidet SmartScreen-Warnungen |

## Signieren mit eigenem Zertifikat
`signtool` kommt mit dem Windows SDK.

```powershell
signtool sign /a /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 dist\E-Rechnung.exe
```

```powershell
signtool verify /pa /v dist\E-Rechnung.exe
```

Immer mit Zeitstempel signieren, sonst wird die Signatur mit dem Zertifikat ungültig.
Erst signieren, dann die Prüfsumme bilden und hochladen.

Quellen: https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/code-signing-options ,
https://signpath.org/terms , https://shop.certum.eu/code-signing.html
