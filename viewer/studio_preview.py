"""OpenGL comparison of reference and SDK-decoded maps. No neural shader."""
from pathlib import Path

import moderngl as gl
from PIL import Image

from scripts.studio_job import ARMS, inputs

VERT = """#version 450
out vec2 screen;
void main(){
    screen=vec2((gl_VertexID<<1)&2,gl_VertexID&2);
    gl_Position=vec4(screen*2.-1.,0,1);
}"""
HEADER = """#version 450
in vec2 screen;
out vec4 result;
uniform int model,channel,viewMode;
uniform float lightAngle,exposure,zoom,split;
uniform vec2 size,pan;
uniform vec3 lighting;
uniform sampler2D maps[6];
const float pi=3.14159265;
struct Surface {vec3 base; vec3 n; vec3 arm;};
Surface fetchMaps(int i,vec2 uv){
    vec2 xy=texture(maps[i+1],uv).rg*2.-1.;
    vec3 n=normalize(vec3(xy,sqrt(max(0.,1.-dot(xy,xy)))));
    return Surface(texture(maps[i],uv).rgb,n,texture(maps[i+2],uv).rgb);
}
Surface original(vec2 uv){return fetchMaps(0,uv);}
Surface candidate(vec2 uv){return fetchMaps(3,uv);}
"""


class Preview:
    def __init__(self):
        self.ctx = gl.create_standalone_context(require=450)
        src = Path(__file__).with_name("material.frag").read_text()
        # Share the 2N scene and BRDF without importing the legacy decoder.
        frag = (HEADER + src[src.index("vec3 shade("):src.index("void main(){")]
                + "void main(){\n#if 1\nvec2 uv=screen;\n"
                + src[src.index("    vec2 p=(screen-.5)*2.*vec2(size.x"):])
        self.p = self.ctx.program(vertex_shader=VERT, fragment_shader=frag)
        self.vao = self.ctx.vertex_array(self.p, [])
        self.p["maps"].value = tuple(range(6))
        self.p["lighting"].value = (1., 1., .65)
        self.p["exposure"].value = .4
        self.fb = None
        self.textures = []

    def load(self, folder, arm):
        if getattr(self, "folder", None) == folder:
            self.arm = arm
            return
        textures = []
        try:
            paths = inputs(folder)
            for variant in ARMS:
                paths.extend(inputs(folder / variant / "decoded"))
            for path in paths:
                with Image.open(path) as source:
                    im = source.convert("RGB")
                    t = self.ctx.texture(im.size, 3, im.tobytes())
                    textures.append(t)
                    t.build_mipmaps()
        except Exception:
            for t in textures:
                t.release()
            raise
        for t in self.textures:
            t.release()
        self.textures = textures
        self.folder, self.arm = folder, arm

    def frame(self, size, **params):
        if not self.fb or self.fb.size != size:
            if self.fb:
                self.fb.release()
            self.fb = self.ctx.simple_framebuffer(size)
        self.fb.use()
        # Mode 4 reuses the split shader, binding the stock maps on the left.
        compare = params["viewMode"] == 4
        if compare:
            params["viewMode"] = 2
        left = 3 if compare else 0
        right = 6 if compare or self.arm == "weighted" else 3
        for i, t in enumerate(self.textures[left:left+3] + self.textures[right:right+3]):
            t.use(i)
        for k, v in dict(size=size, **params).items():
            self.p[k].value = v
        self.vao.render(vertices=3)
        return Image.frombytes("RGB", size, self.fb.read()).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
