extends Node3D
# Build in facade-local coordinates, then batch identical shapes and materials.
var frame := Transform3D.IDENTITY
var batches := {}
var paints := {}
var rng := RandomNumberGenerator.new()
var wood
var rock
var sand
var brick
var paving
var granite
var metal
var brass
var trim
var glass
var glow
var pine
var cafe
var plaster
var bulb
var font := SystemFont.new()
var unit := {}
var lights := []

func init_materials(surfaces):
    rng.seed = 75231
    wood=surfaces[0]
    rock=surfaces[1]
    sand=surfaces[2]
    brick=surfaces[3]
    paving=surfaces[4]
    granite=surfaces[5]
    metal=paint("263437",.3,.58)
    brass=paint("b98947",.31,.62)
    trim=paint("e2cda6")
    plaster=paint("d3bfa4")
    glass=paint("283f48",.15,.32)
    cafe=paint("184646",.39)
    pine=paint("102a28",.43)
    glow=lit("ffae5b",1.16)
    bulb=lit("ffdb8a",4.5)
    font.font_names=PackedStringArray(["Georgia","Times New Roman"])
    var box:=BoxMesh.new()
    box.size=Vector3.ONE
    unit.box=box
    var ball:=SphereMesh.new()
    ball.radial_segments=10
    ball.rings=5
    unit.ball=ball
    var leaf:=SphereMesh.new()
    leaf.radial_segments=5
    leaf.rings=2
    unit.leaf=leaf
    for key in ["tube","cone","pot"]:
        var m:=CylinderMesh.new()
        m.height=1.
        m.radial_segments=14
        m.rings=1
        m.top_radius=0.0 if key=="cone" else .5
        m.bottom_radius=.34 if key=="pot" else .5
        unit[key]=m

func paint(hex:String, rough:=.73, metallic:=0.) -> StandardMaterial3D:
    var key:="%s/%.3f/%.3f"%[hex,rough,metallic]
    if paints.has(key): return paints[key]
    var m:=StandardMaterial3D.new()
    m.albedo_color=Color(hex)
    m.roughness=rough
    m.metallic=metallic
    paints[key]=m
    return m

func lit(hex:String, power:float) -> StandardMaterial3D:
    var mat:=StandardMaterial3D.new()
    mat.albedo_color=Color(hex)
    mat.emission_enabled=true
    mat.emission=Color(hex)
    mat.emission_energy_multiplier=power
    return mat

func local(p:Vector3, yaw:=0.):
    frame=Transform3D(Basis(Vector3.UP,yaw),p)

func shape(kind:String,p:Vector3,s:Vector3,m:Material,b:=Basis.IDENTITY):
    if not batches.has(m): batches[m]={}
    if not batches[m].has(kind): batches[m][kind]=[]
    batches[m][kind].append(frame*Transform3D(b.scaled_local(s),p))

func box(p:Vector3,s:Vector3,m:Material,rot:=Vector3.ZERO):
    shape("box",p,s,m,Basis.from_euler(rot))

func ball(p:Vector3,s:Vector3,m:Material):
    shape("ball",p,s,m)

func cyl(p:Vector3,r:float,h:float,m:Material,kind:="tube"):
    shape(kind,p,Vector3(2*r,h,2*r),m)

func rod(a:Vector3,b:Vector3,r:float,m:Material):
    var dif:=b-a
    shape("tube",(a+b)*.5,Vector3(2*r,dif.length(),2*r),m,Basis(Quaternion(Vector3.UP,dif.normalized())))

func light(p:Vector3,reach:float,power:float,color:="ffbc72"):
    var l:=OmniLight3D.new()
    l.light_color=Color(color)
    l.omni_range=reach
    l.light_energy=power
    l.position=frame*p
    l.omni_attenuation=1.4
    add_child(l)
    lights.append([l,power])

