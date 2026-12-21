extends Node

const Loader = preload("res://loader.gd")
const MODES = ["ends","curve","five","pca","ntc","mix"]
const DECODERS = ["base_hi","gate_hi","base_lo","gate_lo"]
@export var adaptive := false
const TITLES = ["BCn · 干湿首尾","BCn · 首尾与拟合曲线","BCn · 五个状态","PCA · 直接存 BC7","PCA + NTC · 加载时转 BC7","混合方案 · 按材质选择"]
const NAMES = ["沙地","岩石","木材","砖面"]
var RS := RenderingServer
const ANGLES = [0.08,0.55,1.15]
var viewport: SubViewport
var camera: Camera3D
var tiles: Array[MeshInstance3D] = []
var blank := StandardMaterial3D.new()
var moisture: ImageTexture
var loader
var base: String
var dest: String
var args := OS.get_cmdline_user_args()
var stage := 0.4
var light := 0.55
var variation := 0.45
var current := "ntc"

func arg_value(key: String, fallback: String) -> String:
    var idx := args.find(key)
    return args[idx+1] if idx>=0 and idx+1<args.size() else fallback

func _ready():
    var root := ProjectSettings.globalize_path("res://").path_join("../..").simplify_path()
    var project := "godot_adaptive_v1" if adaptive else "godot_weather_v1"
    base = arg_value("--assets",root.path_join("outputs/runs/"+project))
    if not adaptive and FileAccess.file_exists("res://data/bundles/mix/assets.json"):
        base = ProjectSettings.globalize_path("res://data")
    dest = arg_value("--out",base.path_join("results"))
    var sdk := root.path_join("outputs/runs/ntc_sdk/official/bin/windows-x64/ntc-cli.exe")
    var source := FileAccess.get_file_as_string("res://lighting.txt" if FileAccess.file_exists("res://lighting.txt") else root.path_join("src/weather.glsl"))
    loader = Loader.new(base,sdk,source,arg_value("--cache",base.path_join("cache")))
    current = arg_value("--mode","gate_hi" if adaptive else "mix")
    if not current in (DECODERS if adaptive else MODES) or not FileAccess.file_exists(base.path_join("bundles/"+current+"/assets.json")) or source.is_empty():
        push_error("Missing assets or shader. Run " + ("scripts.godot_adaptive_pack" if adaptive else "scripts.godot_pack"))
        get_tree().quit(1)
        return
    print("Device ",RS.get_video_adapter_name()," ",RS.get_current_rendering_driver_name())
    make_world()
    if "--bench" in args or "--capture" in args or (adaptive and "--sequence" in args):
        if DirAccess.dir_exists_absolute(dest):
            push_error("Use a new output folder")
            get_tree().quit(1)
            return
        DirAccess.make_dir_recursive_absolute(dest)
        if "--bench" in args:
            await benchmark()
        elif adaptive and "--sequence" in args:
            await sequence()
        else:
            await capture()
        get_tree().quit()
    else:
        await interactive()

func make_world():
    viewport = SubViewport.new()
    viewport.own_world_3d = true
    viewport.render_target_update_mode = SubViewport.UPDATE_ALWAYS
    add_child(viewport)
    camera = Camera3D.new()
    camera.projection = Camera3D.PROJECTION_ORTHOGONAL
    camera.position = Vector3(0,0,3)
    viewport.add_child(camera)
    camera.current = true
    RS.viewport_set_measure_render_time(viewport.get_viewport_rid(),true)
    var image := Image.create_empty(128,128,false,Image.FORMAT_R8)
    var noise := FastNoiseLite.new()
    noise.seed = 43
    noise.frequency = 0.045
    for y in 128:
        for x in 128:
            var r := clampf(noise.get_noise_2d(x,y)*0.85+0.5,0.0,1.0)
            image.set_pixel(x,y,Color(r,0,0))
    moisture = ImageTexture.create_from_image(image)

func layout(size: Vector2i, single: bool, columns := 2):
    for tile in tiles:
        tile.free()
    tiles.clear()
    viewport.size = size
    var span := float(size.x)/size.y * (1.0 if single else 2.0/columns)
    camera.size = 1.0 if single else 2.0
    for i in (1 if single else columns*2):
        var tile := MeshInstance3D.new()
        var quad := QuadMesh.new()
        quad.size = Vector2(span,1)
        tile.mesh = quad
        tile.material_override = blank
        if not single:
            tile.position = Vector3((i%columns-(columns-1)*0.5)*span,0.5-floorf(float(i)/columns),0)
        viewport.add_child(tile)
        tiles.append(tile)

func apply_state():
    for tile in tiles:
        var mat := tile.material_override as ShaderMaterial
        if mat:
            mat.set_shader_parameter("progress",stage)
            mat.set_shader_parameter("light_angle",light)
            mat.set_shader_parameter("variation",variation)

func assign(tile: MeshInstance3D, mat: ShaderMaterial):
    mat.set_shader_parameter("moisture",moisture)
    tile.material_override = mat

func load_set(mode: String):
    loader.payload_bytes = 0
    var items = loader.manifest(mode)
    for i in items.size():
        assign(tiles[i],loader.material(mode,items[i]))
    current = mode
    apply_state()

func settle(n: int):
    for i in n:
        await RS.frame_post_draw

func gpu_ms() -> float:
    return RS.viewport_get_measured_render_time_gpu(viewport.get_viewport_rid())

func texture_bytes() -> int:
    return RS.get_rendering_info(RS.RENDERING_INFO_TEXTURE_MEM_USED)

