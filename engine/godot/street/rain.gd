extends MultiMeshInstance3D

# A fixed cloud of falling streaks. Use world height so the street and camera
# can be moved independently. Identical time can be replayed for captures.
const CODE := """
shader_type spatial;
render_mode unshaded, cull_disabled, depth_draw_never;
uniform float clock;
uniform float amount;
varying float strength;
void vertex(){
    vec3 center = MODEL_MATRIX[3].xyz;
    float key = fract(float(INSTANCE_ID)*.381966);
    float h = mod(center.y-clock*(7.2+3.8*key),7.8);
    float dis = length(CAMERA_POSITION_WORLD - vec3(center.x,h,center.z));
    vec3 right = INV_VIEW_MATRIX[0].xyz;
    vec3 offset = vec3(-.127,1.,-.034)*VERTEX.y*(.095+.136*key);
    VERTEX = offset + right*VERTEX.x*clamp(dis*.0019,.004,.026);
    VERTEX.y += h-center.y;
    VERTEX.x += (4.-h)*.127;
    float cover = step(2.37,center.x)*step(abs(center.z),3.36)*step(h,2.84);
    strength = amount*(1.-cover)*smoothstep(.63,2.,dis)*(1.-smoothstep(12.,24.,dis))*.47;
}
void fragment(){
    ALBEDO=vec3(.63,.82,.94);
    ALPHA = strength*(1.-abs(2.*UV.x-1.))*smoothstep(.0,.85,UV.y);
}
"""

func _init():
    var rng:=RandomNumberGenerator.new()
    rng.seed=298
    var mm:=MultiMesh.new()
    mm.mesh=QuadMesh.new()
    mm.transform_format=MultiMesh.TRANSFORM_3D
    mm.instance_count=4700
    for i in mm.instance_count:
        var p:=Vector3(rng.randf_range(-7.57,3.95),rng.randf()*7.8,rng.randf_range(-18.,6.4))
        mm.set_instance_transform(i,Transform3D(Basis.IDENTITY,p))
    multimesh=mm
    cast_shadow=GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
    extra_cull_margin=9.
    var mat:=ShaderMaterial.new()
    mat.shader=Shader.new()
    mat.shader.code=CODE
    material_override=mat

func weather(t:float,rain:float):
    visible=rain>.001
    if visible:
        material_override.set_shader_parameter("amount",rain)
        material_override.set_shader_parameter("clock",t)
