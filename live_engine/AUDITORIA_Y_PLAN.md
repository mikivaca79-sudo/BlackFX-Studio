# BlackFX — auditoría técnica y plan de audio global
Fecha: 26 de diciembre de 2026. Hito de ingeniería, no versión funcional de audio global.

## Objetivo
Procesar sincrónicamente el sonido compartido de Windows (Youtube, Spotify,
reproductores, juegos) sin importar archivos, sin VB-CABLE ni Equalizer APO.
Un único programa final, con dispositivo BlackFX Audio visible en Windows,
DSP original, restauración de ruta en caso de fallo y modo A/B.
El procesamiento y GUI funcionarán en modo usuario; el driver solo debe
exponer la salida virtual (no DSP complejo en kernel). Sin grabación,
micrófono, cuentas, anuncios ni envío de audio.

## Estudio de referencias (funcionalidad, sin copiar UI ni DSP)
| Referencia | Aprendizaje para BlackFX | Prioridad |
| --- | --- | --- |
| FxSound (sistema global) | Configuración simple, selección automática, activar/desactivar, perfiles y acceso rápido | P0 |
| FabFilter Pro-Q 4 (pago, plugin) | Frecuencia, Q y ganancia por banda; espectro real pre/post, EQ dinámica opcional, curva intuitiva; modo de latencia baja | P1 |
| Room EQ Wizard (medición) | Barridos senoidales, curva medida vs curva esperada, fase y retardo de grupo; calibración futura con micrófono solo si está autorizada explícitamente, no en ruta principal | P1 |
| Roon (pago) | Margen previo al procesamiento, evitar clipping en la cadena de DSP | P0 |
| Windows Core Audio y Microsoft WDK/SysVAD | WASAPI por endpoint, PortCls/WaveRT, driver firmado, validación en VM, disociar DSP de kernel | P0 |
| Incidencias oficiales de Windows-driver-samples | La muestra no equivale a un producto terminado; los problemas de integración de endpoints se investigan y prueban, no se infiere compatibilidad de una pregunta abierta | P0 |

Fuentes primarias:
- https://github.com/fxsound2/fxsound-app
- https://www.fabfilter.com/help/pro-q/using/overview
- https://www.fabfilter.com/help/pro-q/using/analyzer
- https://www.fabfilter.com/support/help-detail?alias=pro-q&url=using%2Fdynamic-eq
- https://www.roomeqwizard.com/help/help/html/welcome.html
- https://www.roomeqwizard.com/help/help_en-GB/html/eqwindow.html
- https://help.roonlabs.com/portal/en/kb/articles/dsp-engine-headroom-management
- https://learn.microsoft.com/en-us/windows/desktop/CoreAudio/loopback-recording
- https://github.com/microsoft/Windows-driver-samples/issues/1265
- https://github.com/microsoft/Windows-driver-samples/blob/main/audio/simpleaudiosample/README.md

## Auditoría de código
Alcance: núcleo C++ blackfx.cpp/.h y sus tests, transporte live_engine,
contrato WASAPI, arquitectura e instalador de previews 5.0 y 4.1; revisión
de rutas críticas del ejemplo WDK fijado. No es una certificación ni una
auditoría exhaustiva de toda dependencia/historial. No se ejecuta software
en el equipo del usuario desde el entorno de trabajo.

