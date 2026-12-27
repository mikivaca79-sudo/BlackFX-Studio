# BlackFX Audio Device: diseño para la edición futura

## Objetivo solicitado

Crear un dispositivo de reproducción genuino llamado **BlackFX Audio Device**
en el menú de audio de Windows. No renombrar VB-CABLE ni simular un endpoint
en la interfaz. No copiar el controlador o la interfaz de FxSound.

## Diferencia entre los dos modos

**4.0 Direct (incluido ahora):**
Aplicaciones → motor Windows Audio con Equalizer APO → altavoces físicos.
BlackFX configura filtros, sin captar ni reproducir de nuevo la señal.
No aparece un dispositivo nuevo.

**Edición Device (pendiente de desarrollo y firma):**
Aplicaciones → endpoint BlackFX Audio Device → WASAPI loopback del propio
endpoint → motor DSP BlackFX → salida física original.
No requiere una entrada CABLE Output; el loopback se obtiene del endpoint
virtual aislado. Se abrirán la captura y la salida física antes de cambiar
defaults y se restaurará la ruta al salir o fallar. No se debe capturar y
reinyectar el loopback de un mismo altavoz físico (doble audio/realimentación).
La arquitectura de DSP podrá migrarse a C++ para reducir sobrecarga,
con cola de tiempo real y compensación de deriva entre dispositivos.

## Base técnica

Microsoft publica SysVAD y SimpleAudioSample, ejemplos de controlador WDM
de audio virtual WaveRT, con licencia del código de muestra indicada por
Microsoft. Son una base de desarrollo, no un producto probado ni firmado
con la identidad BlackFX. La versión final necesita:
- Identificadores PnP y GUID propios, nombre BlackFX, una salida de
  reproducción, formatos estéreo 44,1/48 kHz, estados PnP y de energía.
- Captura loopback validada mediante WASAPI compartido sobre el endpoint,
  sin acceso a micrófonos ni transmisión de red.
- Build x64 con Visual Studio/WDK y compatibilidad con Windows 10 1903
  (build 18362 como objetivo de compatibilidad).
- Pruebas en VM Windows de recuperación, desinstalación, suspensión,
  cambio de dispositivo, latencia y errores; prueba con hardware real.
- Firma válida de Microsoft para el paquete de controlador según la política
  de Windows 10. Construir .sys/.inf/.cat no equivale a firmarlos.
- El instalador debe verificar firma y compatibilidad; rollback si falla.
  No aplicar test signing, deshabilitar Secure Boot ni cambiar la política
  de integridad del equipo donde se instala.

GitHub Actions puede automatizar compilación y pruebas de código. No
otorga por sí solo una firma de controlador ni crea una cuenta Partner
Center. La firma de la aplicación .exe (Authenticode) también es distinta
de la firma del driver. El registro y la vía de certificación Windows
Hardware Developer Program requieren los requisitos de Microsoft, incluido
un certificado EV asociado a la cuenta. La distribución de producción
requiere el proceso de validación adecuado.

## Alternativas evaluadas

- VirtualDrivers/Virtual-Audio-Driver: MIT y componentes MS-PL, ofrece
  un altavoz virtual y anuncia Windows 10 1903+. La publicación 25.7.14
  anuncia firma, pero el README advierte sobre test signing y existe un
  informe de rechazo de firma código 52. No se incluye ni se auto-instala
  en BlackFX.
- Scream: driver virtual orientado a red y con restricciones documentadas
  de firma cruzada. No se necesita red para este objetivo; no se incluye.
- Equalizer APO: gratuito y abierto, motor APO para procesar en el sistema.
  Se usa de forma independiente en Direct, sin reempaquetarlo ni cambiar
  su licencia. No crea un nuevo dispositivo.

## Referencias

- https://learn.microsoft.com/en-us/windows-hardware/drivers/samples/audio-driver-samples
- https://github.com/microsoft/Windows-driver-samples/tree/main/audio/sysvad
- https://github.com/microsoft/Windows-driver-samples/tree/main/audio/simpleaudiosample
- https://learn.microsoft.com/en-us/windows-hardware/drivers/install/kernel-mode-code-signing-policy--windows-vista-and-later-
- https://learn.microsoft.com/en-us/windows-hardware/drivers/dashboard/code-signing-reqs
- https://github.com/VirtualDrivers/Virtual-Audio-Driver
- https://github.com/VirtualDrivers/Virtual-Audio-Driver/issues/15
- https://github.com/duncanthrax/scream
- https://sourceforge.net/p/equalizerapo/wiki/Configuration%20reference/
- https://sourceforge.net/p/equalizerapo/wiki/Documentation/
- https://pyinstaller.org/en/stable/
