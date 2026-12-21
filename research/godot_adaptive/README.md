# Godot 中的逐像素动态材质解码

[一键运行](../../engine/godot/Run-adaptive.cmd) · [引擎场景](../../engine/godot/adaptive.tscn) · [八材质动图](../../outputs/runs/godot_adaptive_v1/adaptive.webp) · [分屏界面](../../outputs/runs/godot_adaptive_v1/final_ui/preview.png) · [测量汇总](summary.json)

在 1080p 下，八种材质铺满屏幕，相对同一份 NTC 加原始 PCA 解码，逐像素自适应解码的 GPU 中位开销增加 **0.123 ms**，八材质合计多占 **0.25 MiB** 引擎纹理内存。影响首次使用体验更大的是同步转码。建议在载入关卡前准备 BC7 缓存，播放期间只更新进度等参数。

## 动手体验

运行 `Run-adaptive.cmd` 或在 Godot 4.6.2 里打开 `adaptive.tscn` 并按 F6。原项目的 F5 入口仍为[天气六方案对照](../godot/README.md)。

- 按 **5** 看涂漆金属。按空格播放或暂停，拖动分屏线比较同一进度的左侧基线与右侧自适应模型。在变化进度 45% 至 70% 之间观察锈蚀扩展，改变灯光角度看高光移动。
- 按 **1** 看木材干燥，按 **2** 看岩石。可切换原档、低档，或使用「差值 ×12」查看两个解码器的显示色差。差值图不含参考真值，不能直接判定哪个更准确。
- 面板上的局部扰动是附加的空间进度偏移，默认值为零。在零扰动下，各位置的变化仍由学习到的空间权重控制。演示同时渲染两张 760² 图，用同一进度和光源，右下侧计时对应双图视口。
- [动图](../../outputs/runs/godot_adaptive_v1/adaptive.webp)来自 Godot 视口逐帧回读。上排依次为木材、岩石、沙地和砖面干燥，下排为涂漆金属锈蚀、水泥找平、木材老化和皮革老化。进度为各自时间跨度的百分比。WebP 是带首尾短暂停留的 5.76 秒演示，播放速度由导出设置指定。

## 实时开销

Godot 4.6.2 stable，Mobile 渲染器，Vulkan，RTX 4060 Laptop GPU。固定正交相机，4×2 个 QuadMesh 铺满 SubViewport，每个材质一个网格。关闭垂直同步。进度从 4% 扫到 96% 再返回，局部扰动 45%。用 RenderingServer 的视口 GPU 时间计量。下表的时间为中位数 / P95，单位 ms。

| 交付方案 | 1920×1080 | 3840×2160 | 引擎纹理增量 | 八材质交付字节 |
|---|---:|---:|---:|---:|
| 原档基线 | 0.212 / 0.268 | 0.755 / 0.966 | 5.027 MiB | 1,682,397 |
| 原档自适应 | 0.335 / 0.440 | 1.186 / 1.403 | 5.277 MiB | 1,682,589 |
| 低档基线 | 0.212 / 0.268 | 0.750 / 0.935 | 5.027 MiB | 1,037,529 |
| 低档自适应 | 0.336 / 0.440 | 1.183 / 1.434 | 5.277 MiB | 1,037,721 |

两种分辨率各 9 轮，每轮四组轮换顺序。每组预热 120 帧，记录 240 帧，首轮仅保留原始记录。最终每种分辨率每组 1,920 帧，共 15,360 个稳态样本。P95 表示 95% 的样本耗时不超过该值。测量包含整块测试视口的绘制，无法直接推算完整游戏 FPS。未加入阴影、复杂网格、遮挡和其它游戏负载。