func lettering(p:Vector3,words:String,size:float,ink:String,rot:=Vector3.ZERO):
    var l:=Label3D.new()
    l.font=font
    l.text=words
    l.font_size=92
    l.pixel_size=size/92.
    l.modulate=Color(ink)
    l.outline_size=0
    l.double_sided=false
    l.transform=frame*Transform3D(Basis.from_euler(rot),p)
    l.cast_shadow=GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
    add_child(l)

func flush():
    for m in batches:
        for kind in batches[m]:
            var list:Array=batches[m][kind]
            var mm:=MultiMesh.new()
            mm.transform_format=MultiMesh.TRANSFORM_3D
            mm.mesh=unit[kind]
            mm.instance_count=list.size()
            for j in list.size(): mm.set_instance_transform(j,list[j])
            var obj:=MultiMeshInstance3D.new()
            obj.multimesh=mm
            obj.material_override=m
            add_child(obj)
    batches.clear()

func sash(p:Vector3,w:float,h:float,on:bool,shutters:bool):
    var edge:=paint("755c49")
    box(p,Vector3(w+.13,h+.15,.14),edge)
    box(p+Vector3(0,0,.08),Vector3(w,h,.04),glow if on else glass)
    for i in [-1,0,1]:
        box(p+Vector3(i*w*.5,0,.128),Vector3(.055,h,.06),trim)
        box(p+Vector3(0,i*h*.5,.128),Vector3(w+.05,.065,.065),trim)
    for i in [-1,1]:
        if shutters:
            box(p+Vector3(i*w*.765,0,.08),Vector3(w*.42,h,.12),cafe)
            for j in 7:
                box(p+Vector3(i*w*.765,(j-3)*h*.128,.15),Vector3(w*.38,.044,.05),pine)
    box(p+Vector3(0,-h*.5-.085,.09),Vector3(w+.38,.135,.365),trim)
    box(p+Vector3(0,h*.5+.08,.07),Vector3(w+.24,.1,.23),trim)

