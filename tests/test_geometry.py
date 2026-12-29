"""Run on Blender: blender -b --factory-startup --python-exit-code 1 --python tests/test_geometry.py"""
import pathlib,sys
import bpy
import numpy as np
from mathutils import Matrix
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import goldsrc_viewport_engine as engine

bpy.ops.wm.read_factory_settings(use_empty=True)
engine.register()
scene = bpy.context.scene
scene.render.engine = engine.ENGINE
assert scene.render.engine == engine.ENGINE
from bl_ui.properties_data_mesh import DATA_PT_vertex_groups
assert engine.ENGINE in DATA_PT_vertex_groups.COMPAT_ENGINES
assert scene.goldsrc_preview_settings.filtering == 'LINEAR'
mesh = bpy.data.meshes.new("Test")
mesh.from_pydata([(0,0,0),(1,0,0),(1,1,0),(0,1,0)], [], [(0,1,2,3)])
mesh.update()
uv = mesh.uv_layers.new()
for i, uv_coord in enumerate([(0,0),(1,0),(1,1),(0,1)]):
    uv.uv[i].vector = uv_coord
obj = bpy.data.objects.new("Test", mesh)
scene.collection.objects.link(obj)
mat=bpy.data.materials.new("Diffuse")
mat.use_nodes=True
image=bpy.data.images.new("test.bmp", 2, 2)
tex=mat.node_tree.nodes.new("ShaderNodeTexImage")
tex.image=image
bsdf=next(n for n in mat.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
mat.node_tree.links.new(tex.outputs["Color"],bsdf.inputs["Base Color"])
mesh.materials.append(mat)
assert engine.find_diffuse(mat) == image
assert not engine.chrome_enabled(mat,image)
image.name="barney_chrome.bmp"
assert not engine.chrome_enabled(mat,image)  # names no longer activate effects
mat.goldsrc_preview_material.chrome='OFF'
assert not engine.chrome_enabled(mat,image)
mat.goldsrc_preview_material.chrome='ON'
assert engine.chrome_enabled(mat,None)
mat.goldsrc_preview_material.chrome_flag=False
assert not engine.chrome_enabled(mat,image)
mat.goldsrc_preview_material.chrome_flag=True
assert engine.chrome_enabled(mat,image)
mat.goldsrc_preview_material.chrome_flag=False
override=bpy.data.images.new("override.bmp", 2, 2)
mat.goldsrc_preview_material.texture=override
assert engine.find_diffuse(mat)==override
mat.goldsrc_preview_material.texture=None
array=engine.mesh_arrays(mesh, Matrix.Translation((3,2,1)))[0][1]
assert array['position'].shape == (6,3)
assert np.allclose(array['position'][:,2],1)
assert np.allclose(array['normal'], (0,0,1))
assert set(map(tuple,array['uv'])) == {(0,0),(1,0),(1,1),(0,1)}
# Actual evaluated armature deformation; verify the preview snapshot tracks posing.
rig_data=bpy.data.armatures.new("Arm")
rig=bpy.data.objects.new("Arm",rig_data)
scene.collection.objects.link(rig)
bpy.context.view_layer.objects.active=rig
rig.select_set(True)
bpy.ops.object.mode_set(mode='EDIT')
bone=rig_data.edit_bones.new("Bone")
bone.head=(0,0,0);bone.tail=(0,0,1)
bpy.ops.object.mode_set(mode='OBJECT')
group=obj.vertex_groups.new(name="Bone")
group.add(list(range(4)),1.0,'REPLACE')
mod=obj.modifiers.new("Rig", 'ARMATURE')
mod.object=rig
bpy.context.view_layer.update()
def snapshot():
    return engine.collect_geometry(bpy.context.evaluated_depsgraph_get())[0][1]["position"]
start=snapshot().copy()
rig.pose.bones["Bone"].location.x=2.0
bpy.context.view_layer.update()
after=snapshot()
assert not np.allclose(start,after), (start,after)
assert np.allclose(after-start,(2,0,0)), (start,after)
snap=engine.collect_geometry(bpy.context.evaluated_depsgraph_get())[0][1]
assert np.allclose(snap['boneOrigin'], (2,0,0)), snap['boneOrigin']
mirrored=engine.mesh_arrays(mesh,Matrix.Diagonal((-1,1,1,1)))[0][1]
a,b,c=mirrored['position'][:3]
assert np.cross(b-a,c-a)[2]>0
rgba=np.zeros((2,2,4),dtype=np.float32); rgba[0,0]=1
atlas=engine.mip_atlas(rgba)
assert atlas.shape==(3,2,4)
assert np.allclose(atlas[2,0],0.25)
assert engine.mip_atlas(np.ones((3,5,4),np.float32)).shape==(5,5,4)
# No mutation of source texture/material/mesh.
assert engine.find_diffuse(mat)==image and len(mesh.vertices)==4
assert tuple(mesh.vertices[0].co)==(0,0,0)
engine.unregister()
assert scene.render.engine != engine.ENGINE
assert engine.ENGINE not in DATA_PT_vertex_groups.COMPAT_ENGINES
print("PASS: engine registration, native rigging panels, diffuse lookup and override, triangle UVs/normals, evaluated armature deformation, non-destructive source, unregistration.")
