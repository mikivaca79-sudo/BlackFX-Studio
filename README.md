# BlackFX Studio 4.0 Direct — edición experimental

Motor de audio directo para Windows 10/11. **No usa VB-CABLE, SoundCard,
PyAudio, NumPy, SciPy, captura ni reenvío de audio.** El ecualizador se
ejecuta mediante Equalizer APO (proyecto independiente gratuito); BlackFX
es el controlador gráfico original de sus ajustes.

Esta edición no crea todavía un endpoint de Windows llamado BlackFX. El
desarrollo de ese dispositivo virtual independiente está descrito en
DISPOSITIVO_VIRTUAL.md. No se incluye ningún driver ni se desactivan
protecciones de firma. Esta edición está disponible para descargar y usar gratuitamente; aún no se ha elegido una licencia de redistribución del código fuente. No es una copia de FxSound, Equalizer APO ni Peace.

## Primera instalación (una sola vez)

1. Cierra V3.0/V3.1, FxSound y otros ecualizadores globales. Si Windows
   sigue configurado para reproducir por CABLE Input, elige tus altavoces
   o auriculares físicos en Windows UNA vez para recuperar audio normal.
2. Descarga Equalizer APO del proyecto oficial:
   https://sourceforge.net/projects/equalizerapo/
   Ejecuta su instalador oficial. En su Device Selector/Configurator,
   habilita SOLO los dispositivos de reproducción físicos que quieres
   mejorar (por ejemplo Altavoces y ASUS HDMI). No marques CABLE, FxSound,
   otras salidas virtuales ni micrófonos. Reinicia si el instalador lo
   solicita. No necesitas reinstalar VB-CABLE.
3. Extrae el ZIP y ejecuta START_BLACKFX.bat. Usa tu Python actual;
   no hay dependencias de pip para ejecutar la interfaz. Si ya tienes
   BlackFXDirect.exe generado, ábrelo directamente.
4. En la pestaña **Conexión y diagnóstico**, pulsa **Integrar BlackFX**.
   Confirmarás la integración con APO instalado. Se conserva tu
   configuración existente y se guarda una copia de seguridad exacta.
5. Vuelve a Ecualizador y pulsa ACTIVAR. En Conexión puedes marcar
   **Activar BlackFX automáticamente al abrir** para no repetir el paso.
6. Comprueba el sonido con **Probar −12 dB** mientras reproduces un audio
   que ya tengas abierto, a volumen moderado. Debe bajar durante 4 segundos
   y luego volver al estado anterior. Si no cambia, el APO no está activo
   en esa salida: revisa el selector del motor y reinicia si es necesario.
   Que la interfaz diga Filtros enviados significa que escribió los
   comandos, no que la cadena de audio haya sido verificada.

Si falta permiso de escritura en la carpeta de Equalizer APO, cierra la
app y abre la versión .exe como administrador (solo si confías en el
programa y lo necesitas). No cambies permisos de carpetas ni desactives
protecciones del sistema. En modo fuente, puedes abrir CMD como administrador,
entrar en la carpeta extraída y ejecutar `python main.py`.

No modifica entradas, dispositivos predeterminados, Registry, ACLs,
drivers, volumen de Windows ni servicios. El control Nivel BlackFX
es la ganancia de efecto; 0% se acerca al silencio digital (-120 dB),
no es un mute de hardware.

## Qué funciona en Direct

- Diez bandas paramétricas editables desde la gráfica, frecuencia 20–18000 Hz,
  ganancia ±12 dB, Q 0,2–8. Frecuencias superiores a Nyquist se omiten según
  la frecuencia de muestreo real de la salida.
- Graves y claridad, preamp, amplitud estéreo y balance (los dos últimos
  solo en salidas de dos canales).
- Perfiles de escucha originales y personalizados; copiar diagnóstico al
  portapapeles; A/B conserva el nivel BlackFX.
- Margen automático **estimado** según la respuesta de la cascada de filtros
  a varias tasas de muestreo y el realce de la matriz estéreo. No es un
  limitador true peak; otras configuraciones/APO también pueden aumentar
  el nivel. Usa volumen moderado.
