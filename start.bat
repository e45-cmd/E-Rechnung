@echo off
rem Pakete liegen in einem kurzen Pfad (Windows-Pfadlaengenlimit)
set "VENV=%LOCALAPPDATA%\er-venv"
cd /d "%~dp0"
rem Eingerichtet wird beim ersten Start und wenn sich requirements.txt geaendert hat
fc /b requirements.txt "%VENV%\installiert.txt" >nul 2>&1
if errorlevel 1 (
    echo Einrichtung, bitte warten ...
    if not exist "%VENV%\Scripts\python.exe" python -m venv "%VENV%" || goto fehler
    "%VENV%\Scripts\python.exe" -m pip install -q -r requirements.txt || goto fehler
    copy /y requirements.txt "%VENV%\installiert.txt" >nul
)
start "" "%VENV%\Scripts\pythonw.exe" app.py
exit /b 0

:fehler
echo Einrichtung fehlgeschlagen. Meldung siehe oben.
pause
exit /b 1
