extends Node3D

const Loader=preload("res://street/street_loader.gd")
const Avenue=preload("res://street/avenue.gd")
const Hud=preload("res://street/hud.gd")
const Rain=preload("res://street/rain.gd")
const IDS=["wood","rock","sand","brick"]
const CAMERAS=[
    [Vector3(-3.4,1.23,5.12),Vector3(2.19,1.55,-1.76),53.],
    [Vector3(.37,1.25,.72),Vector3(3.12,.806,-.71),50.],
    [Vector3(-1.76,.667,3.01),Vector3(-.78,.949,-3.84),55.],
    [Vector3(-.32,1.27,3.36),Vector3(1.24,.346,2.32),53.],
    [Vector3(2.28,1.39,-4.95),Vector3(4.02,1.55,-3.12),47.]
]
var camera:=Camera3D.new()
var env:=Environment.new()
var sun:=DirectionalLight3D.new()
var street:=Avenue.new()
var materials: Array[ShaderMaterial]=[]
var loader
var elapsed:=0.
var rain:=1.
var raining:=true
var intro:=3.
var clock:=0.
var play:=false
var film:=true
var ends:=false
var durations:Array[float]=[]
var args:=OS.get_cmdline_user_args()
var current:=0
var hud:=Hud.new()
var drops:=Rain.new()
var lamp_lock:=false
var daylight:=0.
var haze:=0.
var dragging:=false
var view_angles:=Vector3.ZERO
var offset:=Vector2.ZERO
var manual:=false

func arg(key:String, fallback:String):
    var i:=args.find(key)
    return args[i+1] if i>=0 and i+1<args.size() else fallback

func _ready():
    get_window().content_scale_size=Vector2i(1280,800)
    get_window().content_scale_mode=Window.CONTENT_SCALE_MODE_CANVAS_ITEMS
    get_window().content_scale_aspect=Window.CONTENT_SCALE_ASPECT_EXPAND
    var root:=ProjectSettings.globalize_path("res://").path_join("../..").simplify_path()
    var base:String=arg("--assets",root.path_join("outputs/runs/godot_adaptive_v1"))
    if not FileAccess.file_exists(base.path_join("bundles/gate_hi/assets.json")):
        push_error("Build the Godot material bundle with scripts.godot_adaptive_pack first")
        get_tree().quit(1)
        return
    var sdk:=root.path_join("outputs/runs/ntc_sdk/official/bin/windows-x64/ntc-cli.exe")
    loader=Loader.new(base,sdk,FileAccess.get_file_as_string("res://street/surface.gdshader.txt"),base.path_join("cache"))
    var detail:=FastNoiseLite.new()
    detail.seed=811
    detail.frequency=.024
    detail.fractal_octaves=6
    var img:=detail.get_seamless_image(512,512)
    img.generate_mipmaps()
    var tex:=ImageTexture.create_from_image(img)
    var items:={}
    for item in loader.manifest("gate_hi"): items[item.id]=item
    for id in IDS:
        var m:ShaderMaterial=loader.material("gate_hi",items[id])
        m.set_shader_parameter("detail_tex",tex)
        durations.append(1800. if id=="sand" else float(items[id].duration))
        materials.append(m)
    for i in 2: materials.append(materials[1].duplicate(false))
    for i in materials.size(): materials[i].set_shader_parameter("surface_kind",i)
    lighting()
    add_child(street)
    street.build(materials)
    add_child(drops)
    add_child(camera)
    camera.current=true
    camera.near=.06
    camera.far=82.
    set_view(0)
    add_child(hud)
    hud.setup(self)
    apply_state()
    print("Street / ",RenderingServer.get_current_rendering_method()," / ",RenderingServer.get_video_adapter_name()," / ",loader.payload_bytes," texture bytes")
    if "--preview" in args or "--bench" in args or "--record" in args:
        manual=true
        var dest:String=arg("--out",base.path_join("street"))
        if DirAccess.dir_exists_absolute(dest):
            push_error("Select a new output directory")
            get_tree().quit(1)
            return
        DirAccess.make_dir_recursive_absolute(dest)
        var checks=load("res://street/verify.gd").new()
        await checks.run(self,dest)
        get_tree().quit()
    else:
        Engine.max_fps=60

func lighting():
    var node:=WorldEnvironment.new()
    node.environment=env
    add_child(node)
    var sky:=Sky.new()
    var s:=ProceduralSkyMaterial.new()
    s.sky_top_color=Color("547996")
    s.sky_horizon_color=Color("ffe2bc")
    s.ground_horizon_color=s.sky_horizon_color
    s.ground_bottom_color=Color("4b4844")
    sky.sky_material=s
    env.background_mode=Environment.BG_SKY
    env.sky=sky
    env.ambient_light_source=Environment.AMBIENT_SOURCE_COLOR
    env.ambient_light_color=Color("bed7ee")
    env.ambient_light_energy=.79
    env.tonemap_mode=Environment.TONE_MAPPER_ACES
    env.tonemap_exposure=1.14
    env.tonemap_white=5.9
    env.ssao_enabled=true
    env.ssao_radius=.72
    env.ssao_intensity=2.2
    env.ssr_enabled=true
    env.ssr_max_steps=100
    env.glow_enabled=true
    env.glow_intensity=.61
    env.fog_enabled=true
    env.fog_light_color=Color("7b9dbb")
    env.fog_density=.026
    env.fog_sky_affect=.57
    add_child(sun)
    sun.light_color=Color("ffdda3")
    sun.light_energy=2.7
    sun.shadow_enabled=true
    sun.directional_shadow_max_distance=45.
    sun.shadow_bias=.05
    sun.shadow_blur=1.45
    sun.look_at(Vector3(.57,-1.,.62),Vector3.UP)
    get_viewport().msaa_3d=Viewport.MSAA_2X

