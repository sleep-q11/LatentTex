# 2H · 传统材质分辨率优化与混合神经解码

[打开本机交互报告](../../outputs/runs/allocation36/index.html) · [主实验协议与文献](PROTOCOL.md) · [混合方案协议](HYBRID.md) · [逐材质得分](measurements/quality.csv) · [分组统计](measurements/summary.csv)

**结论**　允许传统 BCn 单独调整三张贴图的尺寸后，神经 Auto 在平面上的平均优势只剩 0.014 dB，36 套里赢 20 套。上一轮对统一半分辨率的收益不能外推到优化后的 BCn。两条路径的文件大小接近，进程显存与绘制成本却有不同的排序。建议保留两个候选，继续研究哪些材质值得付出神经解码代价。

## 如何保证传统方案有竞争力

对已知的 24 + 12 套材质复测。复用原有 256²、LOD0 神经表示，检查了源图与压缩包哈希。传统路径分别压缩颜色 BC7、法线 XY BC5、ARM BC7，使用抗锯齿双三次重采样，法线重归一化，BC7 用 slow 档。每个尺寸只编码一次，三张贴图组合后由 GPU 硬件采样。单套搜索平均 6.63 秒，包含磁盘缓存和预览读回，开发期间有其他 CPU 工作，不宜直接与神经编码计时比较。

两种方法都只看光向 −0.45 的平面预览。Auto 使用种子 42，在 QAT4 与 BCF 之间选择。优化 BC 在每套 49,152 至 50,463 B 间比较 301 种分配，选预览误差最低者。严格对照 matched 把上限再降到对应 Auto 的实际大小。三个裸块文件名给出格式，文件长度确定方形边长。神经文件包含权重和已有头，均排除工作目录、原图和搜索记录。各组平均实际字节有少量差异。

主指标是 512² 着色 RGB PSNR。只用另外三种光向和神经种子 43、44，球面另测四组视角，只计球内。每材质先平均，材质等权。下表 GPU 计时取自追加实验中同一轮数据。显存单位为每组 36 套的平均增量。

| 方案 | 文件 B / 套 | 平面 dB | 球面 dB | 1080p ms | 增量 MiB |
|---|---:|---:|---:|---:|---:|
| 统一 BC 128 | 49,152 | 35.69 | 36.04 | 0.077 | 1.71 |
| 优化 BC | 50,027 | 38.30 | 38.19 | 0.077 | 2.40 |
| matched | 49,760 | 38.23 | 38.11 | — | — |
| QAT4 | 50,463 | 37.70 | 38.05 | 0.462 | 1.78 |
| BCF | 49,588 | 37.92 | 38.45 | 0.442 | 2.01 |
| 全神经 Auto | 50,098 | 38.31 | 38.66 | 0.452 | 1.83 |
| 混合，事后探索 | 50,059 | 38.63 | 38.50 | 0.109 | 2.34 |
| 统一 BC 256 | 196,608 | 49.13 | 49.41 | 0.077 | 6.77 |

- 优化 BC 相对统一 128 的平面收益 +2.61 dB，36/36 套领先。Auto 相对优化 BC 的平面差值为 +0.014 dB [−0.684, +0.707]，球面 +0.467 [−0.158, +1.107]。相对 matched 的平面差值为 +0.082 [−0.638, +0.787]。均未达到主方案的判据，不能据此断言两者等效。原 24 套与另 12 套的平面差值分别为 +0.072 和 −0.104 dB。
- rusty_metal 上 Auto 领先 5.91 dB，fine_grained_wood 上落后 3.99 dB。优化 BC 可能给 ARM 只留 32²。仅凭这组直射光下的画质，无法保证独立通道精度、复杂环境光和远景质量。
- 所有区间用材质配对重采样 10,000 次，种子 2026。材质族相关、面板非随机，2H 没有新盲测集。平均 PSNR 和肉眼偏好也不等价。

## 只在部分材质使用神经解码

主实验完成后才提出此探索。77ecba3 在实测前固定单个阈值。Auto 在预览领先超过 1 dB 才使用神经表示。36 套中仅 rusty_metal、concrete_wall_001 和 metal_plate 走 QAT4，其余 33 套走优化 BC。需要离线试完候选，未减少离线编码工作量。

