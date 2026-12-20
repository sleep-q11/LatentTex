# 一块铁板在什么时候变粗糙？

[交互材质实验台](../../outputs/runs/rust_weights/demo.html) · [逐帧对照与时间曲线](../../outputs/runs/rust_weights/verified/index.html) · [两文件交付包](../../outputs/runs/rust_weights/impact32/package) · [实验约定](PROTOCOL.md)

把进度拉到 **53**，切换「九个时间点」和「只用首尾插值」，再切到粗糙度。此时参考中有 14.60% 的像素超过粗糙度中间值。九点重建为 14.57%，同一包仅用首尾插值为 57.71%。只保留开始和结束的状态，会让大块表面过早变粗糙。换回着色视图，拖动光源可以看到高光随表面变化。

## 交付给谁

目标是使用烘焙贴图、无法直接运行作者节点图的渲染端。美术保留源材质，离线烘焙若干状态。制作工具把每个像素的九组颜色、法线 XY 和粗糙度串成 54 维轨迹，PCA 变为八个空间系数。官方 RTXNTC 联合编码两张四通道系数图。目标端解码一次后，按进度在相邻时间点之间插值六组线性函数，用同一批空间系数求得当前 PBR 参数。可以直接跳到 41.5，也能倒着播放，无需逐帧累积。只能在采样范围内插值。

这里的人工智能环节是每套材质的神经纹理拟合，PCA 负责跨时间共享。离线训练一次，使用时只改进度和光照。这个案例还揭示了**需要保留哪些时间点**和**神经压缩需要优先保护哪些细节**是两个可分别测量的问题。

## 时间上的检验

本项为渲染评测后的补充分析，未据此调整权重。使用粗糙度作为本场景的变化标记。开始帧最小码值 108，结束帧最大值 227，中点为 167.5。对参考和各方案都只读首尾加 16 个新时间点，在相邻观测间线性估计每个像素第一次向上越过中点的帧号。参考共 713,730 个像素越过，平均绝对时间误差只计双方都越过的像素。漏检和多检单列。最后一列统计 16 个新时刻全图逐像素阈值分类不一致的比例均值。

| 方案 | 平均误差 / 帧 | 漏检 | 多检 | 分类不一致 |
|---|---:|---:|---:|---:|
| 原始贴图，仅首尾 | 12.44 | 0 | 0 | 9.64% |
| 原始贴图，九点 | 0.44 | 0 | 0 | 0.06% |
| 九帧独立 NTC | 1.38 | 5,418 | 6,835 | 0.75% |
| PCA 等权 36k | 1.01 | 7,269 | 3,238 | 0.50% |
| PCA 加权长训练，仅插值首尾 | 12.57 | 7,966 | 3,422 | 9.76% |
| **同一加权包，九点** | **1.08** | **7,966** | **3,422** | **0.55%** |

仅首尾与九点复用了相同的空间解码结果，可以隔离时间表的作用。以上为离散参考推算的粗糙度越阈时间，不能解读为逐帧实测精度或物理锈蚀面积。预览页用线性过滤后的系数直接着色，这里用逐像素恢复的 8 位参数。[测量代码](../../scripts/rust_timing.py) · [越阈时刻统计](timing.json) · [逐帧面积占比](coverage.csv)

## 空间压缩的取舍

在 16 个新时间点上，8 维浮点 PCA 和只量化系数的渲染 PSNR 分别为 45.93 与 45.95 dB。加入 4,000 步等权 NTC 后降到 36.39 dB。诊断集中在神经编码误差上。

