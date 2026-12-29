"""Test actual Blender MDL flag import and opaque/additive pass routing."""
import pathlib,sys,tempfile,struct
from types import SimpleNamespace
import bpy
from mathutils import Matrix,Vector
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[2]))
import goldsrc_viewport_engine as engine
bpy.ops.wm.read_factory_settings(use_empty=False)
engine.register()
obj=bpy.context.object
mat=bpy.data.materials.new("test")
mat.use_nodes=True
img=bpy.data.images.new("smiler_smiler.bmp.001",2,2)
node=mat.node_tree.nodes.new("ShaderNodeTexImage")
node.image=img
bsdf=next(n for n in mat.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
mat.node_tree.links.new(node.outputs["Color"],bsdf.inputs["Base Color"])
obj.data.materials.clear()
obj.data.materials.append(mat)

def mdl(path,rows):
    data=bytearray(244+80*len(rows)+772*len(rows))
    data[:4]=b'IDST'
    struct.pack_into('<i',data,4,10)
    struct.pack_into('<i',data,72,len(data))
    struct.pack_into('<ii',data,180,len(rows),244 if rows else 0)
    for i,(name,flags) in enumerate(rows):
        pos=244+80*len(rows)+772*i
        struct.pack_into('<64sIiii',data,244+i*80,name.encode(),flags,2,2,pos)
        data[pos:pos+4]=bytes([1,2,255,3])
        data[pos+4+3:pos+4+12]=bytes([255,0,0,0,255,0,0,0,255])
    path.write_bytes(data)

with tempfile.TemporaryDirectory() as d:
    path=pathlib.Path(d)/"smiler.mdl"
    mdl(path,[("smiler.bmp",32)])
    assert engine.read_mdl_flags(path)==[("smiler.bmp",32)]
    assert bpy.ops.goldsrc.load_mdl_flags(filepath=str(path))=={'FINISHED'}
    assert mat.goldsrc_preview_material.additive
    # Original node remains visible/available under the custom engine.
    bpy.context.scene.render.engine=engine.ENGINE
    assert not engine.GoldSrcEngine.bl_use_shading_nodes_custom
    assert not engine.GoldSrcEngine.bl_use_eevee_viewport
    assert bpy.types.ShaderNodeTexImage.poll(mat.node_tree)
    assert node.image == img and engine.find_diffuse(mat) == img
    # Active mesh can be unselected; properties and file browser may not expose selected_objects.
    obj.select_set(False)
    assert bpy.context.view_layer.objects.active == obj
    assert engine.selected_model_materials(bpy.context)=={mat}
    assert bpy.ops.goldsrc.load_mdl_flags(filepath=str(path),captured_objects='["Cube"]',read_embedded=True)=={'FINISHED'}
    override=mat.goldsrc_preview_material.texture
    assert override and override.packed_file
    assert node.image == img and engine.find_diffuse(mat)==override
    assert abs(override.pixels[4+2]-1.0)<0.005  # bottom right blue
    assert abs(override.pixels[8]-1.0)<0.005   # top left red
    assert engine.lookup_mdl_flags(mat,[("smiler.bmp",32),("other.bmp",0)])==32
    assert bpy.ops.goldsrc.load_mdl_flags(filepath=str(path),captured_objects='[]',all_scene=True)=={'FINISHED'}
    # Exact palette-index masks distinguish index 255 from same RGB at another index.
    mdl(path,[("smiler.bmp",64)])
    resolved,rows=engine.read_mdl_directory(path)
    rgba=engine.decode_mdl_texture(resolved,rows[0])
    assert rgba[0,0,3]==0 and rgba[0,1,3]==1
    assert rgba[1,0,0]==1 and rgba[1,1,1]==1
    assert bpy.ops.goldsrc.load_mdl_flags(filepath=str(path),read_embedded=True)=={'FINISHED'}
    assert mat.goldsrc_preview_material.texture.pixels[3]==0
    assert mat.goldsrc_preview_material.surface=='MASKED'
    assert node.image == img
    obj.select_set(True)
    mdl(path,[("smiler.bmp",32)])
    assert bpy.ops.goldsrc.load_mdl_flags(filepath=str(path))=={'FINISHED'}
    assert mat.goldsrc_preview_material.chrome=='OFF'
    assert not mat.goldsrc_preview_material.fullbright
    # Companion model is loaded when primary has no texture table.
    mdl(path,[])
    mdl(path.with_name("smilerT.mdl"),[("smiler.bmp",32|2|4|1)])
    assert bpy.ops.goldsrc.load_mdl_flags(filepath=str(path))=={'FINISHED'}
    ms=mat.goldsrc_preview_material
    assert ms.additive and ms.fullbright and ms.flatshade and ms.chrome=='ON'
    assert engine.lookup_mdl_flags(mat,[("smiler.bmp",32),("smiler.bmp",0)]) is None
    # Exact flags must also clear existing flags when rereading opaque data.
    mdl(path,[("smiler.bmp",0)])
    assert bpy.ops.goldsrc.load_mdl_flags(filepath=str(path))=={'FINISHED'}
    assert not ms.additive and not ms.fullbright and not ms.flatshade and ms.chrome=='OFF'
    assert not ms.transparent and not ms.chrome_flag and not ms.mipmaps
    ms.chrome_flag=True; ms.transparent=True
    assert ms.chrome=='ON' and ms.surface=='MASKED'
    ms.chrome_flag=False; ms.transparent=False
    assert ms.chrome=='OFF' and ms.surface=='OPAQUE'
    mdl(path,[("smiler.bmp",8|64|2)])
    assert bpy.ops.goldsrc.load_mdl_flags(filepath=str(path))=={'FINISHED'}
    assert ms.chrome_flag and ms.transparent and ms.mipmaps
    mdl(path,[("smiler.bmp",0)])
    assert bpy.ops.goldsrc.load_mdl_flags(filepath=str(path))=={'FINISHED'}
    # Bodygroup metadata in original MDL structure.
    raw=bytearray(path.read_bytes())
    off=len(raw); models=off+76
    raw.extend(bytearray(76+2*112))
    struct.pack_into('<i',raw,72,len(raw))
    struct.pack_into('<ii',raw,204,1,off)
    struct.pack_into('<64siii',raw,off,b'liquid',2,1,models)
    struct.pack_into('<64s',raw,models,b'Cube')
    struct.pack_into('<64s',raw,models+112,b'CubeAlt')
    path.write_bytes(raw)
    assert engine.read_mdl_bodyparts(path)==[(0,'liquid',0,'Cube'),(0,'liquid',1,'CubeAlt')]
    assert bpy.ops.goldsrc.load_mdl_flags(filepath=str(path))=={'FINISHED'}
    assert obj["goldsrc_mdl_bodypart"]==0 and obj["goldsrc_mdl_variant"]==0
    assert obj.visible_get()
    # Illegal header must be rejected without changing material settings.
    path.write_bytes(b'bad')
    try: engine.read_mdl_flags(path)
    except ValueError: pass
    else: raise AssertionError("Invalid file accepted")

# Pipeline routing: even if the additive batch occurs first in the input,
# opaque surfaces are drawn first and additive uses no depth writes.
mat2=bpy.data.materials.new("FX")
mat2.goldsrc_preview_material.additive=True
events=[]
shader=SimpleNamespace(bind=lambda:None,uniform_float=lambda *a:None)
fake=SimpleNamespace(shader=shader,batches=[(mat2,"FX",(0,-1,-1,"")),(mat,"solid",(0,-1,-1,""))],
    _draw_materials=lambda sh,st,entries:events.append(("draw",[x[1] for x in entries])))
old_gpu=engine.gpu
try:
    engine.gpu=SimpleNamespace(state=SimpleNamespace(
        depth_mask_set=lambda v:events.append(("depth",v)),
        blend_set=lambda v:events.append(("blend",v))))
    settings=bpy.context.scene.goldsrc_preview_settings
    engine.GoldSrcEngine._draw_mesh(fake,settings,Matrix.Identity(4),Vector((0,0,1)))
    assert events==[("depth",True),("blend","NONE"),("draw",["solid"]),
        ("depth",False),("blend","ADDITIVE"),("draw",["FX"]),("blend","NONE"),("depth",True)],events
    events.clear()
    fake.batches=[(mat2,"FX",(0,-1,-1,"")),(mat,"solid",(1,-1,-1,""))]
    engine.GoldSrcEngine._draw_mesh(fake,settings,Matrix.Identity(4),Vector((0,0,1)))
    assert events==[("depth",False),("blend","ADDITIVE"),("draw",["FX"]),
        ("depth",True),("blend","NONE"),("draw",["solid"]),("blend","NONE"),("depth",True)],events
    events.clear()
    settings.mdl_default_bodygroups=True
    fake.batches=[(mat,"variant1",(0,1,1,"model")),(mat,"part1",(1,1,0,"model")),
                  (mat2,"part0",(2,0,0,"model"))]
    engine.GoldSrcEngine._draw_mesh(fake,settings,Matrix.Identity(4),Vector((0,0,1)))
finally:
    engine.gpu=old_gpu
assert events==[("depth",False),("blend","ADDITIVE"),("draw",["part0"]),
    ("depth",True),("blend","NONE"),("draw",["part1"]),("blend","NONE"),("depth",True)],events
engine.unregister()
print("PASS: MDL flag import, exact names with suffixes, external texture companion, ambiguity, opaque reset, invalid file, opaque/additive pass ordering and depth writes.")