func set_view(i:int):
    current=i
    camera.position=CAMERAS[i][0]
    camera.fov=CAMERAS[i][2]
    camera.look_at(CAMERAS[i][1],Vector3.UP)
    view_angles=camera.rotation
    offset=Vector2.ZERO
    if hud.is_inside_tree(): hud.refresh()

func seconds() -> float:
    # Preserve absolute source times while accelerating the long brick tail.
    var tail:=maxf(0.,(elapsed-.67)/.33)
    return 3300.*elapsed+(durations[3]-3300.)*tail*tail

func progress(i:int) -> float:
    return clampf(seconds()/durations[i],0.,1.)

func apply_state():
    if not lamp_lock:
        daylight=smoothstep(.0,.48,elapsed)
        haze=rain*.011
    var light:=daylight
    env.fog_light_energy=lerpf(.47,.76,light)
    env.fog_density=lerpf(.028,.011,light)+haze
    env.ambient_light_energy=lerpf(.29,.63,light)
    env.background_energy_multiplier=lerpf(.27,.79,light)
    env.tonemap_exposure=lerpf(.81,.96,light)
    env.glow_intensity=.54
    sun.light_energy=lerpf(.14,2.05,light)
    sun.light_color=Color("b0dbff").lerp(Color("ffda96"),light)
    for entry in street.lights: entry[0].light_energy=entry[1]*lerpf(.88,.19,light)
    drops.weather(clock,rain)
    if street.nature: street.nature.weather(clock,rain)
    for i in materials.size():
        var m:=materials[i]
        m.set_shader_parameter("progress",progress(i if i<4 else 1))
        m.set_shader_parameter("variation",.19)
        m.set_shader_parameter("rain",rain)
        m.set_shader_parameter("clock",clock)
        m.set_shader_parameter("endpoints",ends)
        m.set_shader_parameter("film",film)
    if hud.is_inside_tree(): hud.refresh()

func toggle_play():
    intro=0.
    if raining:
        raining=false
        play=true
    elif elapsed>=1.:
        elapsed=0.
        play=true
    else:
        play=not play
    apply_state()

func toggle_rain():
    intro=0.
    raining=not raining
    play=false
    if raining: elapsed=0.
    apply_state()

func scrub(t:float):
    intro=0.
    raining=false
    rain=0.
    elapsed=clampf(t,0.,1.)
    play=false
    apply_state()

func toggle_response():
    ends=not ends
    apply_state()

func toggle_light():
    lamp_lock=not lamp_lock
    apply_state()

func set_daylight(value:float):
    lamp_lock=true
    daylight=clampf(value,0.,1.)
    apply_state()

func toggle_film():
    film=not film
    apply_state()

func advance(delta:float):
    clock+=delta
    if intro>0.:
        intro-=delta
        if intro<=0.:
            delta=-intro
            toggle_play()
    rain=move_toward(rain,1. if raining else 0.,delta*1.44)
    if play:
        elapsed=minf(1.,elapsed+delta/32.)
        if elapsed>=1.: play=false
    apply_state()

func _process(delta:float):
    if not manual and is_node_ready() and (play or raining or rain>0.):
        advance(delta)

func _input(event):
    if manual: return
    if event is InputEventKey and event.pressed and not event.echo:
        match event.keycode:
            KEY_SPACE: toggle_play()
            KEY_R: toggle_rain()
            KEY_H: hud.visible=not hud.visible
            KEY_A: toggle_response()
            KEY_F: toggle_film()
            KEY_L: toggle_light()
            KEY_LEFT: set_daylight(daylight-.1)
            KEY_RIGHT: set_daylight(daylight+.1)
            KEY_1,KEY_2,KEY_3,KEY_4,KEY_5: set_view(event.keycode-KEY_1)
            _: return
        get_viewport().set_input_as_handled()
    if event is InputEventMouseButton and not event.pressed:
        dragging=false

func _unhandled_input(event):
    if manual: return
    if event is InputEventMouseButton and event.pressed:
        match event.button_index:
            MOUSE_BUTTON_LEFT: dragging=true
            MOUSE_BUTTON_RIGHT: set_view(current)
            MOUSE_BUTTON_WHEEL_UP: camera.fov=maxf(24.,camera.fov-3.)
            MOUSE_BUTTON_WHEEL_DOWN: camera.fov=minf(73.,camera.fov+3.)
    elif event is InputEventMouseMotion and dragging:
        offset-=event.relative*.0035
        offset=offset.clamp(Vector2(-.77,-.5),Vector2(.77,.5))
        camera.rotation=view_angles+Vector3(offset.y,offset.x,0.)