相对优化 BC，混合在平面和球面分别平均提高 0.33 与 0.31 dB，只有三套发生变化，区间下界均为零。相对 Auto，混合平面 +0.32 [−0.24, +0.89] dB，球面 −0.16 [−0.68, +0.37] dB。1080p GPU 用时的同轮配对中位数减少 0.343 ms，按两组中位数之比缩短 75.8%，仍比优化 BC 多约 0.032 ms。**未实现两个形状同时超过两种父策略的假设。** 保留负结果，不把阈值改成项目默认设置。

## 多材质测量边界

RTX 4060 Laptop、驱动 621.01、OpenGL 4.5。使用 [ARB_bindless_texture](https://registry.khronos.org/OpenGL/extensions/ARB/ARB_bindless_texture.txt) 的纹理句柄、按解码器分组的间接多次绘制和着色器存储缓冲中的权重。每格一个独立材质，6×6 平铺满屏，无遮挡，神经种子 43。复用 Viewer 的 GGX 与向量化解码。每格 256²、光向 0.45 时，追加实验 252 格与单材质程序最大 RGB 差为 0。GPU 计时不含加载、读回和 UI，预热 1.5 秒，随机顺序 60 轮，每次查询绘制 4 遍取平均。主实验 1080p 优化 BC / Auto 为 0.076 / 0.449 ms，追加实验为 0.077 / 0.452 ms。不能换算为完整游戏帧率。

每种方案两次独立进程，使用 Windows DXGI 的进程本地 CurrentUsage，分别保留 0、1、2、5、9、17、33 组纹理并绘制，复用同一程序。以 33 组减 1 组再除以 32，减少一次性初始化和大块分配的干扰。两遍增量一致。第一次加载一组时 Auto 增加约 4.17 MiB，优化 BC 约 6.17 MiB，包含驱动初始化。增量结果反映此实现的资源布局，不是硬件独立的压缩率。

优化 BC 和 Auto 的 36 套 GPU 有效数据分别为 1,802,544 和 1,802,520 B，含权重对齐、句柄与间接命令。Auto 的本地显存平均增量却低 23.9%。可能与不同尺寸纹理的分配粒度有关，尚未隔离原因。统一 BC 128 的增量更低，后续应优先比较按尺寸分组的纹理数组，再验证神经显存优势能否保留。

## 原始数据与复跑

主协议 072fc1b，搜索 3577a0d，六种方案计时 cf3604b，附加协议和七种方案计时 77ecba3。保留[10,836 条候选测量](measurements/search)、[尺寸选择与计时](measurements/picks.csv)、[传统着色记录](measurements/renders.csv)、[文件哈希](measurements/run.json)、[六种方案](measurements/wall)、[混合选择](measurements/hybrid.csv)、[混合质量](measurements/hybrid_stats.csv)、[七种方案 GPU 测量](measurements/mixed/gpu_raw.csv)、[逐格验证](measurements/mixed/validation.csv)、[主实验显存](measurements/wall/memory.csv)及[追加显存](measurements/mixed/memory.csv)。

无需显卡和模型即可用 `python -m unittest tests.test_wall` 离线复核归档统计。完整 GPU 复跑依赖原机的 2F、2G 包与数据，检查哈希后才执行。其他机器若因 CUDA 非确定性而重新训练，请将新包与对应的 2F/2G 测量作为新实验统一建档，避免混用旧分数。以下命令在项目根目录使用新路径。

~~~powershell
$py = ".\.venv\Scripts\python.exe"
$d = "outputs/runs/recheck36"
& $py -m viewer.allocate --out $d
& $py -m scripts.report_allocation --out $d
& $py -m scripts.hybrid --out $d
& $py -m viewer.bench_wall --source $d --out "$d/mixed"
& $py -m viewer.bench_wall --source $d --out "$d/mixed" --collect --methods hybrid
New-Item -ItemType Directory -Path "$d/wall"
& $py -m viewer.bench_wall --source $d --out "$d/wall" --collect --methods bc128 adaptive bc256 qat4 bcf auto
& $py -m scripts.wall_report --out $d
~~~

生成的 index.html 自带所有渲染图，可离线查看。当前脚本按七种方案统一计时，原始六种方案的精确版本为 cf3604b。原 Viewer 保留 OpenGL 3.3 路径。
