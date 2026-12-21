extends CanvasLayer

const INK:=Color("#0e2229")
const PANEL:=Color("#0b2029ed")
const WHITE:=Color("#eff8f5")
const MUTED:=Color("#b3c9d0")
const MINT:=Color("#96ebcc")
const AMBER:=Color("#ffc77c")
const HUES:=[Color("#fdbe78"),Color("#a7c5ff"),Color("#efd893"),Color("#ef967b")]
var scene
var font:=SystemFont.new()
var headline:Label
var stamp:Label
var meters:=[]
var amounts:=[]
var play:Button
var wet:Button
var clock:HSlider
var daylight:HSlider
var lux:Label
var camera_buttons:=[]
var response:Button
var light:Button
var water:Button

func style(fill:Color,radius:=9) -> StyleBoxFlat:
    var s:=StyleBoxFlat.new()
    s.bg_color=fill
    s.set_corner_radius_all(radius)
    return s

func panel(x:float,y:float,w:float,h:float):
    var p:=Panel.new()
    p.position=Vector2(x,y)
    p.size=Vector2(w,h)
    var surface:=style(PANEL,14)
    surface.set_border_width_all(1)
    surface.border_color=Color("#94a7a838")
    p.add_theme_stylebox_override("panel",surface)
    add_child(p)

func caption(txt:String,x:float,y:float,w:float,h:float,sz:int,color:=WHITE)->Label:
    var l:=Label.new()
    l.text=txt
    l.position=Vector2(x,y)
    l.size=Vector2(w,h)
    l.add_theme_font_override("font",font)
    l.add_theme_font_size_override("font_size",sz)
    l.add_theme_color_override("font_color",color)
    l.vertical_alignment=VERTICAL_ALIGNMENT_CENTER
    l.mouse_filter=Control.MOUSE_FILTER_IGNORE
    add_child(l)
    return l

func button(txt:String,x:int,y:int,w:int,click:Callable,tip:String) -> Button:
    var b:=Button.new()
    b.text=txt
    b.position=Vector2(x,y)
    b.size=Vector2(w,36)
    b.add_theme_stylebox_override("normal",style(Color("#ffffff11")))
    b.add_theme_stylebox_override("hover",style(Color("#42616b")))
    b.add_theme_stylebox_override("pressed",style(MINT))
    b.add_theme_color_override("font_color",WHITE)
    b.add_theme_color_override("font_hover_color",WHITE)
    b.add_theme_color_override("font_pressed_color",INK)
    b.add_theme_color_override("font_hover_pressed_color",INK)
    b.add_theme_font_override("font",font)
    b.add_theme_font_size_override("font_size",15)
    b.focus_mode=Control.FOCUS_NONE
    b.mouse_default_cursor_shape=Control.CURSOR_POINTING_HAND
    b.toggle_mode=true
    b.tooltip_text=tip
    b.pressed.connect(click)
    add_child(b)
    return b

