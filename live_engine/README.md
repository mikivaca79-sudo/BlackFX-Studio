# BlackFX Studio — integración global en tiempo real (desarrollo interno)

## Requisito del titular
BlackFX será un ecualizador del audio que ya se está reproduciendo desde
el navegador, reproductores, juegos y otras aplicaciones de Windows.
**La interfaz de producto no tendrá importación de WAV/MP3 ni exportación de
archivos como requisito para funcionar.** El reproductor 5.0 Native fue
solo un banco de pruebas del DSP; no es la aplicación global terminada.
La versión 4.1 Unified usa un motor externo y no es la arquitectura final.

## Ruta objetivo
Aplicaciones → BlackFX Audio (endpoint virtual propio) → loopback WASAPI
de ese endpoint aislado → DSP C++ original → WASAPI compartido → salida
física del sistema. Los cambios de parámetros se procesan durante la
reproducción. La ruta y el proceso serán automáticos una vez que exista
un dispositivo BlackFX realmente instalado y verificado.

En Windows 10 build 18362 (equipo objetivo) el loopback por endpoint está
disponible y puede señalizar eventos. El loopback de una salida física
es una copia de la mezcla, no intercepta el flujo original. Reinyectarlo
al mismo dispositivo puede causar duplicación/realimentación. El loopback
por proceso disponible desde build 20348 tampoco sustituye el original y
no es compatible con el equipo objetivo. No lo usaremos como atajo.

## Código de transporte desarrollado
- `live_wasapi.cpp`: abre una captura LOOPBACK únicamente de un endpoint
  render activo con identidad PnP prevista de BlackFX, y una sesión
  compartida en otro endpoint render candidato a salida física. La ruta
  se rechaza si son iguales, si no se obtiene identidad PnP o si el
  formato inicial no es 48 kHz estéreo float32.
- Los identificadores de contrato de la adaptación de referencia, **aún
  no instalable ni validada**, son hardware ID `ROOT\BLACKFX_AUDIO` y servicio
  `BlackFXAudio`. Se comprueba la cadena de padres PnP y no únicamente el
  nombre mostrado. La salida física candidata se comprueba mediante
  coincidencia conservadora de buses HDAUDIO/INTELAUDIO/USB/Bluetooth.
  Esto no sustituye la validación de firma, ni prueba que el hardware
  no sea emulado: el instalador definitivo deberá verificar el paquete,
  comprobar la topología y registrar los IDs exactos. No se renombra
  un dispositivo de terceros ni se utiliza VB-CABLE.
- `live_buffer.h`: cola acotada, prellenado y fade-in, política de
  pérdida ante overflow, silencio ante underrun, reinicio discontinuidad,
  interpolación lineal para deriva de relojes (±2000 ppm). El objetivo
  inicial es 30 ms de reserva después de cada petición de render; el DSP añade 3 ms y Windows añade sus propios
  buffers. No afirmamos latencia total baja hasta medirla en un equipo.
- `live_api.h`: API de una hebra que permite actualizar el DSP durante
  una sesión, obtener métricas pre/post reales por bloque (ABI live 2, inicializar size) y cerrar/liberar recursos.
  No hay entrada de micrófono, almacenamiento de audio, telemetría,
  red, manipulación de registro de audio ni cambios de dispositivo
  predeterminado. El módulo no está habilitado en la interfaz pública.
- `live_tests.cpp`: prueba cola, discontinuidad, transición de silencio,
  overflow, datos no finitos, deriva sintética ±500/±1000 ppm, tamaños de bloque variables, medidores reales y
  rechazo de endpoints iguales/IDs inválidos. Las pruebas no prueban audio
  en una ruta de hardware real y no instalan ningún controlador.

## Puerta para el controlador
Existe un experimento de adaptación de referencia en [driver/](../driver/README.md), no firmado ni validado. Se desarrolla sobre
las APIs de WDK/PortCls/WaveRT con referencias oficiales (SysVAD o Simple
Audio Sample como referencia, jamás distribuir la muestra como driver
final). Debe exponer un único endpoint de reproducción silencioso aislado,
con contrato inicial PCM 48 kHz, estéreo, mix float32 en Windows, soporte
loopback, reloj estable, estados PnP/energía y código/identificadores de
BlackFX. Debe conservar audio físico intacto incluso tras un error del
proceso anfitrión. Antes de selección automática se requieren pruebas
de instalación/desinstalación/recuperación y una estrategia soportada
para restaurar el dispositivo predeterminado de cada rol, también al
reiniciar o fallar; primero abrir y validar los dos streams, después ruta.
No sustituir ni instalar APO no firmado en audio protegido; no desactivar
la verificación de controladores, Secure Boot ni antivirus.

El paquete de driver de distribución requiere el proceso de firma oficial
de Microsoft y la identidad del titular mediante Partner Center/Hardware
Developer. La firma de un EXE no firma un driver. La cuenta/certificado
asociado es un prerrequisito del publicador, no de cada usuario final.
No publicar un instalador global hasta superar la puerta de firma,
pruebas de VM y hardware. Las aplicaciones WASAPI exclusivo/ASIO y el
audio protegido tienen restricciones adicionales; no prometer que
todos los modos de reproducción estarán cubiertos.

## Fuentes oficiales
- https://learn.microsoft.com/en-us/windows/win32/coreaudio/loopback-recording
- https://learn.microsoft.com/en-us/windows/win32/coreaudio/endpoint-id-strings
- https://learn.microsoft.com/en-us/windows/desktop/CoreAudio/device-properties
- https://learn.microsoft.com/en-us/samples/microsoft/windows-classic-samples/applicationloopbackaudio-sample/
- https://learn.microsoft.com/en-us/samples/microsoft/windows-driver-samples/sysvad-virtual-audio-device-driver-sample/
- https://github.com/microsoft/Windows-driver-samples/tree/main/audio/simpleaudiosample
- https://learn.microsoft.com/en-us/windows-hardware/drivers/install/kernel-mode-code-signing-policy--windows-vista-and-later-
- https://learn.microsoft.com/en-us/windows-hardware/drivers/dashboard/code-signing-reqs
- https://learn.microsoft.com/en-us/windows-hardware/drivers/dashboard/deploying-audio-processing-objects

## Validación sin instalar
```
cmake -S live_engine -B build/live -A x64
cmake --build build/live --config Release
ctest --test-dir build/live -C Release --output-on-failure -V
```
La CI de esta rama compila la biblioteca y ejecuta tests, **no publica un
EXE que aparenta funcionar globalmente sin el driver**. La preview v5.0
existente se mantiene intacta.

Ver [auditoría y plan de ingeniería](AUDITORIA_Y_PLAN.md).
