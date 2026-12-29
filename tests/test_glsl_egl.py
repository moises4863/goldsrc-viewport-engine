import ctypes as C, os
os.environ['EGL_PLATFORM']='surfaceless'
E=C.CDLL('libEGL.so.1'); G=C.CDLL('libGL.so.1')
P=C.c_void_p; I=C.c_int; U=C.c_uint
def fn(lib,name,res,args):
    f=getattr(lib,name); f.restype=res; f.argtypes=args; return f
d=fn(E,'eglGetDisplay',P,[P])(None)
a,b=I(),I()
print("DISPLAY",d,"INIT",fn(E,'eglInitialize',U,[P,C.POINTER(I),C.POINTER(I)])(d,C.byref(a),C.byref(b)),a.value,b.value)
assert a.value
assert fn(E,'eglBindAPI',U,[U])(0x30A2)
attrs=(I*15)(0x3033,1,0x3040,8,0x3024,8,0x3023,8,0x3022,8,0x3021,8,0x3025,24,0x3038)
cfg=P(); n=I()
assert fn(E,'eglChooseConfig',U,[P,C.POINTER(I),C.POINTER(P),I,C.POINTER(I)])(d,attrs,C.byref(cfg),1,C.byref(n)) and n.value
ctxattrs=(I*5)(0x3098,3,0x30FB,3,0x3038)
ctx=fn(E,'eglCreateContext',P,[P,P,P,C.POINTER(I)])(d,cfg,None,ctxattrs); assert ctx
surfattrs=(I*5)(0x3057,16,0x3056,16,0x3038)
surf=fn(E,'eglCreatePbufferSurface',P,[P,P,C.POINTER(I)])(d,cfg,surfattrs); assert surf
assert fn(E,'eglMakeCurrent',U,[P,P,P,P])(d,surf,surf,ctx)
print('GL',fn(G,'glGetString',C.c_char_p,[U])(0x1F02))
# Independently compile/link the shader sources using Mesa's actual OpenGL driver.
# Blender's GPUShaderCreateInfo generates equivalent interface declarations.
from pathlib import Path
import ast
tree=ast.parse(Path(__file__).resolve().parents[1].joinpath("__init__.py").read_text())
src={n.targets[0].id:ast.literal_eval(n.value) for n in tree.body
     if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name)
     and n.targets[0].id in ('VERT','FRAG','BLIT_VERT','BLIT_FRAG')}
F=C.c_float; S=C.c_char_p
def gl(name,res,args): return fn(G,name,res,args)
def compile_shader(kind,source):
    sh=gl('glCreateShader',U,[U])(kind)
    txt=S(source.encode())
    gl('glShaderSource',None,[U,I,C.POINTER(S),P])(sh,1,C.byref(txt),None)
    gl('glCompileShader',None,[U])(sh)
    status=I()
    gl('glGetShaderiv',None,[U,U,C.POINTER(I)])(sh,0x8B81,C.byref(status))
    if not status.value:
        log=C.create_string_buffer(16384)
        gl('glGetShaderInfoLog',None,[U,I,P,P])(sh,len(log),None,log)
        raise RuntimeError(log.value.decode())
    return sh
def link(vert,frag):
    shaders=[compile_shader(0x8B31,vert),compile_shader(0x8B30,frag)]
    prog=gl('glCreateProgram',U,[])()
    for sh in shaders: gl('glAttachShader',None,[U,U])(prog,sh)
    gl('glLinkProgram',None,[U])(prog)
    status=I()
    gl('glGetProgramiv',None,[U,U,C.POINTER(I)])(prog,0x8B82,C.byref(status))
    if not status.value:
        log=C.create_string_buffer(16384)
        gl('glGetProgramInfoLog',None,[U,I,P,P])(prog,len(log),None,log)
        raise RuntimeError(log.value.decode())
    return prog
