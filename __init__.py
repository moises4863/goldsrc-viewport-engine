"""GoldSrc-style viewport rendering, independent implementation."""
import bpy
import gpu
import numpy as np
import os
import json
import re
import struct
from pathlib import Path
from bpy_extras.io_utils import ImportHelper
from mathutils import Vector
from gpu_extras.batch import batch_for_shader

ENGINE = "OTAKKU_GOLDSRC_PREVIEW"
# Introduced in Blender's external render engine API after 4.3.
# Test capabilities rather than relying on the application's version string.
HAS_VIEWPORT_DEPTH = (
    "bl_write_viewport_depth" in bpy.types.RenderEngine.bl_rna.properties
    and hasattr(gpu.types.GPUShaderCreateInfo, "depth_write")
)
bl_info = {
    "name": "GoldSrc Viewport Engine", "author": "Otakku",
    "version": (1, 0, 0), "blender": (4, 3, 0),
    "location": "Render Engine > GoldSrc Preview",
    "description": "Real-time retro studio-model preview",
    "category": "Render",
}

# The vertex shader evaluates lighting per corner, not per fragment (Gouraud).
VERT = """
void main() {
    gl_Position = viewProjection * vec4(position, 1.0);
    vec3 n = normalize(normal);
    float facing = clamp(dot(n, lightDirection), -1.0, 1.0);
    float l = (flags & 3) == 1 ? 1.0 :
              ((flags & 3) == 2 ? clamp(ambient + shade * 0.8, 0.0, 1.0) :
               clamp(ambient + shade * (0.5 + 0.5 * facing), 0.0, 1.0));
    bool hlam = (flags & 1024) != 0;
    if (hlam && (flags & 3) == 0) {
        // HLAM's modified hemisphere, with lightDirection pointing toward the light.
        float atten = max(0.0, (0.5 - facing) / 1.5);
        l = clamp(ambient + shade * (1.0 - atten), 0.0, 1.0);
    }
    illumination = l;
    if ((flags & 512) != 0) {
        // Retro sphere mapping from the evaluated world normal. Projection
        // rows give camera horizontal/vertical axes for centered views.
        vec3 right = normalize(vec3(viewProjection[0][0], viewProjection[1][0], viewProjection[2][0]));
        vec3 up = normalize(vec3(viewProjection[0][1], viewProjection[1][1], viewProjection[2][1]));
        if (hlam) {
            // Camera-to-bone basis. The imported image has bottom-up V.
            vec3 d = boneOrigin - cameraPosition.xyz;
            vec3 tangent = cross(d, right);
            if (dot(tangent, tangent) > 1e-16) {
                vec3 cu = normalize(tangent);
                vec3 cr = normalize(cross(normalize(d), cu));
                texCoord = clamp(0.5 + 0.5 * vec2(dot(n, cr), dot(n, cu)), 0.0, 1.0);
            } else {
                texCoord = clamp(vec2(0.5 - 0.5 * dot(n, right),
                                      0.5 - 0.5 * dot(n, up)), 0.0, 1.0);
            }
        } else {
            texCoord = clamp(vec2(0.5 - 0.5 * dot(n, right),
                                  0.5 + 0.5 * dot(n, up)), 0.0, 1.0);
        }
    } else {
        texCoord = uv;
    }
}
"""
FRAG = """
vec3 srgb(vec3 x) {
    x = max(x, vec3(0.0));
    return mix(12.92*x, 1.055*pow(x, vec3(1.0/2.4))-0.055,
               step(vec3(0.0031308), x));
}
vec4 rawPixel(ivec2 p, ivec2 size, int offsetY) {
    ivec2 wrapped = ((p % size) + size) % size;
    vec4 c = texelFetch(diffuseTexture, wrapped + ivec2(0, offsetY), 0);
    // Blender provides scene-linear, premultiplied alpha image textures.
    if ((flags & 256) != 0 && c.a > 0.00001) c.rgb /= c.a;
    if ((flags & 128) != 0) c.rgb = srgb(c.rgb);
    return c;
}
bool isMask(vec4 c) {
    return c.a < alphaCutoff ||
           ((flags & 64) != 0 && c.b > 0.90 && c.r < 0.08 && c.g < 0.08);
}
vec4 pixel(ivec2 p, ivec2 size, int offsetY) {
    vec4 c = rawPixel(p, size, offsetY);
    if ((flags & 32) != 0 && isMask(c)) return vec4(0.0);
    return vec4(c.rgb, 1.0);
}
void main() {
    // Blender's imported mesh winding is CCW (unlike studio MDL strips).
    if ((flags & 2048) != 0 && !gl_FrontFacing) discard;
    vec4 base = vec4(srgb(max(baseColor.rgb, vec3(0.0))), 1.0);
    if ((flags & 4) != 0) {
        ivec2 size = textureSize(diffuseTexture, 0);
        int offsetY = 0;
        if ((flags & 4096) != 0) {
            size.y = int(baseColor.a);
            vec2 dx = dFdx(texCoord) * vec2(size);
            vec2 dy = dFdy(texCoord) * vec2(size);
            float footprint = max(length(dx), length(dy));
            int lod = int(clamp(floor(log2(max(1.0, footprint)) + 0.5), 0.0, 16.0));
            for (int level = 0; level < lod && (size.x > 1 || size.y > 1); ++level) {
                offsetY += size.y;
                size = max(size / 2, ivec2(1));
            }
        }
        vec2 coord = (flags & 512) != 0 ?
            clamp(texCoord * vec2(size), vec2(0.5), vec2(size) - vec2(0.5)) :
            fract(texCoord) * vec2(size);
        if ((flags & 16) == 0) {
            base = pixel(ivec2(floor(coord)), size, offsetY);
        } else {
            vec2 p = coord - vec2(0.5);
            ivec2 i = ivec2(floor(p));
            vec2 f = fract(p);
            base = mix(mix(pixel(i, size, offsetY), pixel(i+ivec2(1,0), size, offsetY), f.x),
                       mix(pixel(i+ivec2(0,1), size, offsetY), pixel(i+ivec2(1,1), size, offsetY), f.x),
                       f.y);
            if ((flags & 32) != 0 && base.a > 0.00001) base.rgb /= base.a;
        }
    }
    if ((flags & 32) != 0 && base.a < alphaCutoff) discard;
    fragColor = vec4(clamp(base.rgb * illumination, 0.0, 1.0), 1.0);
}
"""
BLIT_VERT = """
void main() { gl_Position = vec4(position, 0.0, 1.0); texCoord = uv; }
"""
BLIT_FRAG = """
void main() {
    ivec2 size = textureSize(sourceTexture, 0);
    ivec2 p = clamp(ivec2(texCoord*vec2(size)), ivec2(0), size-ivec2(1));
    vec4 c = texelFetch(sourceTexture, p, 0);
    // The private framebuffer contains retro display-referred RGB. Blender's
    // viewport expects linear RGB and applies the display transfer itself.
    // Reverse the sRGB transfer here to avoid a second gamma encoding.
    if (linearOutput == 1) {
        c.rgb = mix(c.rgb / 12.92,
                    pow((c.rgb + 0.055) / 1.055, vec3(2.4)),
                    step(vec3(0.04045), c.rgb));
    }
    fragColor = c;
}
"""

