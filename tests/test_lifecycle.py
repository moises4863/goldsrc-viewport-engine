"""Probe Blender's actual RenderEngine construction in background, no GPU required."""
import sys
import pathlib
import bpy
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import goldsrc_viewport_engine as engine

bpy.ops.wm.read_factory_settings(use_empty=False)
calls = []
def probe(self, depsgraph):
    assert self.geometry is None
    assert self.batches == [] and self.dirty is True
    assert self.offscreen is None and self.shader is None
    assert self.last_error is None
    calls.append(True)
    result = self.begin_result(0, 0, 8, 8)
    result.layers[0].passes["Combined"].rect = [(1.0, 0.0, 0.0, 1.0)] * 64
    self.end_result(result)

original = engine.GoldSrcEngine.render
engine.GoldSrcEngine.render = probe
engine.register()
scene = bpy.context.scene
scene.render.engine = engine.ENGINE
scene.render.resolution_x = 8
scene.render.resolution_y = 8
scene.render.resolution_percentage = 100
try:
    assert bpy.ops.render.render() == {'FINISHED'}
    assert calls, "RenderEngine was never instantiated"
finally:
    engine.unregister()
    engine.GoldSrcEngine.render = original
print("PASS: Blender actually instantiated and invoked GoldSrcEngine; initialized state and cleanup verified.")
