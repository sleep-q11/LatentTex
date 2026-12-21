extends RefCounted

const STONE = "namaqualand_stones_01"
const CHIP = "bark_debris_01"
const LARGE = "potted_plant_01"
const SMALL = "potted_plant_02"
var root := ProjectSettings.globalize_path("res://../../data/processed/street_ph/").simplify_path()
var lab
var rng := RandomNumberGenerator.new()
var parts := {}
var materials := {}
var sprays := []
var leaf_shader := Shader.new()

func texture_file(path:String):
    var img:=Image.load_from_file(root.path_join(path))
    if not img: return null
    img.generate_mipmaps()
    return ImageTexture.create_from_image(img)

func solid(prefix:String, oak:=false):
    var m:=StandardMaterial3D.new()
    m.albedo_texture=texture_file(prefix+("_color_1k.jpg" if oak else "_diff_1k.jpg"))
    m.normal_texture=texture_file(prefix+("_normal_1k.jpg" if oak else "_nor_gl_1k.jpg"))
    m.normal_enabled=true
    m.roughness=.8
    if not oak:
        var packed:=not prefix.ends_with("_pot")
        m.roughness_texture=texture_file(prefix+("_arm_1k.jpg" if packed else "_rough_1k.jpg"))
        if packed: m.roughness_texture_channel=BaseMaterial3D.TEXTURE_CHANNEL_GREEN
        if not m.roughness_texture: return null
    if not m.albedo_texture or not m.normal_texture: return null
    return m

func leaves(diffuse,mask,tint:Vector3):
    var mat:=ShaderMaterial.new()
    mat.shader=leaf_shader
    mat.set_shader_parameter("diffuse",diffuse)
    mat.set_shader_parameter("separate_mask",mask!=null)
    if mask: mat.set_shader_parameter("cutout",mask)
    mat.set_shader_parameter("tint",tint)
    return mat

func load_prop(key:String):
    var doc:=GLTFDocument.new()
    var state:=GLTFState.new()
    var path:=root.path_join(key+".glb")
    if not FileAccess.file_exists(path) or doc.append_from_file(path,state)!=OK: return false
    var scene:=doc.generate_scene(state)
    if not scene: return false
    parts[key]=[]
    for n in scene.find_children("*","MeshInstance3D",true,false):
        lab.unit[n.name]=n.mesh
        parts[key].append([n.name,n.transform])
    scene.free()
    if parts[key].is_empty(): return false
    var prefix:=key+"/textures/"+key
    if key in [LARGE,SMALL]:
        var color=texture_file(prefix+"_leaves_diff_1k.jpg")
        var mask=texture_file(key+"/leaves_alpha.png")
        if not color or not mask: return false
        materials[key+"_leaves"]=leaves(color,mask,Vector3.ONE)
        prefix+="_pot"
    materials[key]=solid(prefix)
    return materials[key]!=null

func setup(parent):
    lab=parent
    rng.seed=19935
    leaf_shader.code="""
shader_type spatial;
render_mode cull_disabled;
uniform sampler2D diffuse : source_color, filter_linear_mipmap;
uniform sampler2D cutout : filter_linear_mipmap;
uniform bool separate_mask;
uniform vec3 tint;
uniform float clock;
uniform float wind;
void vertex(){
    vec3 p=MODEL_MATRIX[3].xyz;
    float phase=p.x*1.8+p.z+clock*2.3;
    VERTEX.x+=wind*(1.0-UV.y)*(sin(phase)+0.45*sin(phase*2.76));
}
void fragment(){
    vec4 c=texture(diffuse,UV);
    ALPHA=separate_mask?texture(cutout,UV).r:c.a;
    ALPHA_SCISSOR_THRESHOLD=0.42;
    ALBEDO=c.rgb*tint;
    BACKLIGHT=ALBEDO*0.35;
    ROUGHNESS=0.63;
}
"""
    for key in [STONE,CHIP,LARGE,SMALL]:
        if not load_prop(key): return false
    materials.bark=solid("oak",true)
    var oak=texture_file("oak_color.png")
    if not oak or not materials.bark: return false
    for tint in [Vector3(.67,.78,.52),Vector3(1.12,1.,.57),Vector3(1.75,1.16,.46)]:
        sprays.append(leaves(oak,null,tint))
    var limb:=CylinderMesh.new()
    limb.radial_segments=12
    limb.height=1.
    limb.top_radius=.33
    limb.bottom_radius=.5
    lab.unit.limb=limb
    lab.unit.spray=QuadMesh.new()
    lab.unit.fallen=fallen_leaf()
    print("Street props loaded / oak + 2 plants + 9 debris meshes")
    return true

func weather(clock:float,rain:float):
    for m in sprays:
        m.set_shader_parameter("clock",clock)
        m.set_shader_parameter("wind",.022+.045*rain)

func planter(p:Vector3,large:bool):
    var key:=LARGE if large else SMALL
    lab.local(p,rng.randf()*TAU)
    var size:=1.04 if large else 1.22
    for part in parts[key]:
        var t:Transform3D=part[1]
        lab.shape(part[0],t.origin*size,Vector3.ONE*size,materials.get(part[0],materials[key]),t.basis)

