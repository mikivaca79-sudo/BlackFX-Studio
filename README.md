# BlackFX Studio 4.1 Unified — Windows x64 (experimental)

**Un único instalador de BlackFX.** Descarga `BlackFXStudio_Setup.exe` desde
[Releases](https://github.com/mikivaca79-sudo/BlackFX-Studio/releases/tag/v4.1.0-unified).
No necesita Python, VB-CABLE ni configurar rutas de entrada y salida en BlackFX.

## Instalación

1. Cierra BlackFX 4.0 y otros ecualizadores globales. Si Windows reproduce
   por CABLE Input o FxSound, selecciona tus altavoces físicos en Windows.
2. Ejecuta BlackFXStudio_Setup.exe. Solicita permiso de administrador para
   instalar componentes de audio. Si Equalizer APO ya existe, lo reutiliza.
   Si no existe, pide autorización, descarga la versión oficial **1.4.2 x64**
   desde SourceForge y comprueba su SHA-256 antes de ejecutarla. La conexión
   a Internet solo es necesaria para esa descarga inicial.
3. En una instalación nueva se abrirá el selector oficial del motor:
   confirma tus altavoces o auriculares físicos en Playback, sin marcar
   micrófonos ni cables. Es una confirmación inicial; el programa no toma
   audio del micrófono ni cambia la salida predeterminada de Windows.
4. BlackFX añade su bloque de filtros automáticamente y deja el efecto
   apagado hasta que tú lo actives. Si se instaló el motor, reinicia tras
   completar BlackFX Setup. No hace falta descargar otro instalador a mano.
5. Abre BlackFX Studio y pulsa ACTIVAR. Mientras reproduces audio a volumen
   moderado, prueba **Conexión y diagnóstico > Probar −12 dB**. Si el nivel
   baja durante cuatro segundos y vuelve, la salida está procesando.
   El indicador «Filtros enviados» no confirma por sí solo audio real.
6. Puedes habilitar «Activar BlackFX automáticamente al abrir». Si cambias
   altavoces/auriculares, BlackFX muestra la salida predeterminada nueva.
   Si el motor aún no está instalado en esa salida, pulsa Configurar salida
   una vez y confirma el dispositivo. No existe captura/reenvío con latencia
   adicional de una ruta virtual.

El instalador es **en línea** para una instalación nueva del motor. El
portable `BlackFXStudio.exe` se ofrece para usuarios que **ya tienen** el
motor. Si la descarga no coincide con el SHA-256 esperado, se detiene, no
ejecuta el archivo descargado y te permite reintentar.

## Motor y terceros

BlackFX es una interfaz/controlador original de ajustes. El DSP se ejecuta
mediante Equalizer APO, proyecto independiente gratuito y de código abierto
(GPL): https://sourceforge.net/projects/equalizerapo/ .
El instalador de BlackFX descarga desde su origen una copia oficial sin
modificarla; no redistribuye el binario de ese tercero en este paquete.
Fuente upstream: https://sourceforge.net/p/equalizerapo/code/ .
Documentación: https://sourceforge.net/p/equalizerapo/wiki/Documentation/ .

El instalador oficial de APO configura Windows para permitir su APO no
firmado (incluida la política de audio protegido) y los permisos de su
carpeta de configuración. Ello puede afectar audio protegido por DRM.
BlackFX no implementa esos cambios por su cuenta: pide consentimiento
antes de ejecutar el instalador oficial. No modifica Secure Boot, política
de firma de controladores kernel ni antivirus. El EXE de BlackFX aún no tiene
firma Authenticode; no desactives protecciones para usarlo.
El código de BlackFX está publicado para descarga y uso gratuitos;
no se ha elegido una licencia general de redistribución del código.

## Funciones

- Ecualizador paramétrico de 10 bandas, Q 0,2–8, ±12 dB; curva de respuesta,
  edición desde gráfica y perfiles personalizados.
- Graves, claridad, preamp, nivel BlackFX, balance y amplitud estéreo.
- A/B, margen estimado, prueba temporal de −12 dB, diagnóstico.
- Salida multimedia predeterminada de Windows consultada en segundo plano
  mediante la API Core Audio (solo lectura). Una advertencia orienta si el
  nombre parece pertenecer a un cable virtual; no es una clasificación segura.
- Recuperación al detectar una prueba interrumpida; no ejecuta filtros de
  captura. Cuando BlackFX se cierra normalmente, retira su efecto.
- Configuraciones de BlackFX 4.0 conservadas en %LOCALAPPDATA%\BlackFX Direct.
  El archivo/bloque de APO se conserva con el nombre anterior para permitir
  la actualización sin duplicar filtros. El instalador 4.1 es una instalación
  separada del antiguo 4.0 por el cambio de ámbito a todo el equipo;
  desinstala el 4.0 si no lo necesitas (sin abrir ambas versiones a la vez).

## Seguridad, recuperación y desinstalación

BlackFX respeta los filtros de APO existentes. En una instalación nueva,
únicamente si los comandos coinciden con el ejemplo de fábrica conocido,
desactiva el ejemplo tras guardar una copia exacta; no modifica ejemplos
de instalaciones preexistentes ni reglas ajenas. Copias y registro:
%LOCALAPPDATA%\BlackFX Direct\backups y blackfx-direct.log.

Si no puedes conectar, revisa Conexión y diagnóstico. Si faltan permisos,
puedes iniciar BlackFX como administrador solo si confías en su origen;
no cambies permisos de Windows. Si el efecto continúa tras un cierre abrupto,
cierra todas las instancias y ejecuta `BlackFXStudio.exe --off` o pulsa
Desactivar en el programa. `--detach` retira únicamente el bloque propio.

El nuevo desinstalador requiere cerrar BlackFX y retira su integración antes
de borrar el programa; si falla, se detiene para permitir recuperación.
El motor compartido Equalizer APO se mantiene para no romper otras
aplicaciones. Si ya no lo necesitas, desinstálalo desde Aplicaciones
de Windows mediante su desinstalador oficial. No borra tus perfiles ni
copias de seguridad personales.

## Compilación y validación

Windows 10 build 18362 o posterior, x64. Build reproducible en Actions con
Python 3.12, PyInstaller y Inno Setup 6. Ejecuta BUILD_EXE.bat para crear
el portable; ISCC.exe installer.iss crea el instalador único. Las pruebas
de integración usan directorios temporales sin instalar drivers. La CI
verifica unit tests, arranque del EXE en Windows y compilación del instalador.
El flujo de instalación real y la reproducción en dispositivos físicos
necesitan pruebas en equipos reales. La CI no puede certificar audio físico.

## Próximo paso: dispositivo propio

Esta versión **no crea una salida BlackFX Audio**: funciona con los
altavoces y auriculares existentes. Tampoco incluye aún un motor DSP/driver
propio. El dispositivo virtual requiere desarrollo, validación y firma
de controlador; véase DISPOSITIVO_VIRTUAL.md. No se simula un endpoint,
no se renombra un cable ajeno ni se exige desactivar la firma de drivers.
