# Ingeniería del motor BlackFX — decisiones y plan de seguridad

## 1. Separar DSP del transporte de audio
Un ecualizador global tiene dos problemas distintos: procesar muestras y
recibir/entregar legalmente las muestras del sistema. La versión 4.1 delegaba
el primer problema a Equalizer APO. La versión 5.0 implementa el DSP propio
C++ sin incluir código ni DLL de Equalizer APO, JUCE, FFmpeg, PortAudio,
SoundCard ni librerías DSP de terceros. Utiliza la biblioteca estándar
de C++ y las APIs documentadas de Windows. La interfaz se empaqueta aparte.

## 2. DSP: diseño y referencias
- **W3C Audio EQ Cookbook**, Robert Bristow-Johnson:
  https://www.w3.org/TR/audio-eq-cookbook/ . Referencia matemática para
  biquads peaking/shelf. Implementación propia; no se incorpora código externo.
- **Microsoft APO realtime**:
  https://learn.microsoft.com/en-us/windows/win32/api/audioenginebaseapo/nf-audioenginebaseapo-iaudioprocessingobjectrt-apoprocess .
  Las operaciones en la ruta crítica no deben bloquear. Nuestro núcleo tiene
  memoria fija preasignada para el limitador, filtros de doble precisión,
  no realiza I/O, red, llamadas al SO, locks ni reservas de heap en process;
  el ajuste de coeficientes se hace entre bloques. Aún no se certifica como APO.
- Cálculo del margen por muestreo de la respuesta de cascada y ancho estéreo;
  no confundir con garantía de pico verdadero. El compresor es feed-forward
  de envolvente de pico estéreo enlazada; sin makeup gain automático.
  El limitador utiliza una cola monótona de máximos sobre una ventana de
  3 ms y un retardo constante. Es sample peak; oversampling true peak es una
  futura mejora.
- Transición lineal de 25 ms entre bancos con coeficientes independientes.
  No se reescriben filtros dentro de la muestra. Los nuevos bancos comienzan
  con estados limpios; la transición reduce discontinuidades, no garantiza
  ausencia absoluta de transitorios para todo material extremo.
- Sanitización de muestras no finitas y parámetros fuera de rango;
  no usa fast-math, que podría invalidar verificaciones de finitud.

## 3. Transporte inicial: WASAPI
- https://learn.microsoft.com/en-us/windows/win32/coreaudio/rendering-a-stream
- https://learn.microsoft.com/en-us/windows/win32/coreaudio/audclnt-streamflags-xxx-constants
- https://learn.microsoft.com/en-us/windows/win32/api/audioclient/nf-audioclient-iaudioclient-getmixformat

Utilizamos una sesión de reproducción compartida con evento, formato
float32 y conversión automática de Windows; no usamos modo exclusivo ni
captura. El hilo del reproductor posee COM y todos los objetos WASAPI.
No se cambia la ruta de sonido; frente a fallo/timeout, se libera la sesión.
La preview permite escuchar y medir el motor antes de tocar un dispositivo
virtual. El retardo total incluye búfer, conversión y hardware, por lo que
no se atribuyen los 3 ms del DSP a toda la latencia.

## 4. Integración global: alternativas oficiales
- **APO propio, EFX**:
  https://learn.microsoft.com/en-us/windows-hardware/drivers/audio/audio-processing-object-architecture .
  Es la opción natural para efectos asociados a endpoints, con colocación
  definida por Windows; requiere integración de driver/APO de forma
  soportada y firmada. No necesariamente aparece un endpoint nuevo y su
  comportamiento depende de modos/dispositivos. No modificar registro de
  dispositivos por ingeniería inversa para forzar un APO no firmado.
- **Dispositivo virtual propio**:
  https://learn.microsoft.com/en-us/samples/microsoft/windows-driver-samples/sysvad-virtual-audio-device-driver-sample/ .
  El ejemplo oficial SysVAD sirve como referencia WDK y WaveRT, no como
  driver final. Diseñar dispositivo independiente con identificadores
  propios, canales/formatos, buffers, PnP/energía, clock, discontinuidades,
  detección de desconexión y protección frente a realimentación.
  El DSP no debe vivir en kernel si se puede ejecutar en usuario/servicio
  de audio con ruta aislada. No usar loopback de la misma salida física
  para reinyectar audio: sería doble reproducción/realimentación.
- **Firma y validación**:
  https://learn.microsoft.com/en-us/windows-hardware/drivers/install/kernel-mode-code-signing-policy--windows-vista-and-later-
  https://learn.microsoft.com/en-us/windows-hardware/drivers/dashboard/code-signing-reqs
  https://learn.microsoft.com/en-us/windows-hardware/drivers/install/kernel-mode-code-signing-requirements--windows-vista-and-later-
  Windows impone requisitos de firma incluso a drivers virtuales. Build
  no equivale a firma. La distribución final precisa cuenta Hardware
  Developer/Partner Center, certificado EV asociado y el proceso aplicable
  de firma y validación. No desactivar Secure Boot, firma de drivers, audio
  protegido, antivirus ni usar certificados de prueba en equipos públicos.

## 5. Próximas puertas de calidad (antes de distribuir un driver)
1. Medición independiente de EQ, THD+N, ruido, aliasing, intersample peak,
   latencia ida/vuelta, carga y underruns en Windows 10 1903 y 22H2/11
   con hardware Intel antiguo, USB, HDMI y Bluetooth.
2. Adaptador realtime nativo de configuración atómica/preparada; en APO
   no llamar prepare en callback realtime. Implementar versión con
   memoria completamente bloqueada según requisitos WDK/APO.
3. Prototipo WDK en VM aislada, identificadores BlackFX propios, salida
   de reproducción (no micrófono), captura únicamente loopback del endpoint
   propio; verificar que audio original no llega en paralelo al dispositivo
   físico. Colas acotadas, compensación de deriva de relojes, watchdog
   y recuperación de dispositivo. No publicar .sys sin firmar.
4. Instalador transaccional: verificar firma de todos los binarios
   privilegiados, conservar el dispositivo original (todos los roles),
   probar captura/render físico antes de cambiar salida, revertir si
   error, desconexión o cierre. El motor independiente 5.0 no necesita
   elevación ni toca estos estados.
5. HLK/WHCP y firma de distribución por el titular del proyecto.
   Sólo después de validación de instalación, sonido y rollback en VM
   y equipos reales se publicará el endpoint BlackFX Audio.

## Estado
La entrega actual es una preview DSP auditable en modo usuario, no un
driver ni un ecualizador del escritorio. La verificación de archivos
externos se hace únicamente a partir de WAV elegidos por el usuario.