header='#version 330 core\n'
uniforms="""
uniform mat4 viewProjection;
uniform vec3 lightDirection;
uniform float ambient, shade, alphaCutoff;
uniform vec4 baseColor;
uniform vec4 cameraPosition;
uniform int flags;
uniform sampler2D diffuseTexture;
"""
program=link(header+uniforms+"""
layout(location=0) in vec3 position;
layout(location=1) in vec3 normal;
layout(location=2) in vec2 uv;
layout(location=3) in vec3 boneOrigin;
out vec2 texCoord;
out float illumination;
"""+src['VERT'],header+uniforms+"""
in vec2 texCoord;
in float illumination;
out vec4 fragColor;
"""+src['FRAG'])
blit=link(header+"""
layout(location=0) in vec2 position;
layout(location=1) in vec2 uv;
out vec2 texCoord;
"""+src['BLIT_VERT'],header+"""
in vec2 texCoord;
out vec4 fragColor;
uniform sampler2D sourceTexture;
uniform int linearOutput;
"""+src['BLIT_FRAG'])
# Render a full screen triangle with a 2x1 diffuse texture (red/blue).
gl('glUseProgram',None,[U])(program)
def loc(name): return gl('glGetUniformLocation',I,[U,S])(program,name.encode())
def ui(name,x): gl('glUniform1i',None,[I,I])(loc(name),x)
def uf(name,x): gl('glUniform1f',None,[I,F])(loc(name),x)
identity=(F*16)(1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1)
gl('glUniformMatrix4fv',None,[I,I,U,P])(loc('viewProjection'),1,0,identity)
gl('glUniform3f',None,[I,F,F,F])(loc('lightDirection'),0,0,1)
gl('glUniform4f',None,[I,F,F,F,F])(loc('baseColor'),1,1,1,1)
for k,v in dict(ambient=0.25,shade=0.5,alphaCutoff=0.5).items(): uf(k,v)
ui("flags", 1|4); ui("diffuseTexture",0)
vao=U(); gl('glGenVertexArrays',None,[I,P])(1,C.byref(vao))
gl('glBindVertexArray',None,[U])(vao)
buf=U(); gl('glGenBuffers',None,[I,P])(1,C.byref(buf))
gl('glBindBuffer',None,[U,U])(0x8892,buf)
vertices=(F*24)(-1,-1,0,0,0,1,0,0, 3,-1,0,0,0,1,2,0, -1,3,0,0,0,1,0,2)
gl('glBufferData',None,[U,C.c_ssize_t,P,U])(0x8892,C.sizeof(vertices),vertices,0x88E4)
for index,size,offset in [(0,3,0),(1,3,12),(2,2,24)]:
    gl('glEnableVertexAttribArray',None,[U])(index)
    gl('glVertexAttribPointer',None,[U,I,U,U,I,P])(index,size,0x1406,0,32,P(offset))
tex=U(); gl('glGenTextures',None,[I,P])(1,C.byref(tex))
gl('glBindTexture',None,[U,U])(0x0DE1,tex)
pixels=(C.c_ubyte*8)(255,0,0,255,0,0,255,255)
gl('glTexImage2D',None,[U,I,I,I,I,I,U,U,P])(0x0DE1,0,0x8058,2,1,0,0x1908,0x1401,pixels)
for param in (0x2801,0x2800): gl('glTexParameteri',None,[U,U,I])(0x0DE1,param,0x2600)
gl('glViewport',None,[I,I,I,I])(0,0,16,16)
def draw():
    gl('glClearColor',None,[F,F,F,F])(0,1,0,1)
    gl('glClear',None,[U])(0x4000)
    gl('glDrawArrays',None,[U,I,I])(4,0,3)
def read(x):
    out=(C.c_ubyte*4)()
    gl('glReadPixels',None,[I,I,I,I,U,U,P])(x,8,1,1,0x1908,0x1401,out)
    return tuple(out)
