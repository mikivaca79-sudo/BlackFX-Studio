@echo off
cd /d "%~dp0"
echo Compilando BlackFX Studio 4.1 para Windows...
python -m pip install --upgrade "pyinstaller==6.22.3"
if errorlevel 1 goto fail
python -m unittest discover -s tests -v
if errorlevel 1 goto fail
python -m PyInstaller --noconfirm --clean --onefile --windowed --name BlackFXStudio --version-file version_info.txt main.py
if errorlevel 1 goto fail
echo.
echo Ejecutable generado: "%CD%\dist\BlackFXStudio.exe"
echo Usa BlackFXStudio_Setup.exe para iniciar la instalación completa.
pause
exit /b 0
:fail
echo Error de compilacion. Copia los mensajes de arriba.
pause
exit /b 1
