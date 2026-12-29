# Changelog

## v1.0.0 — 2026-12-29

- First numbered public release, at the author’s request. Preserves the renderer validated in v0.1.8 and packaged in v0.2.0 Beta.
- Updates version metadata and release documentation. No rendering or material behavior changes. Existing limitations still apply.

## v0.2.0 Beta — 2026-12-29

- Promotes the v0.1.8 Alpha renderer after user-reported visual checks in Blender 5.3.1 on Windows: Chrome, Additive, Transparent, Flatshade, Fullbright, Mipmaps, existing indexed textures and native overlay depth.
- No rendering, UI property, material, MDL reader or compatibility logic changes. Only the runtime version metadata is updated.
- Bilingual installation and usage documentation, validation notes, and test suite included.
- Beta remains a viewport preview, not an exact implementation of the entire GoldSrc game renderer.

## v0.1.8 — Profundidad de overlays

- En versiones de Blender que exponen `RenderEngine.bl_write_viewport_depth`
  y `GPUShaderCreateInfo.depth_write`, el motor proporciona su propio buffer
  de profundidad a los overlays nativos (cuadrícula, ejes y demás).
- Las superficies opacas y las zonas visibles de Transparent/Masked siguen
  ocultando la cuadrícula; Additive no escribe profundidad y las zonas
  descartadas por Masked tampoco. La cuadrícula puede aparecer encima del
  efecto, porque Blender dibuja sus overlays después del color.
- Se conservan las ecuaciones de color, iluminación, flags, orden de pases
  y Chrome de v0.1.7. No cambia la geometría ni las texturas.
- Si la API no está disponible, se utiliza el modo anterior de color solamente.
- Referencia: https://projects.blender.org/blender/blender/pulls/163684
- Pruebas con Blender 4.3.2 (ruta anterior) y OpenGL Mesa/EGL (shader de copia
  de profundidad y pases opaco/masked/additive). La integración de los overlays
  en la GUI de Blender 5.3.1 para Windows requiere una prueba visual allí.

## v0.1.7 — Perfil HLAM y flags manuales

- Nuevo **Render Profile**: HLAM Studio (por defecto), con iluminación
  hemisférica modificada Lambert 1.5 y valores de partida 32/255 Ambient,
  192/255 Shade, luz mundial desde arriba. Legacy 0.1.6 conserva el cálculo
  anterior y sus propios controles de intensidad. Ambos usan los flags manuales.
- Additive en HLAM Studio es fullbright durante el dibujo sin modificar
  la casilla Fullbright del material; se utiliza profundidad sin escrituras.
  Backface Culling habilitado por defecto en HLAM, con opción para desactivarlo.
- Chrome HLAM calcula su base cámara-hueso con la cabeza de pose del hueso
  de deformación de mayor peso, o el origen del objeto si no hay hueso;
  Blender no conserva necesariamente el hueso original de cada normal MDL.
  El perfil Legacy usa el mapeo anterior.
- Panel **Material Properties > GoldSrc Material**: casillas Chrome, Additive,
  Transparent (Masked/alpha-test), Flatshade, Fullbright y Mipmaps; todas
  desactivadas por defecto para materiales nuevos. Sin inferencia por nombre
  ni nodos. Los valores explícitos de versiones anteriores se conservan;
  los antiguos valores Auto ahora se interpretan como apagados.
  Chrome y Flatshade son independientes. Read MDL Texture Flags sigue
  siendo opcional y marca/desmarca los seis flags binarios correspondientes.
- Mipmaps: pirámide de promedios de texels en una textura atlas interna,
  seleccionada por tamaño proyectado. La textura original y sus nodos no se
  cambian. Usa nivel más cercano y filtro Nearest/Bilinear del motor;
  no es el filtro trilineal exacto de HLAM ni su método de reescalado.
  Para imágenes de hasta 4 megapíxeles; si la GPU no admite el atlas, vuelve
  al nivel base y escribe un aviso en consola. La primera creación tiene coste.
