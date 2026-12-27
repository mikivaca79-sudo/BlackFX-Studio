# BlackFX Audio — experimento de controlador de reproducción

**Estado: fuente de investigación, no instalable ni validada en hardware.**
El DSP y el transporte BlackFX son C++ propios. Esta adaptación de referencia
no es un controlador escrito desde cero ni se vende como tal: se apoya en
la muestra oficial PortCls/WaveRT de Microsoft, Microsoft Public License
(MS-PL), conservando sus avisos y licencia en el checkout.

## Construcción reproducible
La CI obtiene el commit exacto
[bc620750290b6bd463a8168ade5e54255ab9cac7](https://github.com/microsoft/Windows-driver-samples/tree/bc620750290b6bd463a8168ade5e54255ab9cac7/audio/simpleaudiosample)
en un checkout limpio y desechable. `prepare_reference.py` comprueba el
commit, la licencia y los marcadores exactos de la fuente antes de editar.
Adapta el INF y el binario a ROOT\BLACKFX_AUDIO / BlackFXAudio / BlackFX Audio;
retira el registro e instalación de interfaces de captura, rechaza streams
kernel capture, elimina las llamadas al sistema de guardado de audio y los
archivos de compilación savedata.cpp y tonegenerator.cpp. Retira también
las declaraciones de confianza DRM del INF. No se modifica la protección
de contenido de Windows. Mantiene la versión de OS y el formato hardware
de la referencia (48 kHz PCM 16-bit estéreo; mix float32 **por verificar**).
El workflow compila sin firmar en un runner efímero, sin instalar, sin
publicar binarios de driver ni artefactos de instalación.

## Compatibilidad y riesgos pendientes
El INF de esta referencia exige build 22000 (Windows 11). Además usa
ExAllocatePool2, cuya primera versión admitida es Windows 10 2004.
No basta quitar el número del INF: el Windows 10 1903 (18362.1256) del
equipo de desarrollo **no es compatible con este prototipo**. Para ese
objetivo será necesaria una revisión de APIs y WDK compatibles, selección
de un baseline histórico mantenible (evaluar SysVAD de esa época), contraste
de cambios de seguridad posteriores, test de imports y VM de 1903. La
compatibilidad solo se declarará tras probarla; no se recomienda ejecutar
un controlador nuevo en un sistema sin soporte de seguridad.
La ruta WASAPI compartida de BlackFX sí utiliza APIs disponibles en 1903.

Pendiente: análisis de DMA, IRQL, vida de timers/DPC y memoria, PnP,
suspensión/reanudación y retirada, control de acceso, formatos, audio
exclusivo, loopback medido y verificación con HLK/Driver Verifier en VM
desechable. La muestra todavía contiene código auxiliar de micrófono
no registrado y código de simulación de hardware: no debe entrar en una
versión de producción sin eliminarlo/revisarlo. El script no sustituye una
auditoría completa de seguridad. Se conserva el requisito de firma oficial
y se evita todo cambio en Secure Boot/firmas/antivirus.

## Referencias
- [Microsoft Simple Audio Sample](https://github.com/microsoft/Windows-driver-samples/tree/main/audio/simpleaudiosample)
- [SysVAD](https://learn.microsoft.com/en-us/samples/microsoft/windows-driver-samples/sysvad-virtual-audio-device-driver-sample/)
- [MS-PL en repositorio de referencia](https://github.com/microsoft/Windows-driver-samples/blob/bc620750290b6bd463a8168ade5e54255ab9cac7/LICENSE)
- [WDK NuGet](https://learn.microsoft.com/en-us/windows-hardware/drivers/install-the-wdk-using-nuget)
- [CI oficial de referencia](https://github.com/microsoft/Windows-driver-samples/blob/main/.github/Build-with-GitHub.md)
- [ExAllocatePool2](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wdm/nf-wdm-exallocatepool2)
- [Firma de drivers](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/kernel-mode-code-signing-policy--windows-vista-and-later-)