# Identical RGB transfer; also forward the exact private depth at the same
# texel. The clear value (1) survives additive-only and masked-out pixels.
BLIT_FRAG_DEPTH = BLIT_FRAG.replace(
    "fragColor = c;", "fragColor = c; gl_FragDepth = texelFetch(sourceDepth, p, 0).r;"
)


class PreviewTarget:
    """Private RGBA8 target with sampleable depth and explicit ownership."""
    def __init__(self, width, height):
        self.width, self.height = width, height
        self.texture_color = gpu.types.GPUTexture((width, height), format='RGBA8')
        self.texture_depth = gpu.types.GPUTexture(
            (width, height), format='DEPTH_COMPONENT24')
        self.framebuffer = gpu.types.GPUFrameBuffer(
            depth_slot=self.texture_depth, color_slots=self.texture_color)

    def bind(self):
        return self.framebuffer.bind()

    def free(self):
        # Drop the framebuffer reference before its attachments.
        self.framebuffer = None
        self.texture_depth = None
        self.texture_color = None


def make_shaders():
    varying = gpu.types.GPUStageInterfaceInfo("goldsrc_varyings")
    varying.smooth('VEC2', "texCoord")
    varying.smooth('FLOAT', "illumination")
    info = gpu.types.GPUShaderCreateInfo()
    info.vertex_in(0, 'VEC3', 'position')
    info.vertex_in(1, 'VEC3', 'normal')
    info.vertex_in(2, 'VEC2', 'uv')
    info.vertex_in(3, 'VEC3', 'boneOrigin')
    info.vertex_out(varying)
    info.fragment_out(0, 'VEC4', 'fragColor')
    info.push_constant('MAT4', 'viewProjection')
    info.push_constant('VEC4', 'baseColor')
    info.push_constant('VEC4', 'cameraPosition')
    info.push_constant('VEC3', 'lightDirection')
    for name in ('ambient', 'shade', 'alphaCutoff'):
        info.push_constant('FLOAT', name)
    info.push_constant('INT', "flags")
    info.sampler(0, 'FLOAT_2D', 'diffuseTexture')
    info.vertex_source(VERT)
    info.fragment_source(FRAG)
    mesh_shader = gpu.shader.create_from_info(info)

    v = gpu.types.GPUStageInterfaceInfo("goldsrc_blit_varyings")
    v.smooth('VEC2', 'texCoord')
    i = gpu.types.GPUShaderCreateInfo()
    i.vertex_in(0, 'VEC2', 'position')
    i.vertex_in(1, 'VEC2', 'uv')
    i.vertex_out(v)
    i.fragment_out(0, 'VEC4', 'fragColor')
    i.sampler(0, 'FLOAT_2D', 'sourceTexture')
    i.push_constant('INT', 'linearOutput')
    i.vertex_source(BLIT_VERT)
    if HAS_VIEWPORT_DEPTH:
        i.sampler(1, 'FLOAT_2D', 'sourceDepth')
        i.depth_write('ANY')
        i.fragment_source(BLIT_FRAG_DEPTH)
    else:
        i.fragment_source(BLIT_FRAG)
    blit_shader = gpu.shader.create_from_info(i)
    return mesh_shader, blit_shader


def changed(self, context):
    # Request a redraw without changing any material or scene geometry.
    if context and context.screen:
        for area in context.screen.areas:
            if area.type == 'VIEW_3D':
                area.tag_redraw()


class GoldSrcSettings(bpy.types.PropertyGroup):
    profile: bpy.props.EnumProperty(name="Render Profile", items=[
        ('HLAM', "HLAM Studio", "Model viewer illumination, chrome, fullbright additive and optional culling"),
        ('LEGACY', "Legacy 0.1.6", "Previous approximate lighting, chrome and global additive passes"),
    ], default='HLAM', update=changed)
    hlam_ambient: bpy.props.FloatProperty(name="Ambient", default=32/255, min=0, max=1, update=changed)
    hlam_shade: bpy.props.FloatProperty(name="Shade", default=192/255, min=0, max=1, update=changed)
    hlam_light_space: bpy.props.EnumProperty(name="Light Direction", items=[
        ('WORLD', "World (HLAM)", "Fixed light from above, the viewer default"),
        ('VIEW', "Model Viewer", "Light follows the viewport camera"),
    ], default='WORLD', update=changed)
    cull_backfaces: bpy.props.BoolProperty(name="Backface Culling", default=True,
        description="Draw only the front of surfaces in HLAM Studio profile", update=changed)
    mdl_default_bodygroups: bpy.props.BoolProperty(name="Use MDL Default Bodygroups", default=False,
        description="Preview only variant 0 of each identified MDL bodypart, without hiding or changing Blender objects", update=changed)
    pass_order: bpy.props.EnumProperty(name="Mesh Pass Order", items=[
        ('OBJECT', "Per Object (HLAM)", "Opaque then additive per mesh object, approximating a studio bodypart"),
        ('GLOBAL', "Global", "All opaque geometry before all additive geometry"),
    ], default='OBJECT', update=changed)
    filtering: bpy.props.EnumProperty(name="Texture Filter", items=[
        ('LINEAR', "Bilinear", "Smooth texture filtering"),
        ('NEAREST', "Nearest", "Sharp pixels without smoothing"),
    ], default='LINEAR', update=changed)
    color_output: bpy.props.EnumProperty(name="Color Output", items=[
        ('CORRECTED', "GoldSrc Corrected", "Convert retro RGB to scene-linear for Blender viewport display"),
        ('LEGACY', "Legacy Bright", "Keep the brighter appearance of version 0.1.1 for comparison"),
    ], default='CORRECTED', update=changed)
    lighting: bpy.props.EnumProperty(name="Lighting", items=[
        ('STUDIO', "Studio", "Gouraud ambient and directional lighting"),
        ('FULLBRIGHT', "Fullbright", "Texture colors without shading"),
    ], default='STUDIO', update=changed)
    light_space: bpy.props.EnumProperty(name="Light Direction", items=[
        ('VIEW', "Model Viewer", "Light follows the viewport camera"),
        ('WORLD', "World", "Fixed light direction in world space"),
    ], default='VIEW', update=changed)
    ambient: bpy.props.FloatProperty(name="Ambient", default=0.35, min=0, max=1, update=changed)
    shade: bpy.props.FloatProperty(name="Shade", default=0.65, min=0, max=1, update=changed)
    resolution: bpy.props.EnumProperty(name="Viewport Resolution", items=[
        ('100', "Full", "Native resolution"),
        ('50', "Half", "Half resolution, pixel-scaled"),
        ('25', "Quarter", "Quarter resolution, pixel-scaled"),
    ], default='100', update=changed)
    background: bpy.props.FloatVectorProperty(name="Background", subtype='COLOR_GAMMA',
        size=3, min=0, max=1, default=(0.19, 0.19, 0.19), update=changed)