draw()
assert read(2)==(255,0,0,255) and read(13)==(0,0,255,255),(read(2),read(13))
ui('flags',4); draw()
assert 188<=read(2)[0]<=193,read(2)
ui('flags',1|4|16); draw()
r=read(7)
assert 90<r[0]<170 and 90<r[2]<170,r
ui('flags',1|4|32|64);draw()
assert read(13)==(0,255,0,255),read(13)
print("PASS: actual GPU-driver shader compile/link, nearest texture, Gouraud modulation, bilinear filtering, blue mask; blit shader linked.")


# HLAM modified Lambert: with normal facing away from light, 0.5 shade is removed.
ui("flags", 4|1024)
gl('glUniform3f',None,[I,F,F,F])(loc('lightDirection'),0,0,-1)
draw()
assert 62<=read(2)[0]<=65,read(2)
gl('glUniform3f',None,[I,F,F,F])(loc('lightDirection'),0,0,1)
draw()
assert 188<=read(2)[0]<=193,read(2)
# Front-facing geometry visible; a reversed winding must be discarded.
ui("flags",1|4|1024|2048)
draw()
assert read(2)==(255,0,0,255)
gl('glFrontFace',None,[U])(0x0900) # CW means this CCW triangle is back-facing
draw()
assert read(2)==(0,255,0,255)
gl('glFrontFace',None,[U])(0x0901)
# New Chrome basis derives from camera-to-bone rather than the UVs.
gl('glUniform4f',None,[I,F,F,F,F])(loc('cameraPosition'),0,0,10,1)
gl('glVertexAttrib3f',None,[U,F,F,F])(3,0,0,0)
ui("flags",1|4|512|1024); draw()
assert read(2)==read(13)==(0,0,255,255)
print("PASS: HLAM lighting, front-face discard and camera-to-bone chrome.")

# Chrome must ignore the original UVs and respond to view orientation.
# A normal pointing straight toward the viewer selects the center of the map.
ui('flags',1|4|512); draw()
assert read(2)==read(13)==(0,0,255,255),(read(2),read(13))
# Face normal with positive camera-right component selects the red half.
for j in (3,11,19):
    vertices[j]=1.0
    vertices[j+2]=0.0
gl('glBufferData',None,[U,C.c_ssize_t,P,U])(0x8892,C.sizeof(vertices),vertices,0x88E4)
draw()
assert read(2)==read(13)==(255,0,0,255),(read(2),read(13))
# Rotate the view around its viewing axis, without changing source UVs.
rot=(F*16)(-1,0,0,0,0,-1,0,0,0,0,1,0,0,0,0,1)
gl('glUniformMatrix4fv',None,[I,I,U,P])(loc('viewProjection'),1,0,rot)
draw()
# Rotated oversized triangle covers the framebuffer; chrome chooses blue.
assert read(8)==(0,0,255,255),read(8)
print("PASS: view-normal chrome mapping, ignores original UVs, changes with camera rotation.")

# Real driver blending: black adds nothing, red adds to the green background.
gl('glUniformMatrix4fv',None,[I,I,U,P])(loc('viewProjection'),1,0,identity)
samples=(C.c_ubyte*8)(0,0,0,255,255,0,0,255)
gl('glTexImage2D',None,[U,I,I,I,I,I,U,U,P])(0x0DE1,0,0x8058,2,1,0,0x1908,0x1401,samples)
ui('flags',1|4)
gl('glEnable',None,[U])(0x0BE2)
gl('glBlendFunc',None,[U,U])(0x0302,1) # source alpha, one (shader alpha = 1)
draw()
assert read(2)==(0,255,0,255) and read(13)==(255,255,0,255),(read(2),read(13))
gl('glDisable',None,[U])(0x0BE2)
print("PASS: additive blending, black leaves background unchanged, red adds to green.")

