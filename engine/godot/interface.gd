extends CanvasLayer

const PAPER = Color("#edf3f2")
const SUB = Color("#afc3c7")
const ACCENT = Color("#7fe4c8")
const DARK = Color("#12232a")
var lab
var face := SystemFont.new()
var info
var title
var perf
var note
var play
var time
var lamp
var amount
var choices: Array = []
var badges: Array = []
var pause_updates := false
var playing := false
var direction := 1
var elapsed := 0.0
var names := {"ends":"BCn 首尾","curve":"BCn 拟合曲线","five":"BCn 五点","pca":"PCA + BC7","ntc":"NTC → BC7"}

func box(c: Color, radius := 6) -> StyleBoxFlat:
    var s := StyleBoxFlat.new()
    s.bg_color = c
    s.set_corner_radius_all(radius)
    return s

func label(text: String, x: float, y: float, w: float, h: float, size: int, color := PAPER) -> Label:
    var l := Label.new()
    l.text = text
    l.position = Vector2(x,y)
    l.size = Vector2(w,h)
    l.add_theme_font_override("font",face)
    l.add_theme_font_size_override("font_size",size)
    l.add_theme_color_override("font_color",color)
    l.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
    l.mouse_filter = Control.MOUSE_FILTER_IGNORE
    add_child(l)
    return l

func button(text:String, x:int, y:int, w:int) -> Button:
    var b := Button.new()
    b.position = Vector2(x,y)
    b.size = Vector2(w,40)
    b.text = text
    b.add_theme_font_override("font",face)
    b.add_theme_font_size_override("font_size",15)
    b.add_theme_stylebox_override("normal",box(Color("#273e48")))
    b.add_theme_stylebox_override("hover",box(Color("#375560")))
    b.add_theme_stylebox_override("pressed",box(ACCENT))
    b.add_theme_color_override("font_pressed_color",DARK)
    b.add_theme_color_override("font_hover_pressed_color",DARK)
    add_child(b)
    return b

func control(caption:String,y:int,start:float,lo:float,hi:float,unit:String) -> HSlider:
    label(caption,810,y,280,26,16)
    var display := label("",1110,y,142,26,16,ACCENT)
    display.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
    var slider := HSlider.new()
    slider.position = Vector2(812,y+30)
    slider.size = Vector2(436,22)
    slider.min_value = lo
    slider.max_value = hi
    slider.step = 0.1
    slider.value = start
    display.text = "%.1f" % start + unit
    slider.value_changed.connect(func(value):
        display.text = "%.1f" % value + unit
        update_state())
    add_child(slider)
    return slider

func update_state():
    if not is_instance_valid(amount):
        return
    lab.stage = time.value/100.0
    lab.light = deg_to_rad(lamp.value)
    lab.variation = amount.value/100.0
    lab.apply_state()

func choose(i: int):
    if pause_updates:
        return
    pause_updates = true
    var key = lab.MODES[i]
    for j in choices.size():
        choices[j].set_pressed_no_signal(j==i)
    info.text = "准备纹理…"
    var before := Time.get_ticks_usec()
    lab.load_set(key)
    var cost := (Time.get_ticks_usec()-before)/1000.0
    var items = lab.loader.manifest(key)
    for j in badges.size():
        badges[j].text = "  "+lab.NAMES[j]+"   /   "+names[items[j].get("route",key)]+"  "
    info.text = "纹理数据 %.2f MiB     本次提交 %.1f ms" % [lab.loader.payload_bytes/1048576.0,cost]
    var notes = [
        "每种地表保存首尾两套 BCn 贴图，按进度线性混合。",
        "同样两套贴图，混合比例由采样池拟合的曲线决定。",
        "每种地表保留五个状态，每个像素采样相邻两层。",
        "直接交付两张 BC7 系数图，着色器按像素重建材质。",
        "首次载入调用官方工具转成 BC7，随后复用本机缓存。",
        "按本批样本的结果搭配。运行时无需神经转码器。"]
    note.text = notes[i]
    pause_updates = false

func setup(owner_node):
    lab = owner_node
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
    add_child(screen)
    for i in 4:
        var badge := label("",32+380*(i%2),351+380*floori(i/2.0),185,34,14)
        badge.add_theme_stylebox_override("normal",box(Color("#102028df")))
        badges.append(badge)
    label("LATENTTEX    /    GODOT  4    +    VULKAN",810,19,446,26,14,ACCENT)
    label("雨后地表 · 材质对照",808,53,451,51,30)
    label("1 – 6   切换交付方案",810,123,442,26,15,SUB)
    for i in lab.MODES.size():
        var text: String = ["01    BCn 首尾","02    首尾 ＋ 曲线","03    BCn 五点","04    PCA ＋ BC7","05    PCA ＋ NTC","06    按材质混合"][i]
        var b := button(text,810+226*(i%2),162+50*floori(i/2.0),216)
        b.toggle_mode = true
        b.disabled = not FileAccess.file_exists(lab.base.path_join("bundles/"+lab.MODES[i]+"/assets.json"))
        b.pressed.connect(choose.bind(i))
        choices.append(b)
    note = label("",810,309,450,56,15,SUB)
    note.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    time = control("干燥进度",379,40,0,100,"%")
    lamp = control("入射光角度",447,31.5,-75,75,"°")
    amount = control("局部干湿差异",515,45,0,100,"%")
    play = button("播放干燥",810,594,216)
    play.pressed.connect(toggle)
    button("重置",1036,594,216).pressed.connect(reset)
    info = label("",810,658,446,26,15,ACCENT)
    perf = label("",810,693,446,26,15)
    label("CAVE · Gu 等    /    UCL · Liu & Ritschel    /    限学术研究",810,743,450,30,13,SUB)
    choose(lab.MODES.find(lab.current))

func toggle():
    playing = not playing
    play.text = "暂停" if playing else "播放干燥"

func reset():
    if playing:
        toggle()
    time.value = 40
    lamp.value = 31.5
    amount.value = 45
    direction = 1

func _unhandled_key_input(event):
    if event.pressed and not event.echo:
        if event.keycode>=KEY_1 and event.keycode<=KEY_6:
            var i: int = event.keycode-KEY_1
            if not choices[i].disabled:
                choose(i)
        elif event.keycode==KEY_SPACE:
            toggle()

func _process(delta):
    if not is_instance_valid(lab) or pause_updates:
        return
    if playing:
        time.value = clampf(time.value+direction*delta*10,0.,100.)
        if time.value>=100 or time.value<=0:
            direction = -1 if time.value>=100 else 1
    elapsed += delta
    if elapsed>0.35:
        perf.text = "当前 760 × 760 视口 GPU    %.3f ms" % lab.gpu_ms()
        elapsed = 0.0