| Prioridad | Hallazgo | Acción / estado |
| --- | --- | --- |
| Crítica | No existía dispositivo propio; V5 reproduce WAV, no mezcla Windows | Experimento de driver reproducible en driver/, todavía no instalable |
| Crítica | Capturar y reproducir el mismo endpoint causa duplicación/realimentación | Guardia de identidad PnP y endpoints distintos; conservador, no prueba autenticidad del driver |
| Crítica | Muestra WDK contiene grabación a disco configurable y tono de micrófono | Script retira esas rutas y compilación de módulos, excluye interfaces capture; no afirma seguridad kernel |
| Crítica | INF actual exige 22000; ExAllocatePool2 exige 2004; usuario tiene 18362 | Mantener barrera, investigar baseline compatible; no reducir INF sin auditar imports |
| Alta | La cola se primaba con menos frames de los solicitados; deriva medía ocupación equivocada | Reserva post-pull, PI normalizado, ratio ±2000 ppm, re-prime y crossfade acotados |
| Alta | Paquete WASAPI vacío/incompleto, formato extensible mal interpretado, tamaño excesivo, padding inválido | Validación de nAvgBytesPerSec, bits válidos, máscara FL/FR, NULL, capacidad, frames y padding |
| Alta | Render bloqueado podía fingir estar activo | Watchdog 1.5 s de progreso de salida; falla sin modificar rutas predeterminadas |
| Alta | Configuración DSP inmediata durante playback reseteaba filtros con muestras viejas en lookahead | Solo permitida antes del primer bloque no vacío |
| Media | Retune pendiente empezaba en límite de bloque, duración variable según buffer | Nueva transición empieza al terminar el crossfade en un sample exacto |
| Media | Headroom estimaba pico sin DC/Nyquist | Añadidos extremos de frecuencia (estimación, no garantía) |
| Media | Medidores de salida no distinguen falta de señal real de cambios en la curva | ABI live 2: picos/RMS reales pre-DSP, post existente, frames capturados/silenciosos/renderizados |
| Alta | Preview 4.1 depende de configuración externa Equalizer APO | Rama legacy; no reutilizar su configuración global ni instalador |
| Media | Preview WAV necesita hard links para exportación sin sobrescribir; puede fallar en FAT/exFAT | No es parte de producto global; no alterar la protección de no sobreescritura |
| Alta | Falta recuperación real de cambio de endpoint, suspensión, desconexión, cierre inesperado | Pendiente supervisor de sesión, notificaciones MMDevice, restauración por rol con transacción segura |
| Alta | Gate de seguridad kernel, DPC/timers, DMA y estados de energía sin pruebas | Pendiente análisis de referencia, revisión de imports, Driver Verifier/HLK en VM, firmas |
| Media | Resampling lineal y limitador de sample peak, no true peak confirmado | Diseñar SRC de calidad y detector sobremuestreado; medir latencia/distorsión |
| Media | Recalcular respuesta 256 puntos al retune desde hebra de audio puede consumir presupuesto | Mover preparación a worker, snapshots inmutables, coalescer controles; evitar locks/alloc en callback |
| Media | La curva calculada no es un espectro de audio ni prueba de sonido audible | Medición pre/post actual, luego FFT separada de tiempo real y diagnóstico de ruta |

## Validación actual reproducible
- C++ DSP: 9 grupos, incluyendo 15 comparaciones de respuesta medida vs
  calculada (40/125/1000/4000/12000 Hz a 44.1/48/96 kHz, tolerancia 0.10 dB),
  transiciones pendientes invariantes al tamaño de bloque y limitador
  por picos de muestra. Señales de prueba sintéticas; no se usa música protegida.
- Transporte: 6 grupos, incluyendo 8 escenarios de reloj (±500 y ±1000 ppm,
  bloque fijo y variable 48–1920 frames), dos minutos simulados cada uno.
  Reserva final observada 1436–1443 frames con objetivo 1440, sin pérdidas
  ni underruns en esos escenarios; se prueba recuperación tras starvation.
- UBSan local: DSP y transporte; no comprueba WASAPI/driver kernel Windows.
- El workflow de Windows compila la ruta WASAPI y ejecuta los test
  automatizados; ningún runner equivale a prueba física de audio.
- Adaptación de referencia probada contra archivos de la revisión exacta.
  Compilación WDK, validación de firma y hardware constituyen puertas aparte.

## Roadmap con condiciones de aceptación
1. **Transporte y DSP**: pruebas de forma de onda, métricas reales, carga en
   CPU modesta, tratamiento de desconexión. Optimizar cambios y SRC.
2. **Dispositivo**: proyecto de referencia compila, único endpoint render
   detectado en VM, sin mic, sin ficheros, ni IOCTL innecesario. Resolver
   soporte de 18362 mediante baseline validado antes de intentar instalar.
3. **Integración**: validar firma/publisher; identificar salida física sin
   bucles; abrir ruta antes de conmutar; recuperación automática ante fallo
   y apagado, restauración legítima de los tres roles de audio sin pisar
   cambios manuales. No usar fallbacks silenciosos.
4. **Pruebas reales**: contenido de prueba original, medir latencia round trip,
   cortar/reconectar USB/HDMI/Bluetooth, cambiar Hz, suspender/reanudar,
   reiniciar host, múltiples aplicaciones compartidas, pruebas de 8 h,
   CPU y memoria en PC similar al i3 de cuarta generación. Excluir audio
   protegido/exclusivo/ASIO salvo compatibilidad comprobada.
5. **UI original premium**: vista simple por defecto, encendido y estado
   verificables; nombre del endpoint y salida física; curvas/medidores reales,
   control de ganancia y Q, presets, A/B con nivel igualado. Vista avanzada
   con FFT pre/post, compresión y limitador. Accesibilidad, escalado DPI,
   navegación teclado y persistencia atómica. Sin reproductor de archivos.
6. **Distribución**: instalador único firmado con paquete del driver validado,
   comprobación de versión Windows, desinstalación/rollback, checksum,
   CI de regresión y release beta solo si las puertas anteriores se cumplen.

No declarar «motor listo» para audio global antes de comprobar una señal de
una aplicación real, su cambio de nivel/frecuencia medido y la recuperación
de la salida al cerrar BlackFX. No publicar un EXE engañoso de preview.