func write_json(file: String, obj):
    FileAccess.open(dest.path_join(file),FileAccess.WRITE).store_string(JSON.stringify(obj,"  ")+"\n")

func benchmark():
    var resolution := Vector2i(3840,2160) if "--uhd" in args else Vector2i(1920,1080)
    layout(resolution,false,4 if adaptive else 2)
    var rounds := int(arg_value("--rounds","9" if adaptive else "6"))
    var frames := int(arg_value("--frames","240"))
    var warm := int(arg_value("--warm","120"))
    var results := []
    await settle(40)
    var order := DECODERS.duplicate() if adaptive else ["ntc","five","ends","pca","curve","mix"]
    if adaptive and "--gate-first" in args:
        order = ["gate_hi","base_hi","gate_lo","base_lo"]
    for r in rounds:
        for k in order:
            for tile in tiles:
                tile.material_override = blank
            await settle(14)
            var before := texture_bytes()
            var start := Time.get_ticks_usec()
            var n: int = loader.log_rows.size()
            load_set(k)
            var load_ms := (Time.get_ticks_usec()-start)/1000.0
            stage = 0.47
            apply_state()
            await settle(3)
            var image := viewport.get_texture().get_image()
            var ready_ms := (Time.get_ticks_usec()-start)/1000.0
            if r==0:
                image.save_png(dest.path_join(k+".png"))
            image = null
            await settle(warm)
            var after := texture_bytes()
            var samples := []
            var cpu := []
            for j in frames:
                stage = 0.5-0.46*cos(TAU*float(j)/frames)
                apply_state()
                await RS.frame_post_draw
                samples.append(gpu_ms())
                cpu.append(RS.viewport_get_measured_render_time_cpu(viewport.get_viewport_rid()))
            var row := {"mode":k,"round":r,"before":before,"after":after,"bytes":after-before,
                        "payload":loader.payload_bytes,"load_ms":load_ms,"ready_ms":ready_ms,
                        "transcodes":loader.log_rows.slice(n),"gpu":samples,"cpu":cpu}
            results.append(row)
            samples = samples.duplicate()
            samples.sort()
            print("RUN ",r," ",k," tex ",after-before," payload ",loader.payload_bytes," load ",load_ms," gpu ",samples[frames>>1])
        order.push_back(order.pop_front())
    write_json("timing.json",{"engine":Engine.get_version_info().string, "device":RS.get_video_adapter_name(),
        "driver":RS.get_current_rendering_driver_name(),"method":RS.get_current_rendering_method(),
        "size":[viewport.size.x,viewport.size.y],"rounds":rounds,"frames":frames,"warm":warm,"runs":results})

func capture():
    variation = 0.0
    var held = JSON.parse_string(FileAccess.get_file_as_string(base.path_join("reference/test.json")))
    for item in loader.manifest("base_hi" if adaptive else "mix"):
        var n := int(item.size)
        layout(Vector2i(n,n),true)
        var folder := dest.path_join(item.id)
        DirAccess.make_dir_recursive_absolute(folder)
        await settle(5)
        for k in (DECODERS if adaptive else MODES)+["ref"]:
            if k!="ref":
                assign(tiles[0],loader.material(k,item))
            for t in held[item.id]:
                if k=="ref":
                    assign(tiles[0],loader.material(k,item,int(t)))
                stage = float(t)/item.duration
                for j in ANGLES.size():
                    light = ANGLES[j]
                    apply_state()
                    await settle(2)
                    var image := viewport.get_texture().get_image()
                    image.convert(Image.FORMAT_RGB8)
                    var file := folder.path_join("%d_%d_%s.rgb" % [int(t),j,k])
                    FileAccess.open(file,FileAccess.WRITE).store_buffer(image.get_data())
        print("CAPTURE ",item.id)
    write_json("capture.json",{"transcodes":loader.log_rows,"angles":ANGLES})

func sequence():
    layout(Vector2i(1024,512),false,4)
    variation = 0.
    var steps := int(arg_value("--steps","120"))
    for k in ["base_hi","gate_hi"]:
        load_set(k)
        await settle(6)
        for i in steps+1:
            stage = float(i)/steps
            apply_state()
            await settle(2)
            var image := viewport.get_texture().get_image()
            image.convert(Image.FORMAT_RGB8)
            var file := dest.path_join("%s_%03d.rgb" % [k,i])
            FileAccess.open(file,FileAccess.WRITE).store_buffer(image.get_data())
    write_json("sequence.json",{"steps":steps,"angle":light,"variation":variation,"order":loader.manifest("gate_hi")})

func interactive():
    Engine.max_fps = 60
    get_window().content_scale_size = Vector2i(1280,800)
    get_window().content_scale_mode = Window.CONTENT_SCALE_MODE_CANVAS_ITEMS
    if adaptive:
        var panel = load("res://adaptive_ui.gd").new()
        add_child(panel)
        panel.setup(self)
        if "--preview" in args:
            await panel.preview(dest)
            get_tree().quit()
        return
    layout(Vector2i(760,760),false)
    var ui = load("res://interface.gd").new()
    add_child(ui)
    ui.setup(self)
    if "--preview" in args:
        DirAccess.make_dir_recursive_absolute(dest)
        for i in MODES.size():
            if ui.choices[i].disabled:
                continue
            ui.choose(i)
            ui.time.value = 23+i
            ui.lamp.value = 14+i
            await settle(3)
        ui.reset()
        await settle(30)
        get_viewport().get_texture().get_image().save_png(dest.path_join("preview.png"))
        get_tree().quit()