- Mesh Pass Order: Per Object (HLAM) o Global (anterior). El lector opcional
  Read Bodygroups reconoce nombres exactos y unívocos de submodelos del MDL
  y registra sus índices de bodypart/variante en objetos Blender; el perfil
  HLAM ordena estos submodelos con su índice original y aproxima los no
  identificados por objeto. Marcar Use MDL Default Bodygroups limita el
  dibujo a la variante 0 identificada, sin modificar la visibilidad nativa.
  Para comparar Glass, lee el MDL con el armature seleccionado, activa
  esa opción y compara con HLAM. Desactívala para editar todas las variantes.
  Para cambiar a una variante distinta, desactiva la opción y usa Outliner.
- No se conecta a SourceIO ni intenta deducir flags que el importador no
  conserva. No hay importación automática de MDL, se usa el lector opcional.
- Referencia técnica, implementación independiente: HLAM Modernized
  (moises4863/half-life-asset-manager-modernized, revisión
  2d948324eec59cfa19012c3306213860d07a9ad8), StudioModelRenderer.cpp,
  StudioModelEntity.cpp, Light.hpp y StudioModelFileFormat.hpp.
- Pruebas de regresión en Blender 4.3.2 y shaders OpenGL Mesa/EGL:
  flags manuales, paleta, bodygroups, Lambert, culling, chrome, mipmap y
  orden de pases. La interfaz gráfica y el nuevo atlas GPU de Blender
  no se han validado interactivamente en Windows/Blender 5.3.1.

## v0.1.6 — Restauración del viewport propio

- Desactiva `bl_use_eevee_viewport`: GoldSrc no ofrece el modo Material Preview
  de Eevee. Usa Rendered (N > GoldSrc > Activate GoldSrc Preview), como v0.1.4.
- Conserva `bl_use_shading_nodes_custom = False` para mostrar los nodos estándar
  sin depender de Eevee y mantiene la lectura MDL y las paletas de v0.1.5.
- La barra lateral GoldSrc indica "GoldSrc Rendered" cuando está seleccionado
  el motor y el viewport en modo Rendered.
- Regresión reportada en Blender 5.3.1; pruebas de configuración y activación
  en Blender 4.3.2, sin validación visual de la GUI de 5.3.1.

## v0.1.5 — Materiales nativos y lectura de MDL

- El motor declara `bl_use_shading_nodes_custom = False` para permitir los
  nodos estándar de Blender en el Shader Editor. En v0.1.5 se habilitó el
  Material Preview de Eevee por error; v0.1.6 lo desactiva. No modifica tus
  nodos ni sus conexiones.
- Read MDL Texture Flags captura la selección antes de abrir el explorador,
  también usa la malla/armature activa cuando está deseleccionada.
- En el explorador de MDL: activa **All Matching Scene Materials** si no
  encuentra la selección (busca en la view layer; puede afectar materiales
  compartidos). Por defecto sólo trabaja con la selección/objeto activo.
- Reconoce los nombres con prefijo del importador, p. ej.
  `smiler_smiler.bmp` para `smiler.bmp`, además de coincidencias exactas y
  sufijos .001. No aplica coincidencias ambiguas.
- Opción **Read Embedded Textures** (desactivada por defecto): decodifica
  los índices de 8 bits y paleta RGB de 256 colores del MDL o T.mdl y crea
  una imagen independiente empaquetada en el .blend. La usa sólo en
  GoldSrc Diffuse Override. Para quitarla, limpia ese campo en el panel
  GoldSrc Material. No reemplaza las imágenes ni los nodos originales.
  Las texturas Masked usan transparencia del índice 255 exacto.
- Prueba sugerida: importa smiler.mdl, selecciona la malla, usa Read MDL
  Texture Flags con Read Embedded Textures y compara Rendered (GoldSrc).
  Si aun aparecen franjas, revisa geometría superpuesta, UV y textura
  original. El lector de texturas no puede corregir UV ni z-fighting.
