extends "res://street/structures.gd"

var nature

func bench(p:Vector3):
    local(p,-PI/2)
    for i in 5:
        box(Vector3(0,.484,.242-i*.122),Vector3(2.18,.075,.109),wood)
    for i in 4:
        var y:=.618+.136*i
        box(Vector3(0,y,-.283-i*.027),Vector3(2.18,.12,.069),wood,Vector3(-.183,0,0))
        for x in [-.84,.84]:
            ball(Vector3(x,y,-.247-i*.027),Vector3(.036,.036,.016),brass)
    for x in [-.84,.84]:
        box(Vector3(x,.418,0),Vector3(.075,.091,.65),metal)
        for side in [-1,1]:
            var a:=Vector3(x,.031,.277*side)
            rod(a,Vector3(x,.44,.178*side),.039,metal)
            cyl(a,.069,.048,metal)
        rod(Vector3(x,.4,-.29),Vector3(x,1.11,-.433),.045,metal)
        rod(Vector3(x,.436,.194),Vector3(x,.695,.23),.03,metal)
        rod(Vector3(x,.695,.23),Vector3(x,.703,-.36),.032,metal)
        ball(Vector3(x,.695,.237),Vector3.ONE*.084,brass)
        box(Vector3(x,.73,-.028),Vector3(.108,.05,.478),wood)

func lamp(p:Vector3,with_light:bool):
    local(p)
    cyl(Vector3(0,.24,0),.121,.48,metal,"pot")
    cyl(Vector3(0,.066,0),.206,.126,metal)
    cyl(Vector3(0,1.65,0),.061,3.04,metal)
    for y in [.49,.57,2.894,2.96,3.07]:
        cyl(Vector3(0,y,0),.093,.059,metal)
    cyl(Vector3(0,3.19,0),.256,.24,metal,"pot")
    cyl(Vector3(0,3.566,0),.259,.524,bulb,"pot")
    for i in 6:
        var offset:=Vector3(cos(i*PI/3),0,sin(i*PI/3))
        rod(offset*.192+Vector3.UP*3.294,offset*.271+Vector3.UP*3.84,.02,metal)
    cyl(Vector3(0,3.848,0),.342,.07,metal)
    cyl(Vector3(0,4.024,0),.336,.3,metal,"cone")
    ball(Vector3(0,4.19,0),Vector3.ONE*.123,brass)
    if with_light: light(Vector3(0,3.45,0),6.9,4.6)

func foliage(p:Vector3,extent:Vector3,count:int,colors:Array,sz:float):
    for j in count:
        var v:=Vector3(rng.randfn(),rng.randfn(),rng.randfn()).normalized()
        var pos:=p+v*extent*pow(rng.randf(),.43)
        var spin:=Vector3(rng.randf_range(-.85,.85),rng.randf_range(-PI,PI),rng.randf_range(-.7,.7))
        var c:int=clampi(int((.65+v.y*.45+rng.randf_range(-.5,.3))*colors.size()),0,colors.size()-1)
        shape("leaf",pos,Vector3(1.,.24,.59)*sz*rng.randf_range(.68,1.33),colors[c],Basis.from_euler(spin))

func tree(p:Vector3,nearby:bool):
    if nature:
        nature.tree(p,nearby)
        return
    local(p)
    var bark:=paint("4c3b30")
    var crown:=[paint("283d22"),paint("50632a"),paint("809334"),paint("b7ae3a"),paint("dbba47")]
    var mid:=Vector3(.1,2.34,-.122)
    var top:=Vector3(-.24,4.29,.014)
    rod(Vector3.ZERO,mid,.174,bark)
    rod(mid,top,.124,bark)
    for j in 10:
        var a:float=j*2.4
        var radius:=rng.randf_range(.85,2.04)
        var tip:=Vector3(cos(a)*radius,3.52+j*.256,sin(a)*radius)
        var start:=mid.lerp(top,float(j)*.08)
        var elbow:=start.lerp(tip,.65)+Vector3.UP*.25
        rod(start,elbow,.072,bark)
        rod(elbow,tip,.044,bark)
        var e:=Vector3(1.122,.81,1.14)
        for i in 6:
            var pos:=tip+Vector3(rng.randf_range(-.58,.58),rng.randf_range(-.35,.35),rng.randf_range(-.56,.56))
            shape("leaf",pos,e*rng.randf_range(.89,1.37),crown[rng.randi_range(0,2)])
        foliage(tip,e,281 if nearby else 88,crown,.246 if nearby else .375)
    flush()

func planter(p:Vector3,r:float,flowers:bool):
    if nature:
        nature.planter(p,flowers)
        return
    local(p)
    var clay:=paint("a54e30")
    cyl(Vector3(0,r*.74,0),r,1.48*r,clay,"pot")
    cyl(Vector3(0,r*1.33,0),1.078*r,.27*r,clay)
    cyl(Vector3(0,r*1.48,0),.942*r,.03*r,sand)
    var above:=Vector3.UP*r*1.99
    foliage(above,Vector3(1.28,.92,1.28)*r,136,[paint("203920"),paint("546c32"),paint("839e3d")],r*.8)
    if flowers:
        for k in 29:
            var a:=rng.randf()*TAU
            var pos:=above+Vector3(cos(a),rng.randf_range(.4,.951),sin(a))*r
            ball(pos,Vector3.ONE*r*.28,paint("de6440") if k%3==0 else paint("ffc94e"))

