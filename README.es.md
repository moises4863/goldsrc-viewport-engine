# GoldSrc Viewport Engine — v1.0.0

**Autor:** Otakku · GPL-3.0-or-later

[English documentation](README.md) · [Historial de cambios](CHANGELOG.md)

Motor de vista previa independiente para visualizar modelos GoldSrc en Blender
durante el modelado, rigging y animación, sin compilar el MDL para cada cambio.

## Características

- Iluminación Gouraud de estilo studio, perfiles HLAM Studio y Legacy.
- Casillas por material: Chrome, Additive, Transparent (Masked), Flatshade,
  Fullbright y Mipmaps. Manuales, sin adivinar por nombre.
- Filtrado Nearest/Bilinear y resolución de viewport configurable.
- Lectura opcional de flags, texturas indexadas originales (paleta de 256 entradas
  e índice 255 para máscara) y bodygroups de archivos MDL GoldSrc IDST v10.
- Cuadrícula y overlays nativos con profundidad del motor en versiones de Blender
  que proporcionan la API necesaria. Additive y los huecos de Masked no ocultan
  indebidamente la cuadrícula.
- Geometría evaluada, incluida la deformación por armature y animación.
- Vista previa no destructiva: no cambia UV, pesos, nodos ni archivos de textura.
  La lectura MDL opcional actualiza propiedades GoldSrc y puede crear imágenes
  de override empaquetadas.

## Instalación y uso

1. Abre **Edit > Preferences > Add-ons > Install from Disk** desde el menú
   superior derecho. Selecciona el ZIP sin descomprimir y activa el addon.
2. Importa tu SMD o MDL usando tu importador habitual. Este addon no importa modelos.
3. En el viewport pulsa **N > GoldSrc > Activate GoldSrc Preview**. También
   puedes seleccionar **GoldSrc Preview** en Render Properties y usar **Z > Rendered**.
4. Ajusta los controles desde **Render Properties > GoldSrc Preview**.
5. Selecciona la malla y ve a **Material Properties > GoldSrc Material**.
   Marca los flags de cada material. Usa **Diffuse Override** si no detecta
   tu imagen conectada al shader estándar.
6. Para regresar a Blender normal, selecciona Eevee, Cycles o Workbench,
   o cambia a Solid.

### Lectura opcional de MDL

Selecciona la malla o su armature, pulsa **Read MDL Texture Flags** y elige
el MDL compilado correspondiente. Activa **Read Embedded Textures** si quieres
decodificar los píxeles indexados de 8 bits con su paleta original en imágenes
de override empaquetadas. La máscara conserva el índice 255 exacto.
**Read Bodygroups** registra coincidencias inequívocas; activa
**Use MDL Default Bodygroups** para visualizar únicamente las variantes
predeterminadas identificadas. **All Matching Scene Materials** amplía la
búsqueda y puede afectar materiales compartidos. Revisa el informe de coincidencias.
No es obligatorio usar Read MDL para modelos SMD configurados manualmente.

### Flags

Los controles se encuentran en **Material Properties > GoldSrc Material** y se aplican por separado a cada material sin reemplazar los nodos de Blender.

![Guía ilustrada de controles de GoldSrc Material](material-options.png)

![Comparación de efectos, filtrado y colores indexados](material-effects.png)

La primera imagen es un esquema de controles, no una captura de Blender. Los ejemplos emplean geometría de prueba original y el shader del motor en un entorno de pruebas OpenGL; el ejemplo de paleta es ilustrativo, no una captura de Half-Life.

| Flag | Efecto |
| --- | --- |
| Chrome | Mapeo según normales y orientación cámara/hueso |
| Additive | Suma RGB al fondo; negro no aporta color |
| Transparent | Recorte alpha-test, no refracción ni transparencia gradual |
| Flatshade | Iluminación constante, sin modificar las normales de la malla |
| Fullbright | Sin iluminación de estudio |
| Mipmaps | Pirámide interna que reduce aliasing a distancia |

**Alpha Cutoff** ajusta la máscara. **Blue Color Key** aproxima antiguos BMP
con fondo azul cuando no se conserva el índice original; no lo marques si
el azul es parte visible de la textura.

## Compatibilidad y pruebas

Objetivo: **Blender 5.3.1 en Windows**. Mínimo declarado: Blender 4.3.0;
ediciones sin API de profundidad conservan la ruta anterior de solo color.
Las pruebas visuales del usuario en v0.1.8 confirmaron Chrome, Additive,
Transparent, Flatshade, Fullbright, Mipmaps, texturas con paleta de 256 colores
y profundidad de overlays. Esta versión conserva el código de render de v0.1.8,
cambiando únicamente los metadatos de versión.

Pruebas automáticas en Blender 4.3.2 (background) y GLSL OpenGL Mesa/EGL
(Linux). No garantizan el mismo resultado en todas las GPU ni en Vulkan/Metal.

## Limitaciones

- Aproximación independiente, no el motor GoldSrc oficial. Sin iluminación BSP,
  lightmaps, sombras, luces dinámicas del juego, fog, partículas ni render F12.
- Usa paletas indexadas existentes; no cuantiza automáticamente una nueva
  imagen RGB a 256 colores.
- Mipmaps aproximados mediante atlas interno de promedios, sin trilineal exacto;
  hasta 4 megapíxeles por imagen, con fallback al nivel base si falla la GPU.
- No reproduce grafos complejos de Shading, mapping personalizado o UV secundarias.
- Chrome puede diferir si el importador no conserva la asociación original
  de normales a huesos; se aproxima con el peso dominante.
- Blender dibuja overlays después del color: la cuadrícula puede verse encima
  del additive en vez de mezclarse con él. En versiones antiguas puede ocultarse.
- Optimizado para modelos low-poly; sin benchmark de FPS para modelos grandes.
- El problema de aliasing de Smiler se observó también en Eevee y no está
  diagnosticado de forma concluyente. No se ha cambiado el importador.

## Código fuente y pruebas

`__init__.py` contiene el código fuente completo. Extrae el ZIP en una carpeta
`goldsrc_viewport_engine` y consulta [README.md](README.md#source-and-tests)
para ejecutar las pruebas incluidas. [CHANGELOG.md](CHANGELOG.md) conserva
el historial técnico.

## Créditos

Otakku. Implementación independiente tomando como referencia el código público
de [Half-Life Asset Manager Modernized](https://github.com/moises4863/half-life-asset-manager-modernized)
y la API de Blender. No incluye recursos del juego ni código ejecutable del
motor de Valve. Sin afiliación con Valve ni Blender Foundation.

Licencia: [GPL-3.0-or-later](LICENSE).
