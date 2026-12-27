@echo off
cd /d "%~dp0"
echo BlackFX Studio 4.0 Direct -- sin VB-CABLE
python main.py
if errorlevel 1 (
 echo Error de inicio. Revisa "%LOCALAPPDATA%\BlackFX Direct\blackfx-direct.log"
 pause
)
