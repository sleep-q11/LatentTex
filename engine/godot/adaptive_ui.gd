extends "res://interface.gd"

const LABELS := ["木材干燥","岩石干燥","沙地干燥","砖面干燥","涂漆金属锈蚀","水泥找平","木材老化","皮革老化"]
const VIEWS := ["基线","自适应","拖动分屏","差值 ×12"]
const COMPOSITE := """
shader_type canvas_item;
render_mode unshaded;
uniform int view_mode;
uniform float split_x;
void fragment(){
    vec2 p = vec2(UV.x*.5,UV.y);
    vec3 original = texture(TEXTURE,p).rgb;
    vec3 adaptive = texture(TEXTURE,p+vec2(.5,0.)).rgb;
    vec3 rgb = adaptive;
    if(view_mode==0){
        rgb = original;
    }else if(view_mode==2){
        rgb = UV.x < split_x ? original : adaptive;
        if(abs(UV.x-split_x)<.0013) rgb=vec3(.55,1.,.86);
    }else if(view_mode==3){
        rgb = clamp(abs(original-adaptive)*12.,vec3(0.),vec3(1.));
    }
    COLOR = vec4(rgb,1.);
}
"""
var composite := ShaderMaterial.new()
var selected := 4
var view := 2
var low := false
var modes: Array[Button] = []
var rates: Array[Button] = []
var legend: Label
var stamp: Label
var items: Array
var dragging := false

func setup(owner_node):
    lab = owner_node
    low = lab.current.ends_with("_lo")
    items = lab.loader.manifest("gate_hi")
    if items.size()!=LABELS.size():
        lab.loader.fail("Missing test materials")
        return
    # Rasterize both decoders in the same pass with matching UVs and lighting.
    lab.layout(Vector2i(1520,760),true)
    lab.tiles[0].mesh.size = Vector2.ONE
    lab.tiles[0].position.x = -0.5
    var other := MeshInstance3D.new()
    other.mesh = lab.tiles[0].mesh
    other.position.x = 0.5
    lab.viewport.add_child(other)
    lab.tiles.append(other)
    face.font_names = PackedStringArray(["Microsoft YaHei UI","Microsoft YaHei","Noto Sans CJK SC"])
    var bg := ColorRect.new()
    bg.size = Vector2(1280,800)
    bg.color = Color("#102028")
    add_child(bg)
    var screen := TextureRect.new()
    screen.texture = lab.viewport.get_texture()
    screen.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
    screen.position = Vector2(20,20)
    screen.size = Vector2(760,760)
    composite.shader = Shader.new()
    composite.shader.code = COMPOSITE
    composite.set_shader_parameter("split_x",0.5)
    screen.material = composite
    screen.gui_input.connect(on_screen)
    add_child(screen)
    legend = label("",38,36,222,34,15)
    stamp = label("",38,726,268,34,15)
    for badge in [legend,stamp]:
        badge.add_theme_stylebox_override("normal",box(Color("#102028e0")))
    label("LATENTTEX    /    GODOT  4    +    VULKAN",810,17,446,24,14,ACCENT)
    label("动态材质 · 自适应解码",808,42,450,45,28)
    label("1 – 8   选择材质",810,94,445,22,14,SUB)
    for i in items.size():
        var b := button(str(i+1)+"    "+LABELS[i],810+226*(i%2),122+46*floori(i/2.),216)
        b.toggle_mode = true
        b.pressed.connect(choose.bind(i))
        choices.append(b)
    for i in 2:
        var b := button(["原档    6.67 bpp","低档    3.75 bpp"][i],810+i*226,322,216)
        b.toggle_mode = true
        b.pressed.connect(rate.bind(i))
        rates.append(b)
    for i in VIEWS.size():
        var b := button(VIEWS[i],810+113*i,374,103)
        b.toggle_mode = true
        b.pressed.connect(display.bind(i))
        modes.append(b)
    time = control("变化进度",431,47,0,100,"%")
    time.step = 0.0
    lamp = control("入射光角度",494,31.5,-75,75,"°")
    amount = control("局部进度扰动",557,0,0,100,"%")
    play = button("播放变化",810,624,216)
    play.pressed.connect(toggle)
    button("重置视图",1036,624,216).pressed.connect(reset)
    for child in get_children():
        if child is Button:
            child.focus_mode = Control.FOCUS_NONE
    info = label("",810,681,446,24,14,ACCENT)
    perf = label("",810,708,446,24,14)
    label("空格播放或暂停    /    UCL 与 CAVE 素材仅限学术研究",810,749,450,25,13,SUB)
    choose(selected)
    display(view)

