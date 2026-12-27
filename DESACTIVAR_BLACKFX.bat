@echo off
cd /d "%~dp0"
echo Cierra primero todas las ventanas de BlackFX Direct.
if exist "BlackFXStudio.exe" (
 BlackFXStudio.exe --off
) else if exist "dist\BlackFXStudio.exe" (
 dist\BlackFXStudio.exe --off
) else (
 python main.py --off
)
if errorlevel 1 (
 echo No se pudo desactivar. Revisa el registro o ejecuta con permisos adecuados.
) else (
 echo Se desactivo solo el efecto de BlackFX, no el audio de Windows.
)
pause
