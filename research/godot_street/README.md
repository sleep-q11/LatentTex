# 雨后街角 · 同一场雨，四种干燥过程

[本机运行](../../engine/godot/Run-street.cmd) · [8.8 秒动图](../../outputs/runs/godot_street_v1/after-rain.webp) · [雨中界面](../../outputs/runs/godot_street_v1/preview/rain.png) · [雨后界面](../../outputs/runs/godot_street_v1/preview/street.png) · [干燥终点](../../outputs/runs/godot_street_v1/preview/dry.png) · [汇总](summary.json) · [逐帧数据](timings.csv)

本页计时及截图对应初版街景。当前默认使用[新版植被与碎石](../godot_green/README.md)。要复跑本页初版，在下方各条 Godot 命令的双横线后追加 `--simple`。

在 Godot 4.6.2 中打开 [street.tscn](../../engine/godot/street/street.tscn) 后按 F6，或双击 Run-street.cmd。启动脚本指定 Forward+ 和 Vulkan，适合演示反射与阴影。原工程默认是 Mobile，直接在编辑器运行时需切到 Forward+ 才能看到相同的屏幕空间反射与环境光遮蔽。保留了旧的 F5 入口。场景在运行时生成，编辑器静态视图只有根节点。

## 一分钟演示

1. 开场降雨约 3 秒，随后用 32 秒演示从湿润到干燥。先看灯光在路面的倒影。四条进度条显示各自序列走过的时间比例。
2. 拖到时间轴约四成。岩石路面已经走到实测终点，木椅仍在变化，砖墙才刚开始干燥。按数字键 2、3、4、5 切换近景，按 1 回到街角。
3. 在木椅视角按 L 固定光照、按 F 关掉水膜。左右拖动时间轴，确认材质本身仍在变化。停在中间时刻按 A，比较同一个包的完整时间响应与仅首尾插值。
4. 按 R 重新降雨，按空格停雨并继续干燥。演示正规流程前建议先运行一次，准备好本机 BC7 缓存。

| 操作 | 效果 |
|---|---|
| 空格 | 停雨并播放、暂停、继续或从头播放 |
| R | 开始降雨并重置湿态，再按一次停雨并暂停 |
| 拖动底部时间轴 | 停雨并定位到指定进度 |
| 1–5 | 街角、木椅、石路、沙地、砖墙 |
| 左键拖动、滚轮、右键 | 环视、调焦、重置当前取景 |
| L、左右方向键、顶部日照滑块 | 切换固定光照，或手动调整日照并固定 |
| A、F、H | 切换解码对照、切换附加水膜与涟漪、隐藏或显示面板 |

## 动态材质怎样进入场景

载入[八路自适应模型](../time_gates/README.md)的四套原档资产。沿用[现有 Godot 转码路径](../godot_adaptive/README.md)和[同一段逐像素解码](../../engine/godot/material.gdshader.txt)。启动时读取 NTC，缺缓存时调用官方 CLI 生成两张 BC7 系数图。每帧更新进度、日照和天气参数，着色器按像素重建六个材质通道，场景没有逐帧贴图序列。解码所用四套源文件共 660,140 B，按各目录的 material.ntc、curve.bin、gates.bin 计，不含共享清单、缓存和引擎。

| 表面 | 数据 | 时间跨度 |
|---|---|---:|
| 木椅、菜单板木框 | CAVE 木材干燥 | 2,401 秒 |
| 石路、石板、花坛边石和碎石 | CAVE 岩石干燥 | 1,272 秒 |
| 树池和花盆沙土 | UCL 程序化湿沙 | 0–99 帧，演示设为 1,800 秒 |
| 咖啡馆砖墙 | CAVE 砖面干燥 | 41,170 秒 |

场景时间轴先放慢前 37 分钟，后段平滑加速到 11 小时 26 分 10 秒。每种材质按自己的序列长度归一化并在终点停止，空间噪声给各处的中间进度少量偏移。进度百分数没有标定为真实含水率，重新降雨是将表面重置到采样起点。各样本的采集环境不同，不能由此推断真实街道中四种材料的干燥速率。

[场景着色器](../../engine/godot/street/surface.gdshader.txt)把实测 TS 的镜面系数与指数近似映射为 Godot 的镜面和粗糙度参数，湿沙使用烘焙的法线 XY 和粗糙度。砖缝、石块、木纹强化与色调由程序补充。街面水膜、[雨丝](../../engine/godot/street/rain.gd)、涟漪、日照与雾属于独立的演示效果。建筑和家具由[结构脚本](../../engine/godot/street/structures.gd)和[街景脚本](../../engine/godot/street/avenue.gd)生成并用 MultiMesh 分批绘制。

## 验证结果

Godot 4.6.2 Forward+、Vulkan、RTX 4060 Laptop GPU，1920×1080，2× MSAA。使用街角主视角，含灯光、阴影、屏幕空间反射、雾、树木和控制面板。测试关闭垂直同步和帧率限制。每种状态三轮，每轮预热 70 帧，记录 180 帧，共 2,160 帧。通过 RenderingServer 获取主视口 GPU 耗时，帧率由总帧数除以实测墙钟时间。日常启动上限为 60 FPS。

| 状态 | GPU 中位 ms | GPU P95 ms | 不限帧实测 FPS |
|---|---:|---:|---:|
| 降雨 | 3.441 | 3.550 | 259.1 |
| 雨停湿态 | 3.457 | 3.562 | 258.9 |
| 干燥播放片段 | 3.713 | 3.882 | 241.4 |
| 干燥终点 | 3.449 | 3.553 | 259.3 |

计时覆盖完整街景视口。播放组按每帧推进 1/60 秒模拟前段变化，各组均刷新材质参数，未计入启动转码。单独的解码开销对照见[八材质平面基准](../godot_adaptive/README.md)，两个场景的渲染器与几何负载不同。

验证时固定日照为 22%，关闭水膜、雨丝和界面，四个视角的湿态与干态均有变化。每个近景还对照了相同中间进度下的完整响应与首尾插值。报告中的数值是整张近景的平均绝对 RGB 码值差，用于检查输出是否随输入改变。主实验解码函数重构后，旧自适应场景的 1,230 张 RGB 回读图与上一版完全一致，天气六组对照的预览材质区域也与原记录一致。

## 复跑

先准备[上轮打包脚本](../../scripts/godot_adaptive_pack.py)生成的本机数据。CAVE 数据仅供学术研究，UCL 来源和归属见[原始数据说明](../weather/README.md)。场景素材、回读图、动图和转码缓存留在本机。以下命令使用新的输出目录，参数顺序保留 Godot 的双横线分隔。

```powershell
$gd='D:\softwave\develop\godot\Godot_v4.6.2-stable_win64.exe\Godot_v4.6.2-stable_win64_console.exe'
$root=Join-Path (Get-Location) 'outputs\runs\street_replay'
$opts=@('--path','engine/godot','--rendering-method','forward_plus','--rendering-driver','vulkan','--disable-vsync','--audio-driver','Dummy')
& $gd @opts --resolution 1920x1080 res://street/street.tscn -- --bench --out "$root/fullhd"
& $gd @opts res://street/street.tscn -- --preview --out "$root/preview"
& $gd @opts --resolution 960x600 res://street/street.tscn -- --record --out "$root/frames"
& .\.venv\Scripts\python.exe -B -m scripts.street_report $root --report "$root/report" --movie
& .\.venv\Scripts\python.exe -B -m unittest discover -s tests -q
```

动图由 161 张 Godot 回读帧加速编码，WebP 会合并部分相似帧。预览播放时长与实时基准独立。