- El sistema sigue reproduciendo por sus dispositivos físicos; los
  dispositivos no seleccionados en el configurador de APO no se procesan.
- La app conserva el bloque de la configuración principal al desactivar;
  los filtros quedan en identidad. **Retirar integración** elimina solo
  el bloque propio, no los filtros ajenos. En caso de cierre abrupto,
  APO puede seguir aplicando el último filtro; reabre y pulsa Desactivar,
  o cierra la app y ejecuta DESACTIVAR_BLACKFX.bat o
  `BlackFXDirect.exe --off`. También se puede retirar mediante
  `BlackFXDirect.exe --detach`.
- Copias de seguridad: %LOCALAPPDATA%\BlackFX Direct\backups .
  Registro: %LOCALAPPDATA%\BlackFX Direct\blackfx-direct.log .
- La configuración vieja de V3 se mantiene aparte, para no migrar de
  forma ciega rutas de audio incompatibles. No se pierde.

## Limitaciones intencionales de esta versión

La arquitectura no tiene acceso a bloques de audio en Python, por lo que
no se muestran medidores de audio inventados y no se ofrecen todavía
compresor/limitador, espectro real, auto-volumen, modo nocturno, ni mezclador
por aplicaciones de V3. Los perfiles existentes se conservan como EQ;
el preset Nocturno no es un compresor. En V4 Direct esta arquitectura
procesa audio compatible con efectos del sistema, no ASIO o WASAPI exclusivo.

BlackFX coloca su bloque al final de config.txt mediante una escritura
atómica. Si detecta un archivo de igual nombre ajeno, marcadores alterados
o comandos añadidos después de su bloque, no sobrescribe la configuración
y solicita revisar el archivo. El archivo principal puede recibir un salto
de línea final adicional si antes no tenía uno; la copia de seguridad
conserva los bytes originales. No deja filtros activos al cerrar normalmente.
En caso de varias instancias, el EXE/GUI usa un mutex local para evitar
controles concurrentes.

## Generar tu .exe en Windows

**Local:** ejecuta BUILD_EXE.bat. Instala PyInstaller en tu intérprete
Python, ejecuta las pruebas y genera `dist\BlackFXDirect.exe`.
Si tu Python 3.14 no es compatible con las herramientas de compilación,
usa Python 3.12 x64 para construir el ejecutable; el usuario final no
necesita Python. No es necesario instalar NumPy, SciPy ni SoundCard.

**GitHub Actions:** sube el contenido de esta carpeta (archivos en la raíz
del repositorio, incluyendo la carpeta oculta .github) a tu repositorio
BlackFX-Studio, y abre Actions → Build BlackFX Direct Windows →
Run workflow, o realiza un push a main. El runner Windows 2022 usará
Python 3.12 x64, ejecutará pruebas, creará un .exe y realizará una prueba
de arranque del ejecutable. Descarga el artifact
BlackFX-Direct-Windows-x64. Si Inno Setup está disponible, también se
creará BlackFXDirect_Setup.exe; si no, el portable basta. Incluye SHA256.
Cada ejecución publica los artefactos si termina correctamente. La primera compilación validada de la edición experimental también intenta publicar una release con enlace de descarga público.

El instalador/portable NO instala un controlador ni incluye Equalizer APO.
El EXE se genera sin firma Authenticode de BlackFX; no desactives las
protecciones de Windows para ejecutarlo. Si hay un problema de confianza,
usa el código fuente o un paquete firmado por un editor de confianza.

## Validación

RESULTADOS_TEST.txt: pruebas de filtros, rangos, configuración APO,
protección de archivos existentes, apagado/retirada, y GUI Tkinter real
con configuración simulada. Las capturas son simulaciones de entorno,
no representan un equipo físico concreto. Falta validar la integración con Equalizer APO
instalado en Windows 10 en equipos reales y la compilación/arranque del EXE
en un runner Windows. No se promete audio real hasta hacer la prueba
de −12 dB.