- Pruebas en Blender 4.3.2: selección activa sin seleccionar, selección
  capturada, búsqueda en escena, nodos de imagen disponibles, nombre con
  prefijo, lectura de paleta/filas/alpha, imagen packed y preservación de
  nodos. Falta validación gráfica en Blender 5.3.1 con modelos reales.

## v0.1.4 — Additive y lectura de flags MDL

- Additive por material; mezcla RGB retro sobre el fondo y superficies opacas.
  Los píxeles negros no aportan color. Se dibujan las superficies sólidas primero,
  y las aditivas después, con depth test pero sin escribir profundidad.
- Combina Additive, Chrome, Fullbright, Flatshade y Masked.
- Selecciona la malla importada o su armature en Object Mode. N > GoldSrc >
  Read MDL Texture Flags, y selecciona el MDL compilado que corresponde al modelo.
  También está disponible en Render Properties. Lee únicamente la tabla de texturas,
  incluyendo el T.mdl externo si corresponde. No modifica el archivo MDL.
- Se aplican los flags a materiales seleccionados cuyos nombres de imagen/material
  coinciden de forma no ambigua. Se aceptan sufijos de Blender como .001.
  Los materiales compartidos entre objetos conservan su naturaleza compartida;
  si necesitas independencia, duplica el material primero.
- Ajuste manual: Material Properties > GoldSrc Material > Additive.
  Fullbright opcional si el original tiene ese flag. Las texturas Masked sin alpha
  pueden requerir activar manualmente Blue Color Key si usan azul puro.
- La mezcla aditiva se aproxima al comportamiento clásico en RGB de 8 bits,
  no utiliza mezcla físicamente correcta, no simula alpha blending general ni
  orden específico de meshes del motor original. No genera bloom.
- Pruebas: tests/test_flags.py (Blender, flags y orden de pasadas);
  tests/test_glsl_egl.py (OpenGL real, mezcla aditiva). Falta validar
  visualmente en Blender 5.3.1.

## v0.1.3 — Chrome

- Chrome automático si el nombre del material, imagen o archivo contiene chrome.
- Material Properties > GoldSrc Material > Chrome: Auto / Enabled / Disabled.
- Chrome Flatshade activado por defecto, como barney_chrome.bmp de 64x64.
- Las UV de Chrome se generan a partir de la normal evaluada y la orientación
  de la vista; se actualizan al orbitar el modelo. No se alteran las UV reales.
- Aproximación de mapeo esférico en el espacio de cámara: no calcula el vector
  cámara-hueso individual de GoldSrc, ni importa los flags binarios de MDL.
  La orientación y brillo exactos deben compararse con el visor original.
- El efecto necesita una imagen de reflexión cargada en la textura difusa o
  Diffuse Override; no genera reflejos PBR ni sintetiza una textura inexistente.

## v0.1.2 — corrección del espacio de color

- El framebuffer interno sigue usando RGB retro para iluminación y filtrado.
- El shader de presentación convierte los valores sRGB a RGB lineal antes de
  escribir al viewport de Blender, que aplica su propia transformación de pantalla.
- Nuevo selector Color Output: GoldSrc Corrected (por defecto) y Legacy Bright
  (apariencia de v0.1.1). No altera texturas ni gestión de color del proyecto.
- El resultado depende de la configuración de color y luz; la comparación
  exacta con Half-Life Asset Manager requiere la misma pose, ángulo, intensidad,
  dirección de luz y texturas del MDL compilado.

## v0.1.1 — corrección de inicialización

- Firma del constructor RNA compatible con el cambio de Blender 4.4+:
  acepta y reenvía los argumentos al constructor base.
- Eliminado el destructor Python que accedía a un RenderEngine invalidado.
- El framebuffer se libera explícitamente al cambiar el tamaño; la propiedad
  se limpia antes de liberar para evitar intentar reutilizar un framebuffer inválido.
- Se añade una prueba del ciclo de vida del RenderEngine vía un render de prueba
  en Blender 4.3.2 (no convierte el addon en un motor de render final).
- El error de la captura en Blender 5.3.1 queda abordado por el cambio de firma;
  aún se requiere una prueba visual en esa versión.
