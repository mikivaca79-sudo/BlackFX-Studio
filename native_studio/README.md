# BlackFX Studio 5.0 Native — preview independiente
**Esta es la primera edición del motor DSP propio**, con reproductor y exportador
de WAV PCM. No es todavía el sustituto global de la edición 4.1 Direct.
Instala y ejecuta en Windows 10 x64 (objetivo: build 18362+) y Windows 11 x64.
Esta edición no requiere Equalizer APO, VB-CABLE, Python instalado, Internet
para funcionar, permisos administrativos, un controlador nuevo ni una
modificación de la política de audio protegido.

## Uso
1. Descarga `BlackFXNative_Setup.exe` de la release experimental
   [v5.0.0-native-preview](https://github.com/mikivaca79-sudo/BlackFX-Studio/releases/tag/v5.0.0-native-preview).
2. Abre BlackFX Native. Selecciona un WAV PCM propio mono/estéreo (8/16/24/32 bits,
   8–192 kHz). Pulsa Reproducir para escucharlo por la salida multimedia
   predeterminada de Windows. El nivel inicial es 70%; revisa el volumen de
   Windows antes de reproducir.
3. Ajusta frecuencias, Q, ganancia, graves, claridad, preamp, estéreo,
   compresor y techo de limitación. El monitor muestra picos del DSP,
   no medidores de la mezcla de todo Windows.
4. A/B compara la cadena con la señal seca manteniendo master y limitador
   de seguridad (no constituye un bypass bit a bit a niveles altos).
5. Exporta un WAV PCM 24-bit a un nombre de archivo nuevo. Se conserva la
   frecuencia, canales y duración, compensando los 3 ms de retardo del DSP.
   El archivo original nunca se sobrescribe. El master forma parte de la
   exportación. Se escribe un archivo temporal en el directorio de salida y
   se publica por enlace de archivo exclusivo (NTFS u otro sistema compatible
   con hard links); si no se admite, el trabajo falla sin sobrescribir archivos.
   No se preservan metadatos auxiliares WAV (etiquetas, marcadores, etc.).
6. Si cambias el dispositivo de salida durante una reproducción y WASAPI lo
   invalida, detén/reproduce de nuevo. BlackFX no cambia la salida del sistema.

## Arquitectura
`native/blackfx.cpp`: motor original C++17, biblioteca de C ABI 1, con
biquads double, transición de 25 ms entre bancos de filtros, compresor
peak-envelope enlazado, limitador de picos de muestras con 3 ms de
anticipación, margen de ganancia estimado y monitorización por bloque.
`native/wasapi.cpp`: WASAPI shared/event driven de Windows; usa únicamente
render del archivo seleccionado, con conversión de formato del sistema.
`native_api.py`: enlaza el binario nativo local (no busca DLL en PATH).
`player.py`: un hilo posee el motor y WASAPI; las actualizaciones de controles
se intercambian por una cola de último valor. La interfaz Tk no procesa audio.
`wave_io.py`: lectura en bloques, validación RIFF, exportación PCM24 con
TPDF de un LSB (silencio digital conservado), cancelación y protección de salida.

Sin capturas de micrófono, sin loopback de altavoces, sin telemetría,
sin red, sin servicios, sin cambios en Registry de audio, sin drivers.
La instalación per-user usa un ejecutable Windows con runtime de aplicación
incluido. Tk/Python están empaquetados para la interfaz, no son dependencias
que el usuario tenga que instalar; el DSP no depende de ellos.
El EXE aún no tiene firma Authenticode. No desactives protecciones para
ejecutarlo. Los perfiles nativos están separados de 4.1:
%LOCALAPPDATA%\BlackFX Studio Native.

## Alcance de la validación
- Pruebas nativas: identidad con retardo, respuesta de +6 dB, margen,
  estéreo/mono, compresor, limitador, sanitización, invariancia por bloque,
  cambios rápidos en cinco frecuencias y rendimiento.
- Pruebas Python: ABI y curva, WAV con cuatro anchos PCM, exportación y
  compensación de latencia, cancelación, no sobrescritura, archivos
  truncados, perfiles e interfaz.
- WASAPI se abre solo cuando el usuario lo pide. CI intenta abrir/cerrar una
  sesión sin emitir sonido si hay endpoint; puede carecer de audio hardware.
  La reproducción audible y los cambios de salida necesitan ensayo en
  Windows físico. No medimos latencia total del dispositivo: el DSP tiene
  3 ms internos, a los que se suman el motor Windows y su búfer.
- El limitador limita muestras en el DSP, no es un true-peak oversampling ni
  garantiza que la conversión posterior no cree picos intersample. El
  margen es una estimación; no promete certificación broadcast.
- La edición 5.0 no procesa YouTube/Spotify/juegos de otras aplicaciones
  ni aparece como un nuevo dispositivo Windows. Véase INVESTIGACION.md
  para la ruta profesional a un controlador propio firmado.
- Si tienes Equalizer APO activo de la edición 4.1, puede actuar después de
  BlackFX Native sobre los altavoces: para evaluar el DSP aislado, desactiva
  los otros efectos usando sus propios controles. No los desinstalamos
  automáticamente.

## Compilar desde el código
En Windows necesitas Visual Studio con Desktop C++, CMake y Python 3.12
solo para construir la aplicación. CMake genera la DLL con CRT estático.
```
cmake -S native -B build/native -A x64
cmake --build build/native --config Release
ctest --test-dir build/native -C Release --output-on-failure
python -m unittest discover -s tests -v
python -m pip install pyinstaller==6.22.3
python -m PyInstaller --noconfirm --clean --onefile --windowed --name BlackFXNative --add-binary "build/native/Release/blackfx_engine.dll;." main.py
```
Compila `installer.iss` con Inno Setup 6. En Linux se puede compilar
`g++ -std=c++17 -O3 -fPIC -shared native/blackfx.cpp native/wasapi.cpp -o build/libblackfx_engine.so`
y ejecutar pruebas y exportación; WASAPI solo está disponible en Windows.
El workflow nativo de GitHub ejecuta compilación, pruebas, smoke test
del EXE empaquetado, compilación de instalador y SHA-256 de artefactos.