func setup(parent):
    scene=parent
    get_viewport().size_changed.connect(center_controls)
    center_controls()
    font.font_names=PackedStringArray(["Microsoft YaHei UI","Microsoft YaHei","Noto Sans CJK SC"])
    panel(22,20,300,56)
    caption("雨后街角",40,20,108,55,23)
    headline=caption("",158,20,161,56,15,MINT)
    panel(334,20,329,56)
    caption("日照",350,20,52,56,15)
    daylight=HSlider.new()
    daylight.position=Vector2(398,36)
    daylight.size=Vector2(166,24)
    daylight.max_value=1.
    daylight.step=0.
    daylight.focus_mode=Control.FOCUS_NONE
    daylight.tooltip_text="手动调整会固定光照，按 L 恢复自动日照"
    daylight.value_changed.connect(scene.set_daylight)
    add_child(daylight)
    lux=caption("",579,20,80,56,14,AMBER)
    panel(675,20,583,56)
    for i in 5:
        var name_text:String=["街角","木椅","路面","沙地","砖墙"][i]
        camera_buttons.append(button(str(i+1)+"  "+name_text,685+i*93,30,87,scene.set_view.bind(i),"切换视角，按住鼠标拖动可环视，滚轮调焦"))
    button("H   隐藏",1153,30,94,func():visible=false,"按 H 恢复控制面板").toggle_mode=false
    panel(22,656,1236,123)
    play=button("",39,672,113,scene.toggle_play,"空格 • 从当前时刻开始或暂停干燥")
    wet=button("再次降雨",160,672,99,scene.toggle_rain,"R • 重新淋湿所有表面，再按一次停雨并暂停")
    stamp=caption("",278,670,140,38,15,AMBER)
    clock=HSlider.new()
    clock.position=Vector2(414,678)
    clock.size=Vector2(407,24)
    clock.max_value=1.
    clock.step=0.
    clock.focus_mode=Control.FOCUS_NONE
    clock.add_theme_stylebox_override("slider",style(Color("#52656b"),4))
    clock.add_theme_stylebox_override("grabber_area",style(MINT,4))
    clock.get_theme_stylebox("slider").content_margin_top=3
    clock.get_theme_stylebox("slider").content_margin_bottom=3
    clock.tooltip_text="前段细看路面和木材，后段加速至砖面干燥"
    clock.value_changed.connect(scene.scrub)
    add_child(clock)
    response=button("",846,672,132,scene.toggle_response,"A • 完整自适应时间曲线或同一包仅用首尾")
    light=button("固定光照",986,672,122,scene.toggle_light,"L • 固定光照与雾，便于观察材质变化")
    water=button("水膜效果",1116,672,122,scene.toggle_film,"F • 关闭额外水膜和涟漪，保留材质重建")
    for i in 4:
        var x:=40+304*i
        caption(["木椅","路面","沙地","砖墙"][i]+"干燥",x,727,80,30,15)
        var bar:=ProgressBar.new()
        bar.position=Vector2(x+82,737)
        bar.size=Vector2(139,28)
        bar.scale.y=.37
        bar.show_percentage=false
        bar.add_theme_font_size_override("font_size",1)
        bar.step=.01
        bar.add_theme_stylebox_override("background",style(Color("#354953"),3))
        bar.add_theme_stylebox_override("fill",style(HUES[i],3))
        bar.tooltip_text="沙地为演示时长 30 分钟" if i==2 else "实测序列时间跨度 %d 秒"%int(scene.durations[i])
        add_child(bar)
        meters.append(bar)
        var number:=caption("",x+225,727,57,30,15,HUES[i])
        number.horizontal_alignment=HORIZONTAL_ALIGNMENT_RIGHT
        amounts.append(number)
    refresh()

func center_controls():
    offset=((get_viewport().get_visible_rect().size-Vector2(1280,800))*.5).round()

func refresh():
    headline.text="降雨中" if scene.raining else ("已干燥" if scene.elapsed>=1. else ("雨后 · 干燥中" if scene.play else "雨后 · 已暂停"))
    if scene.intro>0.: headline.text="雨停倒计时  %d s"%ceili(scene.intro)
    play.text="停雨并播放" if scene.raining else ("暂停" if scene.play else ("重新播放" if scene.elapsed>=1. else "继续播放"))
    wet.text="停雨暂停" if scene.raining else "再次降雨"
    play.set_pressed_no_signal(not scene.raining)
    wet.set_pressed_no_signal(scene.raining)
    var t:=roundi(scene.seconds())
    stamp.text="雨停后 %02d:%02d:%02d" % [int(t/3600.),int(t/60.)%60,t%60]
    clock.set_value_no_signal(scene.elapsed)
    daylight.set_value_no_signal(scene.daylight)
    lux.text=("固定 " if scene.lamp_lock else "自动 ")+"%.0f%%"%(100.*scene.daylight)
    for i in 4:
        var amount:float=100.*scene.progress(i)
        meters[i].value=amount
        amounts[i].text="%.1f%%"%amount
    for i in 5: camera_buttons[i].set_pressed_no_signal(i==scene.current)
    response.text="仅首尾插值" if scene.ends else "自适应解码"
    response.set_pressed_no_signal(not scene.ends)
    water.set_pressed_no_signal(scene.film)
    light.text="恢复自动" if scene.lamp_lock else "固定光照"
    light.set_pressed_no_signal(scene.lamp_lock)