class GoldSrcMaterial(bpy.types.PropertyGroup):
    texture: bpy.props.PointerProperty(name="Diffuse Override", type=bpy.types.Image, update=changed)
    surface: bpy.props.EnumProperty(name="Surface", items=[
        ('AUTO', "Auto", "Legacy value; treated as disabled"),
        ('OPAQUE', "Opaque", "Ignore image transparency"),
        ('MASKED', "Masked", "Alpha test instead of blending"),
    ], default='OPAQUE', update=changed)
    transparent: bpy.props.BoolProperty(name="Transparent", description="GoldSrc masked alpha-test; not glass/additive blending",
        get=lambda self: self.surface == 'MASKED',
        set=lambda self, value: setattr(self, 'surface', 'MASKED' if value else 'OPAQUE'), update=changed)
    blue_key: bpy.props.BoolProperty(name="Blue Color Key", default=False,
        description="Approximate legacy BMP index-255 masks using pure blue; enable only if blue really is transparent", update=changed)
    alpha_cutoff: bpy.props.FloatProperty(name="Alpha Cutoff", default=0.5, min=0, max=1, update=changed)
    additive: bpy.props.BoolProperty(name="Additive", default=False,
        description="Add texture color to the background; HLAM profile bypasses lighting, black adds nothing", update=changed)
    fullbright: bpy.props.BoolProperty(name="Fullbright", default=False, update=changed)
    chrome: bpy.props.EnumProperty(name="Chrome", items=[
        ('AUTO', "Auto", "Legacy value; treated as disabled"),
        ('ON', "Enabled", "Generate chrome UVs from the normal and camera orientation"),
        ('OFF', "Disabled", "Always use the mesh UVs"),
    ], default='OFF', update=changed)
    chrome_flag: bpy.props.BoolProperty(name="Chrome", description="Explicitly enable GoldSrc chrome mapping",
        get=lambda self: self.chrome == 'ON',
        set=lambda self, value: setattr(self, 'chrome', 'ON' if value else 'OFF'), update=changed)
    mipmaps: bpy.props.BoolProperty(name="Mipmaps", default=False, update=changed,
        description="Use a generated texture pyramid for distant surfaces")
    chrome_flatshade: bpy.props.BoolProperty(name="Chrome Flatshade", default=True,
        description="Apply the classic constant studio lighting to chrome materials", update=changed)
    flatshade: bpy.props.BoolProperty(name="Flatshade", default=False,
        description="Constant studio brightness, independent of vertex normal", update=changed)


def find_diffuse(material, use_override=True):
    """Resolve an imported simple Base Color texture; never alter the node tree."""
    if not material:
        return None
    override = material.goldsrc_preview_material.texture
    if override and use_override:
        return override
    if not material.use_nodes or not material.node_tree:
        return None
    nodes = material.node_tree.nodes
    output = next((n for n in nodes if n.type == 'OUTPUT_MATERIAL' and n.is_active_output), None)
    def upstream(socket, seen):
        if not socket or not socket.is_linked:
            return None
        node = socket.links[0].from_node
        key = node.as_pointer()
        if key in seen:
            return None
        seen.add(key)
        if node.type == 'TEX_IMAGE':
            return node.image
        if node.type == 'BSDF_PRINCIPLED':
            return upstream(node.inputs.get("Base Color"), seen)
        if node.type in {'BSDF_DIFFUSE', 'EMISSION'}:
            return upstream(node.inputs.get("Color"), seen)
        if node.type == 'REROUTE':
            return upstream(node.inputs[0], seen)
        return None
    image = upstream(output.inputs.get("Surface"), set()) if output else None
    if image:
        return image
    # Avoid silently choosing a normal/roughness texture from a complex material.
    images = [n.image for n in nodes if n.type == 'TEX_IMAGE' and n.image
              and not n.image.colorspace_settings.is_data]
    unique = list(dict.fromkeys(images))
    return unique[0] if len(unique) == 1 else None


def chrome_enabled(material, image=None):
    # No guesses based on texture names, shader nodes or importer.
    return bool(material and material.goldsrc_preview_material.chrome == 'ON')


