# 2G · 只训练一个候选，代价有多大？

[冻结方案与文献](PROTOCOL.md) · [离线同步对照](../../outputs/runs/holdout12/results/index.html) · [实时查看](../../LatentTex-12.cmd) · [逐材质得分](measurements/selection.csv) · [串行计时](measurements/timing.csv)

**结论**　保留预览 Auto 为对照工具的默认选项。只看源贴图的 PreFit 在 12 套独立材质上减少约一半的串行候选编码时间，平面渲染平均少 0.22 dB，球面少 0.20 dB。它相对固定 QAT4 的平面收益区间包含零，未达到预设的双基线标准。PreFit 作为只愿拟合一次时的实验选项，冻结后没有针对这批结果再训练。

## 选择器学了什么

每套材质的神经网络将 UV 处的六个特征变成颜色、法线和 ARM 共九个数。QAT4 用 128² 的逐标量 4 位网格，BCF 用两张 220² BC1 特征图，同为 297 参数的 6→18→9 解码器。QAT4 细节受网格分辨率限制，BCF 的块内颜色受端点和索引约束。哪种损失对着色影响更大，取决于材质。

PreFit 是编码端的小型岭回归。它从 24 套已有材质的渲染质量差学习七项源图统计量的权重，在训练新材质前决定只拟合哪一种神经表示。验证集不参与权重、标准化或阈值的估计。Auto 则先拟合两种表示，用一张平面预览作选择。比较实验需要两个候选以测算选错的损失。下方的单次编码命令只运行选中的模型。

## 独立验证

RTX 4060 Laptop，256²，LOD0，屏幕空间 RGB PSNR（dB）。每套先平均再跨 12 套等权平均。主指标排除 Auto 使用的种子和光照，球面只计球内像素。命中按该形状的材质平均分判定。

| 方法 | 平面 | 球面 | 平面 / 球面命中 | 平均文件 B |
|---|---:|---:|---:|---:|
| BC7/5/7 半分辨率 | 36.41 | — | — | 49,152 |
| 固定 QAT4 | 37.90 | 38.14 | — | 50,463 |
| 固定 BCF | 38.13 | 38.51 | — | 49,588 |
| PreFit 单次拟合 | 38.34 | 38.58 | 9 / 7 | 49,953 |
| Auto 预览 | 38.56 | 38.78 | 12 / 10 | 50,171 |
| 两种神经方案事后逐材质最佳 | 38.56 | 38.80 | — | — |
| BC7/5/7 原分辨率 | 49.32 | — | — | 196,608 |

- [成对区间](measurements/summary.csv) 中 prefit_minus 表示 PreFit 减去该行方法。平面对固定 QAT4 为 +0.45 [−0.21, +1.15] dB，对固定 BCF 为 +0.21 [+0.05, +0.40] dB。相对半分辨率 BC 提高 1.94 dB，11/12 套领先，平均多用 801 B。传统路径使用统一分辨率，未优化每通道预算。未测传统球面。
- [三个平面误选](measurements/selection.csv) 为 corrugated_iron（损失 1.44 dB）、fine_grained_wood（0.85）、metal_plate（0.35）。前后两种金属材质的[高金属度像素占比](measurements/diagnostics.csv)分别为 99.87% 和 20.85%，开发集只有 1 套含明显金属区。样本不足以认定因果。两张砖墙的赢家也相反。
- 文件按实际解码所需字节计入权重和已有头，按选择结果只计一份，排除实验记录、目录开销与原图。BCF 是固定规格裸块和 FP32 权重，依赖程序约定。编码端的 [ridge.json](ridge.json) 本机 799 B，解码不依赖它。QAT4 / BCF 的 GPU 有效数据分别为 50,340 / 49,588 B，非进程显存。硬件 BC1 与独立软件解码最大通道差 1/255。

## 单次编码工程复核

每套按三种模式轮换次序各跑一次，种子 43，预热后 1,000 步，计时从内存中的源图到模型写盘，包括选择和 CUDA 同步，排除启动、JPEG 读取、最终日志和 GPU 渲染。每份输出重新加载到 GLSL，三个保留光照求均值。

| 模式 | 平均秒 / 套 | 平面 dB | PyTorch 峰值分配 MiB |
|---|---:|---:|---:|
| 固定 QAT4 | 4.03 | 37.91 | 23.16 |
| 固定 BCF | 4.49 | 38.11 | 26.14 |
| PreFit | 4.32 | 38.34 | 26.14 |

选择本身平均 27.9 ms。两种固定候选的串行编码均值之和为 8.52 s，PreFit 节省 49.3%。这项对比未计 Auto 预览，也不适用于并行拟合或实时解码帧率。主实验采用不同批量和种子，含 PTQ 对照的所有训练循环共 26.52 s，峰值 141.24 MiB。PyTorch 分配量不含驱动、OpenGL 和缓存。

## 从自己的材质开始

准备三张对齐的方形 JPG，文件名分别为 Diffuse.jpg、nor_gl.jpg（OpenGL 切线法线）和 arm.jpg（AO、粗糙度、金属度）。会统一缩放至 256²。以下示例用已有材质，输出目录需为新路径。可用 --method qat4 或 --method bcf 指定编码方式。

~~~powershell
$py = ".\.venv\Scripts\python.exe"
$out = "outputs/runs/my_brick"
& $py -m scripts.encode_pbr data/processed/pbr/brown_brick_02 $out
$payload = (Get-Content "$out/encoding.json" -Raw | ConvertFrom-Json).payload
& $py -m viewer.unpack "$out/$payload" "$out/decoded"
~~~

只需保留 payload 指向的目录即可单独解压。输出三张 8 位 PNG 和两张着色预览。Viewer 中的 Auto 与 PreFit 切换的是配对实验的种子 42 文件，离线表格汇总另外两个种子。完整实验需要按下列顺序复跑，已存在的输出请改用新目录。首次缺图才执行带 --fetch 的命令。2G 完整源文件共 23,593,380 B。

~~~powershell
$py = ".\.venv\Scripts\python.exe"
& $py -m scripts.cohort_data --fetch
& $py -m scripts.holdout --fetch
& $py -m scripts.holdout --run outputs/runs/recheck12
& $py -m scripts.report_holdout --root outputs/runs/recheck12
& $py -m viewer --cohort outputs/runs/recheck12 --prefit research/2g/picks.json
& $py -m scripts.bench_prefit --out outputs/runs/recheck_serial
& $py -m unittest discover -s tests -q
~~~

[冻结版本](measurements/run.json) 7b56e59，含[源图哈希](sources.json)、[输入特征](features.csv)、[选择清单](picks.json)。[串行编码版本](measurements/serial.json) 89cd7eb。保留 [QAT 配置](measurements/qat.json)、[BCF 配置](measurements/bcf.json)、[训练记录](measurements/training.json)、[输入文件校验](measurements/inputs.json)、[像素指标](measurements/scalar.csv)、[GPU 属性](measurements/attributes.csv)、[384 条平面记录](measurements/lights.csv)及[96 条球面记录](measurements/sphere.csv)。CUDA 采样反传可能产生细微差异。