func on_screen(event: InputEvent):
    if view!=2:
        return
    if event is InputEventMouseButton and event.button_index==MOUSE_BUTTON_LEFT:
        dragging = event.pressed
    if dragging and event is InputEventMouse:
        composite.set_shader_parameter("split_x",clampf(event.position.x/760.,0.,1.))

func rate(i: int):
    low = i==1
    choose(selected)

func choose(i: int):
    selected = i
    for j in choices.size():
        choices[j].set_pressed_no_signal(j==i)
    for j in rates.size():
        rates[j].set_pressed_no_signal(j==int(low))
    var item = items[i]
    var tag := "_lo" if low else "_hi"
    lab.loader.payload_bytes = 0
    lab.assign(lab.tiles[0],lab.loader.material("base"+tag,item))
    lab.assign(lab.tiles[1],lab.loader.material("gate"+tag,item))
    info.text = "共享 NTC 源文件    /    %d × %d    /    %s" % [int(item.size),int(item.size),"实测 TS" if item.ts else "烘焙 GGX"]
    update_state()

func display(i: int):
    dragging = false
    view = i
    for j in modes.size():
        modes[j].set_pressed_no_signal(i==j)
    composite.set_shader_parameter("view_mode",i)
    legend.text = ["   PCA 基线","   八路自适应解码","   左  基线    |    右  自适应","   两种解码的绝对差 ×12"][i]

func update_state():
    super.update_state()
    if not is_instance_valid(amount):
        return
    var item = items[selected]
    stamp.text = "   %s     /     %.1f %s" % [LABELS[selected],lab.stage*item.duration,"秒" if item.ts else "帧"]

func toggle():
    playing = not playing
    play.text = "暂停" if playing else "播放变化"

func reset():
    if playing:
        toggle()
    direction = 1
    time.value = 47
    lamp.value = 31.5
    amount.value = 0
    composite.set_shader_parameter("split_x",0.5)
    display(2)

func _process(delta):
    if playing:
        time.value = clampf(time.value+direction*delta*10,0.,100.)
        if time.value>=100 or time.value<=0:
            direction = -direction
    elapsed += delta
    if elapsed>=0.35:
        perf.text = "双图同时绘制    1520 × 760    GPU  %.3f ms" % lab.gpu_ms()
        elapsed = 0.

func _unhandled_key_input(event):
    if event.pressed and not event.echo:
        if event.keycode>=KEY_1 and event.keycode<=KEY_8:
            choose(event.keycode-KEY_1)
        elif event.keycode==KEY_SPACE:
            toggle()

func preview(folder: String):
    DirAccess.make_dir_recursive_absolute(folder)
    for i in items.size():
        choose(i)
        rate(i%2)
        time.value = 18+i*7
        lamp.value = -15+i*9
        amount.value = i*5
        display(i%4)
        await lab.settle(4)
    rate(0)
    choose(4)
    reset()
    await lab.settle(30)
    get_viewport().get_texture().get_image().save_png(folder.path_join("preview.png"))
    choose(0)
    rate(1)
    display(3)
    toggle()
    await lab.settle(32)
    toggle()
    get_viewport().get_texture().get_image().save_png(folder.path_join("difference.png"))
