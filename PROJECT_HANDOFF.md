# LatentTex · 动态材质研究交接

[综合报告](docs/report.md) · [文献清单](docs/references.md) · [技术清单](docs/technology.md) · [复现指南](docs/reproduce.md)

当前课设演示入口为[雨后街角](engine/godot/Run-street.cmd)，当前版本见[新版街景实测](research/godot_green/README.md)，按键见[初版街景](research/godot_street/README.md)。独立场景使用 Forward+，与平面对照复用 gate_hi 四套包和 gated_surface 函数。按 L 固定光照、F 关闭附加水膜、A 对照首尾插值。沙地采用演示时长，其余材料使用原序列的相对时刻。天气和 TS 到 Godot 材质参数的映射均是近似处理。

当前主线是动态 PBR 材质自身的时空变化与自适应压缩。先读[Godot 动态解码实测](research/godot_adaptive/README.md)与[逐像素响应实验](research/time_gates/README.md)，本机可运行[Godot 自适应场景](engine/godot/Run-adaptive.cmd)或查看[八材质对照页](outputs/runs/time_gates_v1/gallery/index.html)。[分块单峰实验](research/local_time/README.md)、[Godot 六方案验证](research/godot/README.md)、[天气实验报告](research/weather/README.md)与[生锈报告](research/rust_weights/README.md)用于回溯。旧项目仅在明确需要复现或比较时查阅。

## 工作入口

| 环节 | 文件与数据 |
|---|---|
| 雨后街角 | [主场景](engine/godot/street/street.tscn) · [交互与时钟](engine/godot/street/street.gd) · [表面](engine/godot/street/surface.gdshader.txt) · [统计](scripts/street_report.py) · `outputs/runs/godot_street_v1/` 下的 fullhd、preview、frames 与 after-rain.webp |
| Godot 自适应 | [打包](scripts/godot_adaptive_pack.py) · [场景](engine/godot/adaptive.tscn) · [交互](engine/godot/adaptive_ui.gd) · [统计](scripts/godot_adaptive_report.py) · `outputs/runs/godot_adaptive_v1/` 下的 bench、uhd、images、sequence、final_ui |
| 时空压缩 | [分块及完整表基线](scripts/local_time.py) · [逐像素响应](scripts/time_gates.py) · [评分](scripts/eval_time_gates.py) · [对照页](scripts/time_gallery.py) · `outputs/runs/{local_time,time_gates}_{v1,low}/` |
| Godot | [打包](scripts/godot_pack.py) · [场景](engine/godot/main.gd) · [统计](scripts/godot_report.py) · `outputs/runs/godot_weather_v1/` 的 run6、images6 和 report6 |
| 天气数据 | [UCL 湿沙](scripts/bake_weather_sand.py) · [CAVE 三种地表](scripts/read_weather_staf.py) · `outputs/runs/weather_sources/` |
| 天气实验 | [拟合](scripts/weather_fit.py) · [评分](scripts/weather_eval.py) · [演示](scripts/weather_demo.py) · `outputs/runs/weather_v1/` |
| 烘焙 | [Blender 脚本](scripts/bake_ucl_rust.py) · [读回检查](scripts/check_ucl_rust.py) · 本机 `data/processed/ucl_ode/` |
| 输入 | `outputs/runs/ucl_rust_1k/` 的 9 帧用于拟合。另 8 帧在 `outputs/runs/ucl_rust_midpoints/` |
| 压缩、解码 | [PCA 与时间插值](scripts/rust_pca.py) · [官方 SDK 适配](src/ntc.py) |
| 评价 | [评分入口](scripts/eval_rust.py) · [渲染器](src/ggx.py) · [着色器](src/ggx.frag) · [指标](src/view_metrics.py) |
| 复核 | [对照页生成器](scripts/rust_gallery.py) · [逐帧测量](research/rust_pca/scores.csv) · [单元测试](tests/test_rust_pca.py) |
| 第二轮 | [权重筛选](scripts/rust_weights.py) · [新时间点评价](scripts/eval_rust_weights.py) · [粗糙度越阈时间](scripts/rust_timing.py) · [WebGL 2 演示生成](scripts/rust_demo.py) |

基线运行目录为 `outputs/runs/rust_pca_v2/`，只采用其中 `verified/` 的评分。质量档目录 `k8_7.5` 中的 7.5 是请求值，SDK 实际选择 6.667 bpp。不要覆盖已有数据和原始场景，复跑指定新目录。

## 下一轮需要分清的问题

逐像素解码保留完整采样池，利用空间系数混合非线性时间响应。原档离线平均提高 0.108 dB，其中按时间变化选择响应相对按完整参数值选择只提高 0.020 dB。干燥木材适合降码率，老化木材与皮革损失约 2 dB。不要把降码率的字节节省归给解码器。两轮合计 8 套材质、142 个状态、66 个留出时刻均已使用。低档是追加实验。两种新解码表需用各自的 restore 子命令。

八路自适应解码已接入 Godot 4.6.2。原档 1080p 的八材质视口 GPU 中位耗时增加 0.123 ms，4K 增加 0.431 ms。优先关注动态交互和载入成本，避免过度调整画质。八套材质冷转码约 3 秒，正式应用宜提前准备缓存。当前版本用自定义光照，未测完整游戏帧。

Godot 4.6.2 已验证 Vulkan 载入时 NTC 转 BC7、缓存复用和四材质视口。混合方案是观测四组质量后确定的本机预设，后续自动选型请另设未用素材。NTC 转 BC7 与离线直接存系数的显存开销相同，不能据此推断在 GPU 逐采样运行神经网络的性能。正式基准使用新输出目录与空转码缓存。

天气第一轮已对照近等距五点、自适应五点与全部采样池。详见 [留出时刻与结果](research/weather/summary.json)。实测木材、砖面、岩石保留中间状态均有帮助，沙地收益有限。岩石相对五份独立 NTC 的渲染 PSNR 略有损失。现有 34 个留出时刻已用于报告，不能继续作为新方法的盲测。实测 Sigma 按 CAVE 格式解释。降雨及笔刷只控制进度，未做物理标定。CAVE 数据限学术与研究使用，不提交原始及派生资产。

1. 第二轮已分离 8 位量化和 NTC 的影响。优先研究动态过程本身，例如能否根据变化速度自动决定在哪些进度烘焙、保留多少时间点。对比固定、非均匀及仅首尾采样，按相同文件预算检验时间变化。
2. `outputs/runs/rust_weights/` 的 `impact32` 为本轮演示包，`uniform36` 的粗糙度越阈时间略准。第 1 轮 8 个中点和第 2 轮 `outputs/runs/ucl_rust_quarters/` 16 个时间点均已使用。后续选型另留未用帧。原始锈迹遮罩仅作参考。当前材质的 AO、金属度恒定。
3. 保留独立逐帧 NTC 和首尾插值对照，区分同包时间消融与不同包。按真实字节、时间误差、渲染质量分别评价。浏览器预览使用预解码系数，显存和实时 NTC 性能需要独立测量。

后续沿用官方 RTXNTC 训练与解码。中文协作，保留实验配置、原始测量和反例。安装依赖前说明用途，下载大型数据集前先确认，未经授权不推送。