# Mip atlas with 2x1 base and 1x1 mip stacked in a second row.
atlas=(C.c_ubyte*16)(255,0,0,255,0,0,255,255,0,255,0,255,0,0,0,0)
gl('glTexImage2D',None,[U,I,I,I,I,I,U,U,P])(0x0DE1,0,0x8058,2,2,0,0x1908,0x1401,atlas)
gl('glUniform4f',None,[I,F,F,F,F])(loc('baseColor'),1,1,1,1)
vertices[14]=64
gl('glBufferData',None,[U,C.c_ssize_t,P,U])(0x8892,C.sizeof(vertices),vertices,0x88E4)
ui("flags",1|4|4096)
draw()
assert read(2)==(0,255,0,255),read(2)
print("PASS: distant texture samples generated mip level.")

# Verify the new blit shader on a middle-grey source texture.
gl('glUseProgram',None,[U])(blit)
loc2=lambda name:gl('glGetUniformLocation',I,[U,S])(blit,name.encode())
gray=(C.c_ubyte*4)(128,128,128,255)
gl('glTexImage2D',None,[U,I,I,I,I,I,U,U,P])(0x0DE1,0,0x8058,1,1,0,0x1908,0x1401,gray)
gl('glVertexAttribPointer',None,[U,I,U,U,I,P])(0,2,0x1406,0,32,P(0))
gl('glVertexAttribPointer',None,[U,I,U,U,I,P])(1,2,0x1406,0,32,P(24))
gl('glUniform1i',None,[I,I])(loc2('sourceTexture'),0)
gl('glUniform1i',None,[I,I])(loc2('linearOutput'),0)
draw()
assert read(8)==(128,128,128,255),read(8)
gl('glUniform1i',None,[I,I])(loc2('linearOutput'),1)
draw()
assert all(54<=v<=56 for v in read(8)[:3]),read(8)
print("PASS: legacy blit preserves 128; corrected blit decodes sRGB midpoint to linear 55.")

# Render the actual mesh shader into separate sampleable color/depth targets,
# then copy both to a viewport-like destination. This exercises the same GLSL
# depth transfer as Blender's new external engine API without needing its GUI.
replacement = next(n.value for n in tree.body if isinstance(n,ast.Assign)
                   and isinstance(n.targets[0],ast.Name)
                   and n.targets[0].id == 'BLIT_FRAG_DEPTH')
new_frag = src['BLIT_FRAG'].replace(*(ast.literal_eval(a) for a in replacement.args))
depth_blit=link(header+"""
layout(location=0) in vec2 position;
layout(location=1) in vec2 uv;
out vec2 texCoord;
"""+src['BLIT_VERT'],header+"""
in vec2 texCoord;
out vec4 fragColor;
uniform sampler2D sourceTexture, sourceDepth;
uniform int linearOutput;
"""+new_frag)

def texture(internal, fmt, typ):
    t=U()
    gl('glGenTextures',None,[I,P])(1,C.byref(t))
    gl('glBindTexture',None,[U,U])(0x0DE1,t)
    gl('glTexImage2D',None,[U,I,I,I,I,I,U,U,P])(0x0DE1,0,internal,16,16,0,fmt,typ,None)
    for param in (0x2801,0x2800):
        gl('glTexParameteri',None,[U,U,I])(0x0DE1,param,0x2600)
    return t

color_target=texture(0x8058,0x1908,0x1401)
depth_target=texture(0x81A6,0x1902,0x1405)
fb=U()
gl('glGenFramebuffers',None,[I,P])(1,C.byref(fb))
gl('glBindFramebuffer',None,[U,U])(0x8D40,fb)
for attachment, texid in ((0x8CE0,color_target),(0x8D00,depth_target)):
    gl('glFramebufferTexture2D',None,[U,U,U,U,I])(0x8D40,attachment,0x0DE1,texid,0)