func courtyard():
    local(Vector3.ZERO)
    box(Vector3(-2.13,-.21,-9),Vector3(5.18,.16,55),rock)
    for side in [-1,1]:
        var x:float=.443 if side==1 else -4.714
        box(Vector3(x+side*2.05,-.102,-9),Vector3(4.1,.204,55),paving)
        for j in range(-42,22):
            box(Vector3(x,.0-.073,j*.834),Vector3(.236,.18,.822),granite)
        for j in range(-8,5):
            if j==0 or (j==1 and side==1) or (j==-1 and side==1): continue
            var pos:=Vector3(x+.27*side,0,j*3.63)
            cyl(pos+Vector3.UP*.329,.071,.66,metal)
            cyl(pos+Vector3.UP*.57,.077,.064,brass)
            ball(pos+Vector3.UP*.664,Vector3.ONE*.154,metal)
    # Recessed sandy beds, stone coping and a few exposed pebbles.
    for pos in [Vector3(1.17,0,2.94),Vector3(.97,0,-5.36),Vector3(-5.59,0,-1.82)]:
        box(pos+Vector3.UP*.067,Vector3(1.12,.128,2.28),sand)
        for s in [-1,1]:
            box(pos+Vector3(.606*s,.094,0),Vector3(.107,.186,2.53),granite)
            box(pos+Vector3(0,.094,1.197*s),Vector3(1.1,.186,.126),granite)
        if nature:
            nature.bed(pos)
        else:
            for j in 47:
                var edge:Vector3=pos+Vector3(rng.randf_range(-.514,.514),.131,rng.randf_range(-1.1,1.1))
                var radius:=rng.randf_range(.034,.146)
                ball(edge,Vector3(1.,.6,.84)*radius,granite)
    if nature:
        nature.litter()
    else:
        for j in 450:
            var p:=Vector3(rng.randf_range(-6.,3.56),.009,rng.randf_range(-12.,8.))
            if p.x < .32 and p.x> -4.58: p.y=-.124
            if abs(p.x-.45)<.14: p.y=.025
            var yellow:Material=[paint("c98427"),paint("ceac41"),paint("99502b")][j%3]
            shape("leaf",p,Vector3(.097,.009,.056),yellow,Basis(Vector3.UP,rng.randf()*PI))
    flush()
    bench(Vector3(3.035,0,-.745))
    planter(Vector3(3.04,0,.765),.339,true)
    planter(Vector3(3.17,0,-2.23),.302,false)
    planter(Vector3(3.33,0,3.22),.371,true)
    # Pavement menu board.
    local(Vector3(2.59,0,-2.77),-.93)
    for dir in [-1,1]:
        var r:=Vector3(-.228*dir,0,0)
        box(Vector3(0,.595,.136*dir),Vector3(.615,.873,.036),pine,r)
        for x in [-.325,.325]:
            box(Vector3(x,.57,.137*dir),Vector3(.055,1.18,.052),wood,r)
        for h in [.145,1.034]:
            box(Vector3(0,h,(.278-.246*h)*dir),Vector3(.65,.05,.052),wood,r)
    lettering(Vector3(0,.8,.13),"MENU",.127,"ffe2a9",Vector3(-.228,0,0))
    lettering(Vector3(0,.515,.193),"Espresso\nCroissant\nTea",.088,"e8e1ca",Vector3(-.228,0,0))
    for p in [Vector3(.82,0,-3.68),Vector3(-5.13,0,1.247),Vector3(-5.06,0,-8.86),Vector3(.762,0,-12.164),Vector3(-5.03,0,-18.1)]:
        lamp(p,p.z> -13.)
    flush()
    for p in [Vector3(1.41,0,3.82),Vector3(1.,0,-5.85),Vector3(-5.63,0,-1.9),Vector3(-5.8,0,-12.),Vector3(1.,0,-17.)]:
        tree(p,p.z> -9.)
    for i in 3:
        local(Vector3(-2.,0,-4.2-7.88*i))
        var last:=Vector3(-6.,5.,0)
        for j in 25:
            var t:=j/24.
            var p:=Vector3(-6.+t*12.,5.-sin(t*PI)*1.2,0)
            if j>0: rod(last,p,.012,metal)
            rod(p,p+Vector3.DOWN*.084,.017,metal)
            ball(p+Vector3.DOWN*.131,Vector3(.076,.124,.076),bulb)
            last=p
    flush()

func build(surfaces):
    init_materials(surfaces)
    if not "--simple" in OS.get_cmdline_user_args():
        nature=preload("res://street/nature.gd").new()
        if not nature.setup(self):
            push_warning("Street props unavailable, using simple geometry.")
            nature=null
    courtyard()
    # Preserve the original shop layout independently of vegetation scatter.
    rng.state=-2208744754082427105
    building(Vector3(4.1,0,0),-PI/2,8.,2,brick,2)
    for j in range(-4,2):
        if j!=0:
            building(Vector3(4.1,0,j*8.),-PI/2,8.,rng.randi_range(1,3),paint(["c8976c","997761","d4c8a8"][abs(j)%3]),1)
        building(Vector3(-7.78,0,8.*j+1.25),PI/2,8.,rng.randi_range(1,3),paint(["8b9b91","daa378","ac6d50"][abs(j)%3]),1)
    building(Vector3(-1.85,0,-32.02),0.,14.,3,paint("cbaa84"),0)
