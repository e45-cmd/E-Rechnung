@echo off
rem Baut dist\E-Rechnung.exe (in einem kurzen Temp-Pfad)
setlocal
set "QUELLE=%~dp0"
set "BAU=%TEMP%\erb"
if exist "%BAU%" rmdir /s /q "%BAU%"
mkdir "%BAU%\regeln"
mkdir "%BAU%\lizenzen"
copy "%QUELLE%LICENSE" "%BAU%" >nul
copy "%QUELLE%lizenzen\*" "%BAU%\lizenzen" >nul
copy "%QUELLE%*.py" "%BAU%" >nul
copy "%QUELLE%e-rechnung.spec" "%BAU%" >nul
copy "%QUELLE%requirements*.txt" "%BAU%" >nul
xcopy /e /q /y "%QUELLE%regeln" "%BAU%\regeln" >nul || exit /b 1
python -m venv "%BAU%\v" || exit /b 1
"%BAU%\v\Scripts\python.exe" -m pip install -q -r "%BAU%\requirements.txt" -r "%BAU%\requirements-bau.txt" || exit /b 1
pushd "%BAU%"
"%BAU%\v\Scripts\python.exe" -m PyInstaller --noconfirm --log-level WARN e-rechnung.spec || (popd & exit /b 1)
popd
if not exist "%QUELLE%dist" mkdir "%QUELLE%dist"
copy /y "%BAU%\dist\E-Rechnung.exe" "%QUELLE%dist" >nul || (echo Kopieren fehlgeschlagen. Ist E-Rechnung.exe noch geoeffnet? & exit /b 1)
echo Fertig: %QUELLE%dist\E-Rechnung.exe
