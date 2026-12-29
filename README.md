# GoldSrc Viewport Engine — v1.0.0

**Author:** Otakku · GPL-3.0-or-later

[Documentación en español](README.es.md) · [Changelog](CHANGELOG.md)

An independent Blender viewport render engine for previewing retro GoldSrc
studio models during modeling, rigging and animation. No compilation, F12
render or baked materials required to preview an imported mesh.

## Features

- Gouraud-style studio lighting with HLAM Studio and Legacy profiles.
- Per-material Chrome, Additive, Transparent (masked alpha test), Flatshade,
  Fullbright and Mipmaps; manual flags, no guessing by texture name.
- Nearest/bilinear filtering and configurable viewport resolution.
- Optional reading of GoldSrc IDST v10 MDL texture flags, original embedded
  indexed textures (256-entry palette, index 255 mask), and matching bodygroups.
- Native overlays respect rendered depth on Blender builds exposing the required
  depth API; additive-only pixels and masked gaps do not occlude the grid.
- Evaluated mesh geometry, including armature deformation and animation.
- Non-destructive preview: normal shader nodes, UVs, weights and textures remain
  intact. Optional MDL reading updates GoldSrc properties and can create packed
  diffuse overrides, not overwrite the source texture file.

## Install and use

1. Open **Edit > Preferences > Add-ons**, then choose **Install from Disk** from
   the upper-right menu. Select the extension ZIP without extracting it and enable it.
2. Import your SMD or MDL with your usual importer. The extension is not an importer.
3. Open the viewport sidebar with **N > GoldSrc > Activate GoldSrc Preview**.
   Alternatively select **GoldSrc Preview** in Render Properties and use **Z > Rendered**.
4. Edit the viewport settings in **Render Properties > GoldSrc Preview**.
5. Select a mesh and open **Material Properties > GoldSrc Material**. Tick
   individual flags as needed. Use **Diffuse Override** if the image cannot be
   found in the standard shader nodes.
6. To return to normal Blender rendering, select Eevee, Cycles or Workbench,
   or switch the viewport to Solid.

### Optional MDL flags and indexed textures

Select the imported mesh or its armature, choose **Read MDL Texture Flags**,
then select the matching compiled MDL. The optional **Read Embedded Textures**
checkbox decodes the actual 8-bit indexed pixels with their original palette
into separate packed diffuse overrides. It preserves the exact index-255 mask
for masked textures. **Read Bodygroups** records unambiguous bodypart matches;
enable **Use MDL Default Bodygroups** to preview only the identified default
variants. This is optional, not required for manually configured SMD models.
**All Matching Scene Materials** broadens matching beyond the selection and may
affect shared materials. Check the report for unmatched materials.

### Material flags

The controls below are found in **Material Properties > GoldSrc Material** and are applied independently to each material. They do not replace Blender shader nodes.

![GoldSrc material settings — illustrated control guide](material-options.png)

![Comparison of material flags, texture sampling and indexed colors](material-effects.png)

The first image is an illustrated control guide, not a Blender screenshot. The effect examples use original test geometry and the engine's shader in an OpenGL test harness; the palette example is illustrative, not a capture from Half-Life.

| Flag | Effect |
| --- | --- |
| Chrome | Camera-/bone-relative normal-based chrome mapping |
| Additive | Adds RGB to the background; black adds nothing |
| Transparent | Masked alpha test, not general alpha blending or glass refraction |
| Flatshade | Constant studio lighting, not a mesh normal modification |
| Fullbright | Bypasses studio lighting |
| Mipmaps | Generated texture pyramid to reduce distant texture aliasing |

Use **Alpha Cutoff** for masked materials. **Blue Color Key** is an optional
approximation for imported BMPs whose original palette index is no longer
available; leave it off when blue is meant to be visible.

## Compatibility and validation

Target: **Blender 5.3.1 on Windows**. Minimum version in the manifest: Blender
4.3.0; older builds without the viewport depth API retain the previous
color-only viewport path. The user reported successful visual checks of the
features listed above in v0.1.8 on Blender 5.3.1. v1.0.0 preserves that code
apart from the version metadata.

Automated background integration tests use Blender 4.3.2, and separate GLSL
rasterization tests use OpenGL Mesa/EGL on Linux. These tests do not guarantee
identical output on all GPU drivers or Blender backends (Vulkan/Metal).

## Known limitations

- Independent approximation of GoldSrc studio-model rendering, not Valve's
  original engine. No BSP lighting, lightmaps, dynamic game lights, shadows,
  fog, particles or final camera rendering.
- Existing indexed texture colors can be displayed and embedded palettes decoded.
  Arbitrary RGB images are **not** automatically quantized to a new 256-color palette.
- Mipmaps are an internal averaged atlas with nearest mip level selection,
  not exact hardware trilinear mipmapping; limited to 4-megapixel source images,
  with a base-level fallback if GPU creation fails.
- Complex shader networks, custom mapping, and secondary UVs are not reproduced.
  The viewport reads simple diffuse image connections or the explicit override.
- Chrome bone association uses Blender's dominant deform weight where available;
  exact original MDL normal-bone associations may not survive import.
- Overlays are drawn after color; grid lines may appear on top of additive
  effects rather than blend into them. On older Blender versions they may be
  occluded by Blender's native depth pass.
- Designed for low-poly assets; high-poly performance has not been benchmarked.
- The Smiler texture/UV aliasing seen in both Eevee and the custom renderer has
  not been diagnosed conclusively; no importer changes are included.

## Source and tests

The complete implementation is in `__init__.py`. Extract to a directory named
`goldsrc_viewport_engine` and run the following from that directory:

```sh
blender -b --factory-startup --python-exit-code 1 --python tests/test_geometry.py
blender -b --factory-startup --python-exit-code 1 --python tests/test_flags.py
blender -b --factory-startup --python-exit-code 1 --python tests/test_lifecycle.py
blender -b --factory-startup --python-exit-code 1 --python tests/test_viewport_mode.py
python tests/test_glsl_egl.py
```

The last test needs Linux/OpenGL/EGL (Mesa). See [CHANGELOG.md](CHANGELOG.md)
for earlier development history and technical references.

## Credits

Otakku. Independent implementation informed by the public source of
[Half-Life Asset Manager Modernized](https://github.com/moises4863/half-life-asset-manager-modernized)
(revision 2d948324eec59cfa19012c3306213860d07a9ad8) and Blender's external renderer API.
No Valve game assets, executable engine code or external runtime dependencies
are distributed. Not affiliated with Valve or the Blender Foundation.

License: [GPL-3.0-or-later](LICENSE).