先用同一批烘焙的九个采样时间做一次 4,000 步等权编码。将实际解码误差逐通道放回，观察渲染变化。第五主成分只占原始方差的 1.88%，主要表示法线 Y，单独扰动时渲染 MSE 约为全通道扰动的 44%。按各通道相对影响分配损失权重，通过 [NVIDIA 清单字段 lossFunctionScale](https://github.com/NVIDIA-RTX/RTXNTC/blob/main/docs/Manifest.md) 交给官方 CLI。时间表、解码方式和文件大小均不变。[权重与测量](probe.json) · [采样帧筛选](screen.json)

下表只报告新时间点。PSNR 越大越好，FLIP 越小越好。换光列采用额外波面与球面。变化误差为全部 25 个观测时刻相邻两帧的渲染差分相对参考差分的 RMS，单位为 8 位显示码值，间隔不均匀。

| 方案 | 总训练步数 | 字节 | 三视角 dB | FLIP | 换光 dB | 变化误差 |
|---|---:|---:|---:|---:|---:|---:|
| 首尾独立 NTC | 8k | 1,093,712 | 30.06 | .11367 | 29.37 | 2.439 |
| 九帧独立 NTC | 36k | 4,921,704 | 37.24 | .03322 | 36.82 | 1.589 |
| PCA 等权 | 4k | 954,452 | 36.39 | .03881 | 35.64 | 1.000 |
| PCA 加权 | 4k + 4k | 954,452 | 37.11 | .03769 | 36.18 | .996 |
| PCA 等权 | 8k | 954,452 | 37.50 | .03508 | 36.64 | .965 |
| PCA 等权 | 32k | 954,452 | 38.63 | .03329 | 37.70 | .933 |
| PCA 等权 | 36k | 954,452 | 38.68 | .03298 | 37.75 | .931 |
| **PCA 加权长训练** | **4k + 32k** | **954,452** | **39.88** | **.03219** | **38.63** | **.909** |

- 长训练包比九帧独立 NTC 节省 80.61%，平均高 2.63 dB。比较同样 36k 的两份 PCA 方案，加权提高 1.19 dB，16 帧中 12 帧改善。第 67、71、79、93 帧下降。平均法线角误差从 2.10° 降到 1.77°，但颜色 PSNR 从 39.86 降至 39.02 dB，粗糙度 MAE 从 .00605 增至 .00656。等权方案的时间误差略小。若优先保留粗糙度变化时间，可使用等权包。
- 预算只有 8k 时，等权训练更好。只比较最终 4k 编码，种子 43、17、89 的加权收益分别为 +0.72、+0.66、+0.94 dB，均复用种子 43 的权重。长训练只测种子 43。总步数计入一次测权的探针训练，不含候选搜索、渲染或 CPU 时间。独立 NTC 与 PCA 使用不同的特征网格和通道数。等步数无法保证相同计算成本。
- 交付包由 951,184 B 的 material.ntc 和 3,268 B 的 curves.npz 组成。独立 NTC 计九个实际文件。官方编码包含 Mip，仅评测 LOD0。单个 1K 场景，AO 和金属度恒为 1。未测引擎性能、显存或跨材质泛化。
- WebGL 2 演示离线预解码了两张 RGBA8 纹理，合计 8 MiB，HTML 中以 Base64 内嵌。浏览器每次调整进度只更新重建参数并绘制。脚本共享 GGX 着色代码，预览不经过离线评分的 PBR 取整步骤。演示中的首尾模式切换同一套系数的时间表。对照页下拉菜单中的首尾方案是两份独立 NTC。

[编码参数、散列与汇总](summary.json) · [逐帧逐视角评分](scores.csv) · [相邻变化](changes.csv) · [第一轮与来源](../rust_pca/README.md)

## 本机复跑

沿用[主线环境](../../README.md)与[第一轮](../rust_pca/README.md)的九帧和压缩输出。下列命令均在根目录运行。已有留出帧可跳过前两条 Blender 相关命令。每次选择新的结果目录。

```powershell
$py='.\.venv\Scripts\python.exe'
$blender='D:\softwave\develop\Blender\Blender5.3.1\blender.exe'
& $blender -b --factory-startup -Y data/processed/ucl_ode/metal_rusting.blend --python-exit-code 1 -P scripts/bake_ucl_rust.py -- --out outputs/runs/ucl_rust_quarters --frames 3 9 15 22 27 33 38 41 45 48 53 61 67 71 79 93
& $py -m scripts.check_ucl_rust outputs/runs/ucl_rust_quarters
$base='outputs/runs/rust_pca_v2'
$run='outputs/runs/rust_weights_replay'
& $py -m scripts.rust_weights $base $run
& $py -m scripts.rust_weights $base $run --controls
& $py -m scripts.eval_rust_weights $base $run "$run/verified"
& $py -m scripts.rust_timing $base $run "$run/timing"
& $py -m scripts.rust_demo "$run/impact32/package" "$run/demo.html"
& $py -m scripts.rust_gallery "$run/verified"
& $py -m unittest discover -s tests -q
```

来源为 Chen Liu 和 Tobias Ritschel 的 [UCL Dynamic Flash Video Data](https://doi.org/10.5522/04/27284667)，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。使用 metal_rusting.blend 烘焙、压缩、重建与重新打光。
