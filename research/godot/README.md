# Godot 实测 · 雨后材质要怎样交付

[本机一键启动六组对照](../../engine/godot/Run-weather.cmd) · [查看界面](../../outputs/runs/godot_weather_v1/ui_test/preview.png) · [独立混合工程](../../outputs/runs/godot_weather_v1/standalone/project.godot) · [汇总](summary.json) · [分组测量](trials.csv) · [逐帧计时](timings.csv) · [逐图评分](quality.csv) · [资产清单和散列](sizes.json)

## 使用建议

在这四种地表上，默认选 **06 按材质混合**。按 3 查看五点 BCn 基线，再按 4 和 5 隔离 NTC 转码的代价。拖动干燥进度、光照和局部差异。画面右下角显示当前 760² 视口的即时 GPU 时间，界面里的纹理数据为传给 GPU 的有效数据量。下表用单独的 1080p 场景和引擎纹理分配计数。

| 方案 | 交付文件 B | ZIP B | 纹理增量 MiB | 热载入 ms | GPU 中位 / P95 ms | 平均 PSNR dB |
|---|---:|---:|---:|---:|---:|---:|
| 01 BCn 首尾 | 2,905,436 | 2,729,185 | 3.58 | 5.15 | .100 / .101 | 33.21 |
| 02 BCn 首尾与拟合曲线 | 2,905,757 | 2,729,909 | 3.59 | 5.80 | .100 / .100 | 33.09 |
| 03 BCn 五点 | 7,263,084 | 6,842,631 | 8.96 | 11.43 | .106 / .107 | 37.71 |
| 04 PCA 系数直接存 BC7 | 1,712,795 | 1,663,920 | 2.22 | 9.00 | .182 / .221 | 34.78 |
| 05 PCA + NTC，载入时转 BC7 | 660,519 | 642,754 | 2.22 | 11.59 | .182 / .221 | 33.42 |
| **06 混合方案** | **3,364,878** | **3,218,003** | **4.26** | **8.93** | **.144 / .163** | **37.32** |

- **常规交付**。这套混合配置相对五点 BCn 减少 53.67% 交付文件和 52.43% 纹理内存，GPU 时间增加 0.038 ms，画质平均下降 0.39 dB。混合搭配在看到本轮测量后确定。混合的 102 张对照输出与各自原方案逐像素一致。这是本批素材上的工程选项，不能视为自动选型的独立泛化成绩。
- **下载敏感**。方案 04 和 05 共用同一套 PCA 表和完全相同的绘制着色器。NTC 在 04 的基础上再减少 61.44% 交付文件，平均下降 1.36 dB。GPU 中位数及 2,326,528 B 的纹理分配增量相同。相对五点 BCn 的 75.24% 纹理内存节省来自驻留两张系数图。换成 NTC 传输并未进一步减少这项占用。
- **首次使用的隐性成本**。正式测试清空的是新建的专用转码缓存，未清理系统磁盘或驱动缓存。方案 05 第一次材质准备为 **2,692.84 ms**，包含四次同步调用独立 CLI 进程及纹理提交，复用缓存后中位数为 11.59 ms。早先短测也观察到更长等待。转码 DDS 需额外 1,703,232 B，原件加缓存共 2,363,751 B，另有少量日志与标记。装机还需考虑共用组件，本机仅 ntc-cli.exe 与 libntc.dll 就合计 9,381,376 B，未计入资产表。仅这批小素材难以抵消额外部署费用。若工程已有解码支持，可考虑将转码放到安装或后台准备阶段。当前同步原型会阻塞主线程。

## 逐材质取舍

| 材质 | 01 首尾 | 02 曲线 | 03 五点 | 04 PCA | 05 NTC | 06 选用 |
|---|---:|---:|---:|---:|---:|---|
| 沙地 | 38.61 | 40.52 | 40.79 | 33.35 | 28.75 | 02 曲线 |
| 岩石 | 31.63 | 31.00 | 35.21 | 32.22 | 32.00 | 03 五点 |
| 木材 | 32.82 | 30.47 | 40.94 | 39.95 | 39.74 | 04 PCA |
| 砖面 | 29.79 | 30.39 | 33.89 | 33.59 | 33.18 | 04 PCA |

简单混合曲线适合沙地，岩石更依赖中间状态的局部细节。木材和砖面的 PCA 系数直接用 BC7 交付，画质分别比五点参考低 0.99 和 0.30 dB。若项目已经内置转码器，木材与砖面的 NTC 路径分别只比直接存系数低 0.22 和 0.41 dB，值得优先在这些素材上评估。

## 生产链路与计量口径