func shopfront():
    # Recessed panes, timber panels, pilasters and a fabric valance.
    var golden:=lit("ffb457",.83)
    var shade:=lit("cf7d42",.62)
    var dark:=paint("563a29")
    box(Vector3(0,1.49,.05),Vector3(6.4,2.98,.19),pine)
    for i in 5:
        var x:float=(i-2)*1.2
        box(Vector3(x,1.43,.18),Vector3(1.12,2.74,.115),cafe)
        box(Vector3(x,.414,.247),Vector3(.925,.572,.054),pine)
        box(Vector3(x,.414,.285),Vector3(.846,.48,.047),cafe)
        var y:=1.746
        var is_door:=i==4
        box(Vector3(x,y,.253),Vector3(1.004,1.86,.065),shade if is_door else golden)
        # The near silhouettes of shelves and jars give the shop depth.
        for level in 2:
            var q:=1.09+.485*level
            if not is_door:
                box(Vector3(x,q,.314),Vector3(1.,.04,.048),dark)
                for j in 5:
                    var jar:=Vector3(x-.401+j*.2,q+.025,.317)
                    var h:=rng.randf_range(.095,.245)
                    var ink:Material=[dark,pine,paint("a44d25")][rng.randi_range(0,2)]
                    cyl(jar+Vector3.UP*h*.5,.053,h,ink)
                    cyl(jar+Vector3.UP*h,.032,.083,ink)
        for dx in [-.5,0.,.5]:
            box(Vector3(x+dx,y,.374),Vector3(.044,1.9,.057),pine)
        for dy in [-.925,-.02,.54,.925]:
            box(Vector3(x,y+dy,.378),Vector3(1.022,.045,.05),pine)
        if is_door:
            rod(Vector3(x-.35,.94,.43),Vector3(x-.35,1.3,.43),.023,brass)
            box(Vector3(x,.045,.315),Vector3(1.158,.075,.415),granite)
            box(Vector3(x,1.98,.403),Vector3(.64,.19,.035),pine)
            lettering(Vector3(x,1.975,.426),"OPEN",.112,"ffe7ad")
        else:
            box(Vector3(x,.78,.324),Vector3(1.18,.078,.318),pine)
    for i in 6:
        var x:float=-3.+i*1.2
        box(Vector3(x,1.438,.255),Vector3(.118,2.88,.283),cafe)
        for y in [.175,2.71]:
            box(Vector3(x,y,.29),Vector3(.191,.227,.32),pine)
            box(Vector3(x,y+.104,.29),Vector3(.205,.028,.328),brass)
    box(Vector3(0,3.48,.16),Vector3(6.72,.67,.35),pine)
    for y in [3.225,3.729]:
        box(Vector3(0,y,.348),Vector3(6.5,.018,.018),brass)
    lettering(Vector3(0,3.47,.35),"T H E    R A I N    C A F É",.36,"ffdd96")
    for i in 23:
        var x:float=(i-11)*.29
        var fabric:Material=paint("a83c29") if i%2==0 else trim
        box(Vector3(x,2.966,1.),Vector3(.291,.05,1.591),fabric,Vector3(.254,0,0))
        box(Vector3(x,2.68,1.765),Vector3(.291,.185,.052),fabric)
        ball(Vector3(x,2.593,1.765),Vector3(.288,.174,.05),fabric)
    for x in [-3.22,3.22]:
        rod(Vector3(x,2.34,.23),Vector3(x,2.76,1.75),.027,metal)
    for x in [-2.3,0.,2.3]:
        light(Vector3(x,1.98,1.036),3.35,.91)
    # Projecting sign hung from two brass pins.
    var x:=3.43
    rod(Vector3(x,3.46,.0),Vector3(x,3.46,1.63),.038,metal)
    rod(Vector3(x,3.71,.0),Vector3(x,3.46,.91),.025,metal)
    for z in [.74,1.24]:
        rod(Vector3(x,3.46,z),Vector3(x,3.13,z),.016,brass)
    var centre:=Vector3(x,2.85,1.)
    var direction:=Basis(Vector3.BACK,-PI/2)
    shape("tube",centre,Vector3(.998,.105,.998),brass,direction)
    shape("tube",centre,Vector3(.93,.125,.93),pine,direction)
    for j in [-1,1]:
        lettering(centre+Vector3(j*.07,0,0),"Café",.288,"ffdf97",Vector3(0,j*PI/2,0))

func building(origin:Vector3,yaw:float,w:float,levels:int,col:Material,detail_level:int):
    local(origin,yaw)
    var ht:=3.95+levels*2.75
    box(Vector3(0,ht*.5,-2.7),Vector3(w,ht,5.4),col)
    box(Vector3(0,.24,.057),Vector3(w,.48,.116),granite if detail_level>0 else plaster)
    for y in [3.896,ht-.1,ht+.104]:
        box(Vector3(0,y,.083),Vector3(w+.09,.18,.31),trim)
    var count:=maxi(2,floori(w/2.3))
    for j in levels:
        for i in count:
            var x:float=((i+.5)/count-.5)*w
            sash(Vector3(x,5.27+j*2.75,.01),1.08,1.68,rng.randf()<.24,detail_level>0)
    if detail_level==2:
        shopfront()
    else:
        for i in count:
            var x:float=((i+.5)/count-.5)*w
            sash(Vector3(x,1.72,.01),1.38,2.32,rng.randf()<.43,false)
    var roof:=paint("3d4650")
    for side in [-1,1]:
        box(Vector3(0,ht+.82,-2.7+side*1.475),Vector3(w+.23,.22,3.56),roof,Vector3(side*.55,0,0))
    box(Vector3(w*.24,ht+1.944,-2.23),Vector3(.65,2.25,.59),col)
    box(Vector3(w*.24,ht+3.04,-2.23),Vector3(.81,.17,.75),roof)
    var drain:=Vector3(w*.5-.193,0,.192)
    rod(drain,drain+Vector3.UP*ht,.074,metal)
    for i in 5:
        cyl(drain+Vector3.UP*(.31+i*1.78),.092,.11,metal)
    flush()