def material_color(material):
    if not material:
        return (0.48, 0.48, 0.48, 1.0)
    if material.use_nodes and material.node_tree:
        node = next((n for n in material.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
        if node:
            return tuple(node.inputs["Base Color"].default_value)
    return tuple(material.diffuse_color)


def mesh_arrays(mesh, matrix, bone_origins=None):
    """Build expanded triangles in world space, with loop-level UVs/normals."""
    mesh.calc_loop_triangles()
    count = len(mesh.loop_triangles)
    if count == 0:
        return []
    coords = np.empty(len(mesh.vertices)*3, dtype=np.float32)
    mesh.vertices.foreach_get("co", coords)
    coords = coords.reshape(-1,3)
    transform = np.asarray(matrix, dtype=np.float32)
    coords = coords @ transform[:3,:3].T + transform[:3,3]
    normal_matrix = np.asarray(matrix.to_3x3().inverted_safe().transposed(), dtype=np.float32)
    normals = np.empty(len(mesh.loops)*3, dtype=np.float32)
    mesh.corner_normals.foreach_get("vector", normals)
    normals = normals.reshape(-1,3) @ normal_matrix.T
    lengths = np.linalg.norm(normals, axis=1)
    normals /= np.maximum(lengths[:,None], 1e-12)
    degenerate = lengths < 1e-12
    normals[degenerate] = (0,0,1)
    uv = np.zeros((len(mesh.loops),2), dtype=np.float32)
    if mesh.uv_layers.active:
        mesh.uv_layers.active.uv.foreach_get("vector", uv.ravel())
    verts = np.empty(count*3, dtype=np.int32)
    loops = np.empty(count*3, dtype=np.int32)
    indices = np.empty(count, dtype=np.int32)
    mesh.loop_triangles.foreach_get("vertices", verts)
    mesh.loop_triangles.foreach_get("loops", loops)
    mesh.loop_triangles.foreach_get("material_index", indices)
    verts, loops = verts.reshape(-1,3), loops.reshape(-1,3)
    if matrix.to_3x3().determinant() < 0:
        # Keep front winding consistent with transformed normals under mirroring.
        verts = verts[:, [0,2,1]]
        loops = loops[:, [0,2,1]]
    if bone_origins is None:
        bone_origins = np.broadcast_to(transform[:3,3], (len(mesh.vertices),3))
    groups = []
    for slot in np.unique(indices):
        use = indices == slot
        vi, li = verts[use].ravel(), loops[use].ravel()
        groups.append((int(slot), {
            "position": np.ascontiguousarray(coords[vi]),
            "normal": np.ascontiguousarray(normals[li]),
            "uv": np.ascontiguousarray(uv[li]),
            "boneOrigin": np.ascontiguousarray(bone_origins[vi], dtype=np.float32),
        }))
    return groups


def evaluated_bone_origins(ob, mesh, world, depsgraph):
    """Use strongest deform-bone pose head; object origin for unrigged/unassigned points."""
    origins = np.tile(np.asarray(world.translation, dtype=np.float32), (len(mesh.vertices),1))
    rig = ob.find_armature()
    if not rig or rig.type != 'ARMATURE':
        return origins
    rig = rig.original.evaluated_get(depsgraph)
    delta = world @ ob.matrix_world.inverted_safe()
    bone_world = delta @ rig.matrix_world
    by_group = {}
    for group in ob.vertex_groups:
        pb = rig.pose.bones.get(group.name)
        if pb and pb.bone.use_deform:
            by_group[group.index] = tuple(bone_world @ pb.head)
    if by_group:
        for v in mesh.vertices:
            best = max((g for g in v.groups if g.group in by_group and g.weight > 0),
                       key=lambda g: g.weight, default=None)
            if best is not None:
                origins[v.index] = by_group[best.group]
    return origins


def collect_geometry(depsgraph, context=None):
    data = []
    for instance_index, inst in enumerate(depsgraph.object_instances):
        ob = inst.object
        if ob.type != 'MESH' or not inst.show_self:
            continue
        if context is not None and not inst.is_instance:
            # Respect local view and viewport visibility for ordinary objects.
            if not ob.original.visible_get(view_layer=context.view_layer, viewport=context.space_data):
                continue
        mesh = ob.to_mesh(preserve_all_data_layers=True, depsgraph=depsgraph)
        if mesh is None:
            continue
        try:
            origins = evaluated_bone_origins(ob, mesh, inst.matrix_world, depsgraph)
            for slot, arrays in mesh_arrays(mesh, inst.matrix_world, origins):
                mat = ob.material_slots[slot].material if slot < len(ob.material_slots) else None
                # Keep stable original datablock references for the UI renderer.
                if mat:
                    mat = mat.original
                original = ob.original
                try:
                    body = int(original.get("goldsrc_mdl_bodypart", -1))
                    variant = int(original.get("goldsrc_mdl_variant", -1))
                except (ValueError, TypeError):
                    body = variant = -1
                rig = original.find_armature()
                root = rig.name if rig else str(original.get("goldsrc_mdl_group", ""))
                data.append((mat, arrays, (instance_index, body, variant, root)))
        finally:
            ob.to_mesh_clear()
    return data


def mip_atlas(rgba):
    """Generate a deterministic box-filter mip pyramid, stacked in one RGBA image."""
    height, width, _ = rgba.shape
    levels = [np.ascontiguousarray(rgba, dtype=np.float32)]
    while max(levels[-1].shape[:2]) > 1:
        prev = levels[-1]
        h, w = prev.shape[:2]
        # Average 2x2 blocks. Odd edges are included through area bins.
        nh, nw = max(1,h//2), max(1,w//2)
        y = np.arange(nh)*h//nh
        x = np.arange(nw)*w//nw
        cy = np.diff(np.append(y,h))
        cx = np.diff(np.append(x,w))
        accum = np.add.reduceat(np.add.reduceat(prev, y, axis=0), x, axis=1)
        levels.append(np.asarray(accum / (cy[:,None,None]*cx[None,:,None]), dtype=np.float32))
    atlas = np.zeros((sum(a.shape[0] for a in levels), width, 4), dtype=np.float32)
    offset = 0
    for a in levels:
        h,w = a.shape[:2]
        atlas[offset:offset+h,:w] = a
        offset += h
    return atlas


def build_mip_texture(image, masked, blue_key):
    width,height = image.size
    if min(width,height) <= 0 or width*height > 4_194_304 or len(image.pixels) != width*height*4:
        raise ValueError("Image size unsupported for mipmaps")
    rgba = np.empty(width*height*4, dtype=np.float32)
    image.pixels.foreach_get(rgba)
    rgba = rgba.reshape(height,width,4)
    if image.alpha_mode == 'PREMUL':
        a = rgba[...,3:4]
        rgba[...,:3] = np.divide(rgba[...,:3], a, out=np.zeros_like(rgba[...,:3]), where=a>1e-6)
    # Byte-backed Blender images expose encoded bytes; float images expose linear values.
    if image.is_float and not image.colorspace_settings.is_data:
        rgb = np.maximum(rgba[...,:3],0)
        rgba[...,:3] = np.where(rgb <= 0.0031308, 12.92*rgb, 1.055*rgb**(1/2.4)-0.055)
    if masked and blue_key:
        rgb = rgba[...,:3]
        rgba[...,3][(rgb[...,2]>.9)&(rgb[...,0]<.08)&(rgb[...,1]<.08)] = 0
    atlas = mip_atlas(rgba)
    data = gpu.types.Buffer('FLOAT', atlas.size, np.ascontiguousarray(atlas.ravel()))
    return gpu.types.GPUTexture((atlas.shape[1],atlas.shape[0]), format='RGBA8', data=data)


class GoldSrcEngine(bpy.types.RenderEngine):
    bl_idname = ENGINE
    bl_label = "GoldSrc Preview"
    bl_use_preview = False
    bl_use_postprocess = False
    bl_use_shading_nodes_custom = False
    # Keep the renderer independent: do not offer an Eevee-based Material Preview.
    bl_use_eevee_viewport = False
    if HAS_VIEWPORT_DEPTH:
        # Skip Blender's independent solid depth prepass. The renderer
        # supplies the visible surface depth to the subsequent overlays.
        bl_write_viewport_depth = True

    def __init__(self, *args, **kwargs):
        # Since Blender 4.4, RNA-defined classes receive initialization arguments
        # and must forward them to Blender's base constructor.
        super().__init__(*args, **kwargs)
        self.geometry = None
        self.batches = []
        self.dirty = True
        self.shader = None
        self.blit = None
        self.quad = None
        self.offscreen = None
        self.white = None
        self.last_error = None
        self.mip_cache = {}

    # Do not define __del__: Blender can invalidate the RNA wrapper before
    # Python finalization (or after a failed constructor). GPU Python objects
    # release their resources with their references; resize explicitly frees
    # the previous offscreen while a live GPU context is available.

    def render(self, depsgraph):
        self.report({'ERROR'}, "GoldSrc Preview is viewport-only. Use Rendered shading (Z > Rendered).")

    def view_update(self, context, depsgraph):
        try:
            if any(isinstance(change.id, bpy.types.Image) for change in depsgraph.updates):
                self.mip_cache.clear()
            self.geometry = collect_geometry(depsgraph, context)
            self.dirty = True
            self.last_error = None
        except Exception as exc:
            self._error(exc)

    def _error(self, exc):
        import traceback
        key = str(exc)
        if key != self.last_error:
            traceback.print_exc()
            self.last_error = key
            self.update_stats("GoldSrc Preview", key)

    def _prepare(self, width, height):
        if self.shader is None:
            self.shader, self.blit = make_shaders()
            self.quad = batch_for_shader(self.blit, 'TRI_FAN', {
                "position": [(-1,-1),(1,-1),(1,1),(-1,1)],
                "uv": [(0,0),(1,0),(1,1),(0,1)],
            })
            self.white = gpu.types.GPUTexture((1,1), format='RGBA8',
                data=gpu.types.Buffer('FLOAT', 4, [1.0,1.0,1.0,1.0]))
        if self.offscreen is None or (self.offscreen.width, self.offscreen.height) != (width,height):
            if self.offscreen:
                old = self.offscreen
                self.offscreen = None
                old.free()
            if HAS_VIEWPORT_DEPTH:
                self.offscreen = PreviewTarget(width, height)
            else:
                self.offscreen = gpu.types.GPUOffScreen(width,height,format='RGBA8')
        if self.dirty:
            self.batches = [(mat, batch_for_shader(self.shader, 'TRIS', arrays), group)
                            for mat, arrays, group in (self.geometry or [])]
            self.dirty = False

    def _draw_mesh(self, settings, matrix, light, camera=(0,0,10)):
        shader = self.shader
        shader.bind()
        shader.uniform_float("viewProjection", matrix)
        shader.uniform_float("lightDirection", light)
        shader.uniform_float("cameraPosition", (*camera, 1.0))
        hlam = settings.profile == 'HLAM'
        shader.uniform_float("ambient", settings.hlam_ambient if hlam else settings.ambient)
        shader.uniform_float("shade", settings.hlam_shade if hlam else settings.shade)
        # HLAM sorts within a submodel. A Blender mesh object is our conservative
        # approximation; Global is retained for imports with different splitting.
        groups = {}
        root_order = {}
        for mat, batch, group in self.batches:
            index, part, variant, root = group
            if hlam and settings.mdl_default_bodygroups and variant > 0:
                continue
            key = group if hlam and settings.pass_order == 'OBJECT' else (0,-1,-1,"")
            groups.setdefault(key, []).append((mat, batch))
            if root and part >= 0:
                root_order.setdefault(root, index)
        def group_order(item):
            index, part, _, root = item[0]
            return (root_order.get(root,index), part if part >= 0 else index, index)
        for _, entries in sorted(groups.items(), key=group_order):
            opaque, additive = [], []
            for mat, batch in entries:
                try:
                    is_additive = bool(mat and mat.goldsrc_preview_material.additive)
                except ReferenceError:
                    is_additive = False
                (additive if is_additive else opaque).append((mat, batch))
            if hlam:
                def masked_first(entry):
                    mat = entry[0]
                    try:
                        if mat:
                            ms = mat.goldsrc_preview_material
                            return 0 if ms.surface == 'MASKED' else 1
                    except ReferenceError:
                        pass
                    return 1
                opaque.sort(key=masked_first)
            for draw_pass, layer in ((False, opaque), (True, additive)):
                if not layer:
                    continue
                gpu.state.depth_mask_set(not draw_pass)
                gpu.state.blend_set('ADDITIVE' if draw_pass else 'NONE')
                self._draw_materials(shader, settings, layer)
        gpu.state.blend_set('NONE')
        gpu.state.depth_mask_set(True)

    def _draw_materials(self, shader, settings, entries):
        for mat, batch in entries:
            # Materials can be deleted in between depsgraph synchronization and drawing.
            try:
                ms = mat.goldsrc_preview_material if mat else None
                img = find_diffuse(mat)
                color = material_color(mat)
            except ReferenceError:
                mat, ms, img, color = None, None, None, (0.48,0.48,0.48,1)
            texture = self.white
            if img:
                try:
                    texture = gpu.texture.from_image(img)
                except (RuntimeError, ValueError):
                    img = None
            has_texture = img is not None
            masked = bool(ms and ms.surface == 'MASKED')
            chrome = bool(has_texture and chrome_enabled(mat, img))
            flat = bool(ms and ms.flatshade)
            hlam = settings.profile == 'HLAM'
            fullbright = (settings.lighting == 'FULLBRIGHT' or
                          (ms and (ms.fullbright or (hlam and ms.additive))))
            lighting = 1 if fullbright else (2 if flat else 0)
            use_mips = False
            if img and ms and ms.mipmaps:
                key = (img.as_pointer(), tuple(img.size), img.colorspace_settings.name,
                       img.alpha_mode, masked, ms.blue_key)
                if key not in self.mip_cache:
                    try:
                        # Bound the number of retained GPU atlases in an interactive view.
                        if len(self.mip_cache) >= 16:
                            self.mip_cache.clear()
                        self.mip_cache[key] = build_mip_texture(img, masked, ms.blue_key)
                    except (RuntimeError, ValueError, MemoryError, TypeError, SystemError) as exc:
                        print(f"GoldSrc mipmaps fallback for {img.name}: {exc}")
                        self.mip_cache[key] = None
                mip_texture = self.mip_cache[key]
                if mip_texture is not None:
                    texture = mip_texture
                    use_mips = True
                    color = (*color[:3], float(img.size[1]))
            flags = (lighting | (4 if has_texture else 0)
                     | (16 if settings.filtering == 'LINEAR' else 0)
                     | (32 if masked else 0)
                     | (64 if ms and ms.blue_key and not use_mips else 0)
                     | (128 if img and not use_mips and not img.colorspace_settings.is_data else 0)
                     | (256 if img and not use_mips and img.alpha_mode == 'PREMUL' else 0)
                     | (512 if chrome else 0)
                     | (1024 if hlam else 0)
                     | (2048 if hlam and settings.cull_backfaces else 0)
                     | (4096 if use_mips else 0))
            shader.uniform_int("flags", flags)
            shader.uniform_float("alphaCutoff", ms.alpha_cutoff if ms else 0.5)
            shader.uniform_float("baseColor", color)
            shader.uniform_sampler("diffuseTexture", texture)
            batch.draw(shader)

    def view_draw(self, context, depsgraph):
        if context.region.width <= 0 or context.region.height <= 0:
            return
        settings = depsgraph.scene_eval.original.goldsrc_preview_settings
        width = max(1, context.region.width * int(settings.resolution)//100)
        height = max(1, context.region.height * int(settings.resolution)//100)
        region = context.region_data
        if region is None:
            return
        old_depth = gpu.state.depth_test_get()
        old_mask = gpu.state.depth_mask_get()
        old_blend = gpu.state.blend_get()
        old_viewport = gpu.state.viewport_get()
        try:
            if self.geometry is None:
                self.geometry = collect_geometry(depsgraph, context)
            self._prepare(width, height)
            hlam = settings.profile == 'HLAM'
            inv_view = region.view_matrix.inverted()
            camera = inv_view.translation
            if hlam:
                light = Vector((0,0,1))
                if settings.hlam_light_space == 'VIEW':
                    light = inv_view.to_3x3() @ light
            else:
                light = Vector((-0.45,0.55,1.0)).normalized()
                if settings.light_space == 'VIEW':
                    light = inv_view.to_3x3() @ light
                else:
                    light = Vector((-0.45,-0.55,1.0)).normalized()
            with self.offscreen.bind():
                framebuffer = gpu.state.active_framebuffer_get()
                framebuffer.clear(color=(*settings.background,1), depth=1.0)
                gpu.state.viewport_set(0,0,width,height)
                gpu.state.depth_test_set('LESS_EQUAL')
                gpu.state.depth_mask_set(True)
                gpu.state.blend_set('NONE')
                self._draw_mesh(settings, region.perspective_matrix, light.normalized(), camera)
            gpu.state.viewport_set(*old_viewport)
            # The full screen pass copies both targets on supported Blender
            # versions. On older versions retain the previous color-only path.
            gpu.state.depth_test_set('ALWAYS' if HAS_VIEWPORT_DEPTH else 'NONE')
            gpu.state.depth_mask_set(HAS_VIEWPORT_DEPTH)
            gpu.state.blend_set('NONE')
            self.blit.bind()
            self.blit.uniform_sampler("sourceTexture", self.offscreen.texture_color)
            if HAS_VIEWPORT_DEPTH:
                self.blit.uniform_sampler("sourceDepth", self.offscreen.texture_depth)
            self.blit.uniform_int("linearOutput", int(settings.color_output == 'CORRECTED'))
            self.quad.draw(self.blit)
            self.last_error = None
        except Exception as exc:
            self._error(exc)
        finally:
            gpu.state.viewport_set(*old_viewport)
            gpu.state.depth_test_set(old_depth)
            gpu.state.depth_mask_set(old_mask)
            gpu.state.blend_set(old_blend)


class GOLDSRC_PT_render(bpy.types.Panel):
    bl_label = "GoldSrc Preview"
    bl_space_type = 'PROPERTIES'
    bl_region_type = 'WINDOW'
    bl_context = 'render'
    COMPAT_ENGINES = {ENGINE}
    @classmethod
    def poll(cls, context):
        return context.engine == ENGINE
    def draw(self, context):
        settings = context.scene.goldsrc_preview_settings
        layout = self.layout
        layout.prop(settings, "profile")
        layout.prop(settings, "filtering")
        layout.prop(settings, "color_output")
        layout.prop(settings, "lighting")
        col = layout.column()
        col.enabled = settings.lighting == 'STUDIO'
        if settings.profile == 'HLAM':
            col.prop(settings, "hlam_light_space")
            col.prop(settings, "hlam_ambient", slider=True)
            col.prop(settings, "hlam_shade", slider=True)
            layout.prop(settings, "cull_backfaces")
            layout.prop(settings, "pass_order")
            layout.prop(settings, "mdl_default_bodygroups")
        else:
            col.prop(settings, "light_space")
            col.prop(settings, "ambient", slider=True)
            col.prop(settings, "shade", slider=True)
        layout.prop(settings, "resolution")
        layout.prop(settings, "background")
        layout.operator("goldsrc.load_mdl_flags", icon='FILE_FOLDER')
        layout.label(text="Viewport only: Z > Rendered", icon='INFO')


class GOLDSRC_PT_material(bpy.types.Panel):
    bl_label = "GoldSrc Material"
    bl_space_type = 'PROPERTIES'
    bl_region_type = 'WINDOW'
    bl_context = 'material'
    COMPAT_ENGINES = {ENGINE}
    @classmethod
    def poll(cls, context):
        return context.engine == ENGINE and context.material is not None
    def draw(self, context):
        mat = context.material
        settings = mat.goldsrc_preview_material
        layout = self.layout
        layout.template_ID(settings, "texture", open="image.open")
        img = find_diffuse(mat)
        layout.label(text="Diffuse: " + (img.name if img else "Material color"))
        layout.prop(settings, "chrome_flag")
        layout.prop(settings, "additive")
        layout.prop(settings, "transparent")
        layout.prop(settings, "flatshade")
        layout.prop(settings, "fullbright")
        layout.prop(settings, "mipmaps")
        if settings.transparent:
            layout.prop(settings, "alpha_cutoff")
            layout.prop(settings, "blue_key")


def _read_mdl_table(path):
    """Return validated directory entries, including embedded-data addresses."""
    with open(path, "rb") as stream:
        header = stream.read(244)
        if len(header) < 244 or header[:4] != b"IDST" or struct.unpack_from("<i", header, 4)[0] != 10:
            raise ValueError("Not a GoldSrc IDST v10 model")
        length = struct.unpack_from("<i", header, 72)[0]
        count, offset = struct.unpack_from("<ii", header, 180)
        if length < 244 or length > os.fstat(stream.fileno()).st_size or not 0 <= count <= 4096:
            raise ValueError("Invalid MDL header")
        if count == 0:
            return []
        if offset < 244 or offset + count * 80 > length:
            raise ValueError("Invalid MDL texture table")
        stream.seek(offset)
        data = stream.read(count * 80)
        if len(data) != count * 80:
            raise ValueError("Incomplete MDL texture table")
        result = []
        for i in range(count):
            name, flags, width, height, index = struct.unpack_from("<64sIiii", data, i*80)
            result.append((name.split(b"\0",1)[0].decode("cp1252", errors="replace"),
                           flags, width, height, index, length, offset + count * 80))
        return result


def read_mdl_directory(path):
    path = Path(path)
    rows = _read_mdl_table(path)
    if not rows:
        companion = path.with_name(path.stem + "T" + path.suffix)
        if not companion.exists():
            companion = next((p for p in path.parent.iterdir()
                              if p.name.lower() == companion.name.lower()), companion)
        if companion.exists():
            path = companion
            rows = _read_mdl_table(path)
    if not rows:
        raise ValueError("No embedded texture table or matching T.mdl")
    return path, rows


def read_mdl_flags(path):
    _, rows = read_mdl_directory(path)
    return [(row[0], row[1]) for row in rows]


def decode_mdl_texture(path, row):
    """Decode original 8-bit indices and 256 RGB palette entries; Blender rows bottom-up."""
    name, flags, width, height, index, length, table_end = row
    n = width * height
    if not (0 < width <= 8192 and 0 < height <= 8192 and n <= 16_777_216):
        raise ValueError(f"Unsupported texture dimensions: {name}")
    if index < table_end or index + n + 768 > length:
        raise ValueError(f"Invalid embedded texture offset: {name}")
    with open(path, "rb") as stream:
        stream.seek(index)
        data = stream.read(n + 768)
    if len(data) != n + 768:
        raise ValueError(f"Incomplete embedded texture: {name}")
    indices = np.frombuffer(data, dtype=np.uint8, count=n).reshape(height, width)[::-1]
    palette = np.frombuffer(data, dtype=np.uint8, count=768, offset=n).reshape(256, 3)
    rgba = np.empty((height, width, 4), dtype=np.float32)
    rgba[..., :3] = palette[indices] / 255.0
    rgba[..., 3] = (indices != 255) if flags & 64 else 1.0
    return rgba


def embedded_image(path, row):
    rgba = decode_mdl_texture(path, row)
    name, _, width, height, *_ = row
    image = bpy.data.images.new(f"GoldSrc MDL | {name}", width=width, height=height,
                                alpha=True, float_buffer=False)
    try:
        image.colorspace_settings.name = 'sRGB'
        image.alpha_mode = 'STRAIGHT'
        image.pixels.foreach_set(rgba.ravel())
        image.update()
        image.pack()
        return image
    except Exception:
        bpy.data.images.remove(image)
        raise


def _texture_key(name):
    name = str(name).replace("\\", "/").rsplit("/",1)[-1].lower()
    return re.sub(r"\.\d{3}$", "", name)


def _name_variants(name):
    key = _texture_key(name)
    ext = Path(key).suffix
    return (key, key[:-len(ext)]) if ext in {".bmp", ".png", ".tga", ".jpg", ".jpeg"} else (key,)


def lookup_mdl_row(material, rows):
    """Exact image/material names first; then unique longest importer-prefix suffix."""
    image = find_diffuse(material, use_override=False)
    candidates = []
    if image:
        candidates.extend((image.name, bpy.path.basename(image.filepath)))
    candidates.append(material.name)
    candidates = [key for name in candidates if name for key in _name_variants(name)]
    keys = [(row, _name_variants(row[0])) for row in rows]
    for candidate in candidates:
        matches = [row for row, variants in keys if candidate in variants]
        if matches:
            return matches[0] if len(matches) == 1 else None
    for candidate in candidates:
        hits = [(len(key), row) for row, variants in keys for key in variants
                if key and any(candidate.endswith(sep + key) for sep in ("_", "-", " "))]
        if hits:
            longest = max(size for size, _ in hits)
            matches = list(dict.fromkeys(row for size, row in hits if size == longest))
            return matches[0] if len(matches) == 1 else None
    return None


def lookup_mdl_flags(material, rows):
    row = lookup_mdl_row(material, rows)
    return row[1] if row is not None else None


def apply_mdl_flags(material, flags):
    settings = material.goldsrc_preview_material
    settings.surface = 'MASKED' if flags & 64 else 'OPAQUE'
    settings.chrome = 'ON' if flags & 2 else 'OFF'
    settings.flatshade = bool(flags & 1)
    settings.chrome_flatshade = bool(flags & 1)
    settings.fullbright = bool(flags & 4)
    settings.additive = bool(flags & 32)
    settings.mipmaps = bool(flags & 8)


def read_mdl_bodyparts(path):
    """Read bodypart and model names/order from the primary MDL, no geometry."""
    with open(path, "rb") as stream:
        header = stream.read(244)
        if len(header) != 244 or header[:4] != b"IDST" or struct.unpack_from("<i",header,4)[0] != 10:
            raise ValueError("Invalid MDL bodypart header")
        length = struct.unpack_from("<i", header, 72)[0]
        count, offset = struct.unpack_from("<ii", header, 204)
        if length < 244 or length > os.fstat(stream.fileno()).st_size or not 0 <= count <= 512:
            raise ValueError("Invalid MDL bodypart header bounds")
        if not count:
            return []
        if offset < 244 or offset + count*76 > length:
            raise ValueError("Invalid MDL bodypart table")
        result = []
        for i in range(count):
            stream.seek(offset + i*76)
            name,n,base,pos = struct.unpack("<64siii",stream.read(76))
            if not 0 <= n <= 1024 or (n and (pos < 244 or pos+n*112 > length)):
                raise ValueError("Invalid MDL bodypart model table")
            part = name.split(b"\0",1)[0].decode("cp1252",errors="replace")
            for j in range(n):
                stream.seek(pos+j*112)
                model = stream.read(64).split(b"\0",1)[0].decode("cp1252",errors="replace")
                result.append((i,part,j,model))
        return result


def assign_bodyparts(objects, rows, matched_materials, model_group):
    """Only unambiguous exact model-name matches with an already matched material."""
    lookup = {}
    for row in rows:
        name = _texture_key(row[3])
        if name.endswith(".smd"):
            name = name[:-4]
        if name:
            lookup.setdefault(name, []).append(row)
    candidates = {}
    for ob in objects:
        if ob.library or not any(slot.material in matched_materials for slot in ob.material_slots):
            continue
        name = _texture_key(ob.name)
        if name.endswith(".smd"):
            name = name[:-4]
        candidates.setdefault(name, []).append(ob)
    tagged = 0
    for name, objs in candidates.items():
        hits = lookup.get(name, [])
        if len(hits) == 1 and len(objs) == 1:
            part, _, variant, _ = hits[0]
            ob = objs[0]
            ob["goldsrc_mdl_bodypart"] = part
            ob["goldsrc_mdl_variant"] = variant
            ob["goldsrc_mdl_group"] = model_group
            ob.update_tag()
            tagged += 1
    return tagged


def model_objects(context, object_names=None, all_scene=False):
    layer = context.view_layer
    if not layer:
        return set()
    if all_scene:
        selected = set(layer.objects)
    elif object_names is not None:
        selected = {ob for name in object_names if (ob := layer.objects.get(name))}
    else:
        selected = {ob for ob in layer.objects if ob.select_get(view_layer=layer)}
        if not any(ob.type in {'MESH', 'ARMATURE'} for ob in selected):
            active = layer.objects.active
            if active and active.type in {'MESH', 'ARMATURE'}:
                selected.add(active)
    rigs = {ob for ob in selected if ob.type == 'ARMATURE'}
    objects = {ob for ob in selected if ob.type == 'MESH'}
    for ob in layer.objects:
        if ob.type == 'MESH' and rigs and (ob.find_armature() in rigs or ob.parent in rigs):
            objects.add(ob)
    return objects


def model_materials(context, object_names=None, all_scene=False):
    return {slot.material for ob in model_objects(context,object_names,all_scene)
            for slot in ob.material_slots if slot.material}


def selected_model_materials(context):
    return model_materials(context)


class GOLDSRC_OT_load_mdl_flags(bpy.types.Operator, ImportHelper):
    bl_idname = "goldsrc.load_mdl_flags"
    bl_label = "Read MDL Texture Flags"
    bl_description = "Read GoldSrc flags and optionally indexed textures from a local compiled MDL"
    bl_options = {'REGISTER', 'UNDO'}
    filename_ext = ".mdl"
    filter_glob: bpy.props.StringProperty(default="*.mdl", options={'HIDDEN'})
    captured_objects: bpy.props.StringProperty(default="", options={'HIDDEN', 'SKIP_SAVE'})
    all_scene: bpy.props.BoolProperty(name="All Matching Scene Materials", default=False,
        description="Search all meshes in the active view layer instead of only the selected model")
    read_bodygroups: bpy.props.BoolProperty(name="Read Bodygroups", default=True,
        description="Record bodypart order and variant indices on unambiguously matched mesh objects")
    read_embedded: bpy.props.BoolProperty(name="Read Embedded Textures", default=False,
        description="Decode original 256-color indexed texture into a separate packed GoldSrc Diffuse Override; original shader nodes stay intact")

    def invoke(self, context, event):
        layer = context.view_layer
        names = [ob.name for ob in layer.objects if ob.select_get(view_layer=layer)
                 and ob.type in {'MESH', 'ARMATURE'}]
        if not names and layer.objects.active and layer.objects.active.type in {'MESH', 'ARMATURE'}:
            names = [layer.objects.active.name]
        self.captured_objects = json.dumps(names)
        return ImportHelper.invoke(self, context, event)

    def draw(self, context):
        self.layout.prop(self, "all_scene")
        self.layout.prop(self, "read_embedded")
        self.layout.prop(self, "read_bodygroups")

    def execute(self, context):
        try:
            path, rows = read_mdl_directory(self.filepath)
        except (OSError, ValueError, struct.error) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        names = json.loads(self.captured_objects) if self.captured_objects else None
        objects = model_objects(context, names, self.all_scene)
        materials = {slot.material for ob in objects for slot in ob.material_slots if slot.material}
        if not materials:
            self.report({'WARNING'}, "No model materials found. Select a mesh/armature or enable All Matching Scene Materials.")
            return {'CANCELLED'}
        matched = 0
        matched_materials = set()
        images = {}
        failed = []
        for material in materials:
            if material.library and not material.override_library:
                continue
            row = lookup_mdl_row(material, rows)
            if row is None:
                continue
            apply_mdl_flags(material, row[1])
            matched += 1
            matched_materials.add(material)
            if self.read_embedded:
                try:
                    if row not in images:
                        images[row] = embedded_image(path, row)
                    ms = material.goldsrc_preview_material
                    ms.texture = images[row]
                    ms.blue_key = False  # Mask is the exact palette index, not a guessed color.
                except (OSError, ValueError, RuntimeError, struct.error) as exc:
                    failed.append(str(exc))
        if not matched:
            self.report({'WARNING'}, "No matching texture names. Select the matching MDL or set flags manually.")
            return {'CANCELLED'}
        tagged = 0
        if self.read_bodygroups:
            try:
                tagged = assign_bodyparts(objects, read_mdl_bodyparts(self.filepath),
                                          matched_materials, Path(self.filepath).stem)
            except (OSError, ValueError, struct.error) as exc:
                failed.append(str(exc))
        if failed:
            self.report({'WARNING'}, f"Flags applied to {matched}/{len(materials)} materials; additional read error: {failed[0]}")
        else:
            self.report({'INFO'}, f"Applied flags to {matched}/{len(materials)} materials; {len(images)} embedded textures decoded; {tagged} bodygroup meshes")
        return {'FINISHED'}


class GOLDSRC_OT_activate(bpy.types.Operator):
    bl_idname = "goldsrc.activate_preview"
    bl_label = "Activate GoldSrc Preview"
    bl_description = "Select the GoldSrc render engine and switch this viewport to Rendered"
    @classmethod
    def poll(cls, context):
        return context.area is not None and context.area.type == 'VIEW_3D'
    def execute(self, context):
        context.scene.render.engine = ENGINE
        context.space_data.shading.type = 'RENDERED'
        return {'FINISHED'}


class GOLDSRC_PT_viewport(bpy.types.Panel):
    bl_label = "GoldSrc Preview"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "GoldSrc"
    def draw(self, context):
        layout = self.layout
        if context.engine != ENGINE or context.space_data.shading.type != 'RENDERED':
            layout.operator(GOLDSRC_OT_activate.bl_idname, icon='SHADING_RENDERED')
        else:
            settings = context.scene.goldsrc_preview_settings
            layout.label(text="GoldSrc Rendered", icon='SHADING_RENDERED')
            layout.prop(settings, "profile")
            layout.prop(settings, "filtering")
            layout.prop(settings, "color_output")
            layout.prop(settings, "lighting")
            layout.prop(settings, "resolution")
            layout.operator("goldsrc.load_mdl_flags", icon='FILE_FOLDER')
            layout.label(text="More settings in Render Properties")


CLASSES = (GoldSrcSettings, GoldSrcMaterial, GoldSrcEngine, GOLDSRC_PT_render,
           GOLDSRC_PT_material, GOLDSRC_OT_load_mdl_flags, GOLDSRC_OT_activate, GOLDSRC_PT_viewport)
_compat = []


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.goldsrc_preview_settings = bpy.props.PointerProperty(type=GoldSrcSettings)
    bpy.types.Material.goldsrc_preview_material = bpy.props.PointerProperty(type=GoldSrcMaterial)
    # Retain modeling/rigging panels (including the native Vertex Groups panel).
    for cls in bpy.types.Panel.__subclasses__():
        engines = getattr(cls, "COMPAT_ENGINES", None)
        context = getattr(cls, "bl_context", None)
        if isinstance(engines, set) and 'BLENDER_WORKBENCH' in engines and context not in {
            'render','output','view_layer','world'
        } and ENGINE not in engines:
            engines.add(ENGINE)
            _compat.append(engines)


def unregister():
    for scene in bpy.data.scenes:
        if scene.render.engine == ENGINE:
            scene.render.engine = 'BLENDER_EEVEE_NEXT'
    for engines in _compat:
        engines.discard(ENGINE)
    _compat.clear()
    del bpy.types.Material.goldsrc_preview_material
    del bpy.types.Scene.goldsrc_preview_settings
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
