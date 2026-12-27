@echo off
cd /d "%~dp0"
echo Compilando BlackFX Studio Direct para Windows...
python -m pip install --upgrade "pyinstaller==6.22.3"
if errorlevel 1 goto fail
python -m unittest discover -s tests -v
if errorlevel 1 goto fail
python -m PyInstaller --noconfirm --clean --onefile --windowed --name BlackFXDirect --version-file version_info.txt main.py
if errorlevel 1 goto fail
echo.
echo Ejecutable generado: "%CD%\dist\BlackFXDirect.exe"
echo El EXE necesita el motor Equalizer APO instalado por separado.
pause
exit /b 0
:fail
echo Error de compilacion. Copia los mensajes de arriba.
pause
exit /b 1