- 1080p 的原档额外开销占 60 FPS 单帧预算约 0.74%，4K 约 2.59%。源文件降档可省 38.33% 的自适应包字节，两档使用相同分辨率、相同 BC7 驻留格式，渲染耗时和显存近似。
- 两次测试使用不同的空转码目录。1080p 先加载基线，4K 先加载自适应。后者首次准备八套原档素材 2,954 ms，低档 2,571 ms，含八次同步 CLI 调用。原档自适应的热载入中位数约 35 ms。计时止于 CPU 提交，等待三帧并回读后的耗时另列于 trials。单个码率的八套 DDS 缓存另占 4,500,832 B。共享 SDK 和 Godot 程序不计入资产交付字节。
- 同档的两个包逐文件核对 NTC 哈希。官方 CLI 在载入时通过 Vulkan 将 NTC 解码转成两张带 Mip 的 BC7。着色器采样八通道系数，标准化后计算八个 ReLU 响应，按局部进度查表并重建六个参数。时间表从 256×14 扩大到 256×26 个 RGBA 半精度值。原始时间表和门控参数离线重排，包大小口径与带 NPZ 的[离线实验](../time_gates/README.md)有差别。RTXNTC 网络只在转码时运行。自适应解码器的八路 ReLU、时间表求值和换光在绘制时计算。
- 采用共享的 GGX 或简化 Torrance–Sparrow 函数在空间着色器内自行计算光照。演示使用可调单光源，尚未对接 Godot 的场景灯光、阴影与全局光照。声称可部署到其他设备前需要另测相应平台。

## 动态检验

固定入射角 0.55 弧度、局部扰动为零，基线与自适应各扫过 121 个等距进度。在 1024×512 视口中每种表面占 256²。对每种材质计算连续两次回读的 RGB 变化 RMS。自适应八组的 120 次相邻比较均有变化，砖面最大变化在第 9 步，水泥在第 30 步，涂漆金属在第 74 步。该检查可发现整块画面冻结，不能排除局部闪烁，也不代表有 121 个真实采样点。

另在各自原始分辨率回读 66 个既有留出时刻和 16 个端点、三个灯位、四种解码及未压缩参考，共 1,230 张 RGB 图。以参考渲染为准，先按材质汇总，再等权平均。相邻变化误差的计算顺序是首端点、留出时刻、末端点。原档从 7.581 降至 7.538，低档从 7.631 降至 7.586。两档均为七套改善，涂漆金属略有退步。本轮沿用既有参数和训练结果，没有为 Godot 重新选型或调画质。

[1080p 轮次](1080p_trials.csv) · [逐帧](1080p_timings.csv) · [4K 轮次](4k_trials.csv) · [逐帧](4k_timings.csv) · [连续变化](sequence.csv) · [对照评分](quality.csv)

## 复跑

在现有本机数据和[逐像素实验](../time_gates/README.md)产物基础上运行。使用新目录，避免命中旧转码缓存。CAVE 实测数据和衍生文件仅限学术研究，UCL 程序化场景归属和许可见[数据说明](../weather/README.md)。素材、动图和预览只保留在本机。

```powershell
$py='.\.venv\Scripts\python.exe'
$gd='D:\softwave\develop\godot\Godot_v4.6.2-stable_win64.exe\Godot_v4.6.2-stable_win64_console.exe'
$r=Join-Path (Get-Location) 'outputs\runs\godot_adaptive_replay'
& $py -m scripts.godot_adaptive_pack $r
$common=@('--path','engine/godot','--rendering-method','mobile','--rendering-driver','vulkan','--disable-vsync','--audio-driver','Dummy','res://adaptive.tscn','--','--assets',$r)
& $gd @common --capture --out "$r/images"
& $gd @common --bench --out "$r/bench" --cache "$r/bench_cache"
& $gd @common --bench --uhd --gate-first --out "$r/uhd" --cache "$r/uhd_cache"
& $gd @common --sequence --out "$r/sequence"
& $gd @common --preview --out "$r/final_ui"
& $py -m scripts.godot_adaptive_report $r "$r/report"
& $py -m unittest discover -s tests -q
```