assert gl('glCheckFramebufferStatus',U,[U])(0x8D40)==0x8CD5
gl('glUseProgram',None,[U])(program)
vertices=(F*24)(-1,-1,0,0,0,1,0,0, 3,-1,0,0,0,1,2,0, -1,3,0,0,0,1,0,2)
gl('glBufferData',None,[U,C.c_ssize_t,P,U])(0x8892,C.sizeof(vertices),vertices,0x88E4)
for index,size,offset in [(0,3,0),(1,3,12),(2,2,24)]:
    gl('glEnableVertexAttribArray',None,[U])(index)
    gl('glVertexAttribPointer',None,[U,I,U,U,I,P])(index,size,0x1406,0,32,P(offset))
gl('glBindTexture',None,[U,U])(0x0DE1,tex)
gl('glTexImage2D',None,[U,I,I,I,I,I,U,U,P])(0x0DE1,0,0x8058,2,1,0,0x1908,0x1401,pixels)
gl('glEnable',None,[U])(0x0B71)
gl('glDepthFunc',None,[U])(0x0203)
gl('glDepthMask',None,[U])(1)
gl('glClearDepth',None,[C.c_double])(1.0)
gl('glClearColor',None,[F,F,F,F])(0,0.25,0,1)
gl('glClear',None,[U])(0x4000|0x0100)
# Masked blue half is discarded; opaque red half writes depth.
ui('flags',1|4|32|64)
gl('glDrawArrays',None,[U,I,I])(4,0,3)
# Additive covers both halves but does not write depth.
ui('flags',1|4)
gl('glDepthMask',None,[U])(0)
gl('glEnable',None,[U])(0x0BE2)
gl('glBlendFunc',None,[U,U])(0x0302,1)
gl('glDrawArrays',None,[U,I,I])(4,0,3)
gl('glDisable',None,[U])(0x0BE2)
expected=(read(2),read(13))
def read_depth(x):
    value=F()
    gl('glReadPixels',None,[I,I,I,I,U,U,P])(x,8,1,1,0x1902,0x1406,C.byref(value))
    return value.value
assert abs(read_depth(2)-0.5)<1e-5 and read_depth(13)==1.0
gl('glBindFramebuffer',None,[U,U])(0x8D40,0)
gl('glUseProgram',None,[U])(depth_blit)
gl('glVertexAttribPointer',None,[U,I,U,U,I,P])(0,2,0x1406,0,32,P(0))
gl('glVertexAttribPointer',None,[U,I,U,U,I,P])(1,2,0x1406,0,32,P(24))
for unit, texid, name in ((0,color_target,'sourceTexture'),(1,depth_target,'sourceDepth')):
    gl('glActiveTexture',None,[U])(0x84C0+unit)
    gl('glBindTexture',None,[U,U])(0x0DE1,texid)
    gl('glUniform1i',None,[I,I])(gl('glGetUniformLocation',I,[U,S])(depth_blit,name.encode()),unit)
gl('glUniform1i',None,[I,I])(gl('glGetUniformLocation',I,[U,S])(depth_blit,b'linearOutput'),0)
gl('glDepthFunc',None,[U])(0x0207)
gl('glDepthMask',None,[U])(1)
gl('glDrawArrays',None,[U,I,I])(4,0,3)
assert (read(2),read(13))==expected
assert abs(read_depth(2)-0.5)<1e-5 and read_depth(13)==1.0
# A later grid at depth 0.75 is occluded by the red surface but visible
# through the additive-only blue half.
overlay=link(header+"""
layout(location=0) in vec2 position;
void main(){gl_Position=vec4(position,0.5,1.0);}
""",header+"""
out vec4 fragColor;
void main(){fragColor=vec4(1,1,1,1);}
""")
gl('glUseProgram',None,[U])(overlay)
gl('glDepthFunc',None,[U])(0x0203)
gl('glDrawArrays',None,[U,I,I])(4,0,3)
assert read(2)==expected[0] and read(13)==(255,255,255,255)
print("PASS: color unchanged, masked gaps and additive-only pixels retain far depth; later overlay visible through additive but occluded by opaque.")