- [打包脚本](../../scripts/godot_pack.py) 使用 [天气实验](../weather/README.md) 的相同 8 位参数、时间拆分和已经训练好的 8 维包。所有 BCn 都由同一套 [官方 RTXNTC](https://github.com/NVIDIA-RTX/RTXNTC) 工具编码，含完整 Mip。沙地用 BC7 存 RGB 与粗糙度、BC5 存法线 XY。实测样本用 BC7 存 RGB 与 Ks、BC4 存 Sigma。方案 02 从采样池拟合每个时间点全图共用的最小二乘混合权重。方案 04 用神经压缩前的原始量化系数，05 由 Godot 在第一次载入时调用官方 Vulkan CoopVec 路径，按 .ntc 散列缓存两张 BC7 DDS。
- [载入代码](../../engine/godot/loader.gd) 直接上传压缩块，使用 Texture2DArray 与半精度曲线查找表。资产清单、转换后的二进制时间表、贴图或 NTC 文件全部计入。没有使用额外 PNG 预览代替转码。原天气实验的 667,040 B 包含 NPZ 容器，此处的 660,519 B 使用针对着色器重排的 FP32 表与 JSON 清单。ZIP 列用相同 Deflate 级别 9。公共 Godot 运行时与程序代码均不计入。
- [3D 场景](../../engine/godot/main.gd) 在 1920 × 1080 的 SubViewport 中用正交相机绘制四个铺满视口的 QuadMesh。共用一张 128² 的局部进度图。[空间着色器](../../engine/godot/material.gdshader.txt) 使用同一套 GGX 或简化 Torrance–Sparrow 光照函数，自行着色。PCA 分支每像素读两个 BC7 系数和 14 个半精度查表值。基准让进度连续扫过 4% 至 96% 再返回。未测逐采样神经推理、完整游戏帧、阴影、远景闪烁、跨设备或大量资产并发加载。
- Godot 4.6.2 stable、Mobile 渲染器、Vulkan、RTX 4060 Laptop 8 GB、驱动 621.01。关闭垂直同步。六轮轮换顺序，每轮每种方案先预热 120 帧，记录 240 帧，共 8,640 帧。表中 GPU 和热载入都取第 2 至 6 轮，每种 1,200 个 GPU 样本与 5 次载入。含首轮在内的完整统计见汇总。GPU 取 [Godot RenderingServer 的视口计时](https://docs.godotengine.org/en/4.6/classes/class_renderingserver.html#class-renderingserver-method-viewport-get-measured-render-time-gpu)，纹理增量取渲染器 `RENDERING_INFO_TEXTURE_MEM_USED` 上传稳定后减卸载状态，包含分配对齐。该值比有效纹理载荷大，不代表进程总显存或加载峰值。热载入计时截止到 CPU 提交，另记等待三帧和回读画面后的 ready_ms。
- 质量评估使用 34 个既有留出时刻与 3 个入射角。每个时刻在原始分辨率、无局部扰动下分别绘制未压缩输入和六组候选，一共回读 714 张 RGB 图。对同引擎参考计算显示空间 PSNR，先对每种材质的光照与时间点等权平均，再按四种材质等权平均。未用于新的盲测主张。
- 只带混合方案的[独立工程](../../outputs/runs/godot_weather_v1/standalone/Run-weather.cmd)已用同一版本 Godot 启动，复位后的 760² 材质区域与六组对照工程一致。它仍需要 Godot。CAVE 的采集素材与衍生资产仅限学术研究，保留在本机，不随源码分发。归属与许可见[原始数据说明](../weather/README.md)。

## 复跑

本机可双击 `engine/godot/Run-weather.cmd`，也可在 Godot 4.6.2 打开 [project.godot](../../engine/godot/project.godot) 后按 F6 运行 main.tscn 或按 F5 运行项目。完整工程按相对路径读取仓库中的公共着色器、SDK 和本机 `outputs/runs/godot_weather_v1/`。下面的命令从已有天气序列和 NTC 包重新构建到新目录。基准输出和转码缓存都使用新路径，避免首轮读到旧缓存。

```powershell
$py='.\.venv\Scripts\python.exe'
$gd='D:\softwave\develop\godot\Godot_v4.6.2-stable_win64.exe\Godot_v4.6.2-stable_win64_console.exe'
$r=Join-Path (Get-Location) 'outputs\runs\godot_weather_replay'
& $py -m scripts.godot_pack $r
& $gd --path engine/godot --rendering-method mobile --rendering-driver vulkan --disable-vsync -- --assets $r --bench --out "$r/run6" --cache "$r/measurement_cache"
& $gd --path engine/godot --rendering-method mobile --rendering-driver vulkan --disable-vsync -- --assets $r --capture --out "$r/images6"
& $py -m scripts.godot_report $r "$r/run6" "$r/images6" "$r/report6"
& $py -m unittest discover -s tests -q
```

新结果将生成在 `report6/`，混合方案的独立工程生成于 `standalone/`。同一机器上的时间也会受 GPU 频率、驱动管线缓存和后台负载影响。