func debris(key:String,p:Vector3,size:float):
    var part=parts[key][rng.randi()%parts[key].size()]
    var bounds:AABB=lab.unit[part[0]].get_aabb()
    p.y-=bounds.position.y*size*.92
    lab.shape(part[0],p,Vector3.ONE*size,materials[key],Basis(Vector3.UP,rng.randf()*TAU))

func bed(p:Vector3):
    for i in 52:
        var offset:=Vector3(rng.randf_range(-.46,.46),.131,rng.randf_range(-1.,1.))
        if i%4==0: debris(CHIP,p+offset,rng.randf_range(.14,.44))
        else: debris(STONE,p+offset,rng.randf_range(.36,1.13))

# Fold the sides up around a low central vein, with a curled tip.
func fallen_leaf():
    var st:=SurfaceTool.new()
    st.begin(Mesh.PRIMITIVE_TRIANGLES)
    var widths:=[.001,.012,.021,.017,.025,.018,.02,.011,.001]
    for i in 8:
        for side in [-1,1]:
            for uv in [Vector2.ZERO,Vector2.RIGHT,Vector2.ONE,Vector2.ONE,Vector2.UP,Vector2.ZERO]:
                var j:=i+int(uv.x)
                st.set_normal(Vector3.UP)
                st.add_vertex(Vector3(.014*j,.003*uv.y+.009*pow(j/8.,5),side*widths[j]*uv.y))
    return st.commit()

func litter():
    var colors:=[]
    for hex in ["995628","b67825","68412a","c59739"]:
        var m:StandardMaterial3D=lab.paint(hex,.58)
        m.cull_mode=BaseMaterial3D.CULL_DISABLED
        colors.append(m)
    for i in 94:
        var side:=1 if rng.randf()<.65 else -1
        var x:=.32 if side==1 else -4.59
        var z:=rng.randf_range(-15.,7.)
        var distance:=rng.randf_range(.47,3.21) if i%3==0 else -rng.randf_range(.13,.59)
        for j in rng.randi_range(2,8):
            var d:=distance+rng.randfn(0.,.185)
            if d>-.13 and d<.39: continue
            var p:=Vector3(x+side*d,.005 if d>0 else -.125,z+rng.randfn(0.,.36))
            if j==0 and d<0: debris(CHIP,p,rng.randf_range(.1,.32))
            elif j==1 and d<0: debris(STONE,p,rng.randf_range(.18,.52))
            else: lab.shape("fallen",p,Vector3.ONE*rng.randf_range(.71,1.36),colors[rng.randi()%4],Basis(Vector3.UP,rng.randf()*TAU))

func branch(a:Vector3,b:Vector3,r:float):
    var axis:=b-a
    lab.shape("limb",(a+b)*.5,Vector3(2*r,axis.length()+.48*r,2*r),materials.bark,Basis(Quaternion(Vector3.UP,axis.normalized())))

func tree(p:Vector3,nearby:bool):
    lab.local(p)
    var bend:=Vector3(rng.randf_range(-.16,.16),2.23,rng.randf_range(-.12,.12))
    var top:=bend+Vector3(.24,2.22,-.12)
    branch(Vector3.ZERO, bend, .177)
    branch(bend,top,.124)
    branch(top,top+Vector3.UP*1.4,.077)
    for i in 7:
        var a:=TAU*i/7.
        branch(Vector3(cos(a)*.19,.065,sin(a)*.19),Vector3.UP*.51,.085)
    for i in 16:
        var a:=i*2.4+rng.randf_range(-.35,.35)
        var out:=Vector3(cos(a),0,sin(a))
        var start:=bend.lerp(top,i*.064)
        var tip:=out*rng.randf_range(1.22,2.04)*(1. if i<12 else .6)+Vector3.UP*(3.43+i*.19+(.48 if p.z>3. else 0.))
        var joint:=start.lerp(tip,.54)+Vector3.UP*rng.randf_range(-.16,.34)
        branch(start,joint,.066)
        branch(joint,tip,.042)
        for j in (10 if nearby else 6):
            var base:=joint.lerp(tip,rng.randf_range(.03,1.))
            var dir:=out.rotated(Vector3.UP,rng.randf_range(-1.97,1.97))
            var end:=base+dir*rng.randf_range(.32,.84)+Vector3.UP*rng.randf_range(-.24,.72)
            branch(base,end,.021)
            for k in (8 if nearby else 6):
                var axis:=Vector3(rng.randfn(),rng.randfn(.25),rng.randfn()).normalized()
                var length:=rng.randf_range(.57,1.02)*(1. if nearby else 1.27)
                var b:=Basis(Quaternion(Vector3.UP,axis))*Basis(Vector3.UP,rng.randf()*TAU)
                var center:=base.lerp(end,rng.randf_range(.56,1.))+axis*length*.44
                var shade:=clampi(int(rng.randf_range(-.3,2.4)+axis.y*.69),0,2)
                lab.shape("spray",center,Vector3(length,length,1.),sprays[shade],b)
    lab.flush()
