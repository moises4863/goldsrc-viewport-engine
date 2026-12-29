"""Check registration flags, native node availability and activation in actual Blender."""
import bpy
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import goldsrc_viewport_engine as engine
bpy.ops.wm.read_factory_settings(use_empty=False)
engine.register()
try:
    assert engine.GoldSrcEngine.bl_use_eevee_viewport is False
    assert engine.GoldSrcEngine.bl_use_shading_nodes_custom is False
    viewport = next(area for area in bpy.context.screen.areas if area.type == 'VIEW_3D')
    with bpy.context.temp_override(area=viewport):
        assert bpy.ops.goldsrc.activate_preview() == {'FINISHED'}
        assert bpy.context.scene.render.engine == engine.ENGINE
        assert viewport.spaces.active.shading.type == 'RENDERED'
        mat=bpy.data.materials.new('Native material')
        mat.use_nodes=True
        assert bpy.types.ShaderNodeTexImage.poll(mat.node_tree)
        node=mat.node_tree.nodes.new('ShaderNodeTexImage')
        assert node.type == 'TEX_IMAGE'
    print('PASS: GoldSrc activation chooses Rendered, Eevee preview disabled, standard image nodes available.')
finally:
    engine.unregister()
