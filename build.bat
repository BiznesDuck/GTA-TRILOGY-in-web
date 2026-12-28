@echo off
chcp 65001 >nul
echo === GTA Trilogy Launcher v2.1 — Build ===
cd /d "%~dp0"

python3.12 make_icon.py
if errorlevel 1 (
    python make_icon.py
)

python3.12 -m PyInstaller --noconfirm --clean --noconsole --onefile ^
    --name GTA_Trilogy_Launcher ^
    --icon assets\app_icon.ico ^
    --add-data "assets;assets" ^
    launcher.py

if errorlevel 1 (
    echo [BLAD] Kompilacja nie powiodla sie.
    pause
    exit /b 1
)

echo.
echo Gotowe! Plik: dist\GTA_Trilogy_Launcher.exe
echo Wszystkie linki, ustawienia i save'y sa zapisywane na stale w:
echo   %%APPDATA%%\GTA_Trilogy_Launcher\config.json
pause
