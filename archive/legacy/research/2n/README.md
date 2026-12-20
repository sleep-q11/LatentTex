# 2N · 同样大小的神经材质文件，怎样把画面还原得更好？

[本地交互对照](../../outputs/runs/ntc_2n_v1/index.html) · [事前实验方案与路线调研](PROTOCOL.md) · [原始测量](measurements) · [输入来源与哈希](fresh.json)

**结论**　使用 NVIDIA 原版解码器和等大文件，训练前估算光照下的通道重要性，18 套独立材质的测试渲染 PSNR 平均增加 0.563 dB。用六套开发材质的固定平均权重已经可以增加 0.458 dB。逐材质自适应的额外收益为 0.105 dB。保留单次加权编码，暂停为每套训练四份再择优的做法。结论限于本次着色模型、素材和预算。

## 我们做了什么

- 成熟技术复用。[NVIDIA 原论文第 11 页](https://research.nvidia.com/labs/rtr/neural_texture_compression/assets/ntc_medium_size.pdf#page=11) 已讨论通道权重和外观误差驱动优化。[官方 Manifest](https://github.com/NVIDIA-RTX/RTXNTC/blob/main/docs/Manifest.md) 提供 `lossFunctionScale`。本轮直接用 NVIDIA 的 CUDA 训练、量化、文件格式和 Vulkan 解码。其他路线的取舍见[调研](PROTOCOL.md)，没有复现或跑分所有论文。
- 工程探索。对输入颜色 RGB、法线 XY、AO、粗糙度、金属度采样。把各通道分别增减 3/255，在四个光向下计算 GGX 渲染颜色的变化，除以实际扰动间距。对各通道的 RGB 均方变化率在第 98 百分位截断，求平均再开方，除以跨通道均值，裁剪到 [0.25, 3] 后再次归一到均值 1。这个有限差分近似忽略通道交互。训练期间固定八个权重，解码无需传入额外信息。实现见 [shade、weights、prepare](../../scripts/ntc_fit.py)。它只访问输入，所有材质执行同一套规则。
- 探索实验。研究这个预处理能否低成本替代逐步渲染的部分作用。本次只对照通道加权与码率分配，未直接比较可微渲染训练。依据现有证据将其称为工程改进，尚无首创性结论。

## 主实验

开发组 6 套不计入总分。独立组包括 13 套 Poly Haven 1K、3 套 SDK 自带 ambientCG 2K、2 套原生 Poly Haven 4K。非正方形输入复制边缘补齐。法线采用 OpenGL 方向，DX 输入翻转 Y，解码后从 XY 恢复正 Z 再归一。缺失金属度按 0。每套材质独立训练。独立性指测试材质未参与规则开发。

每个候选用相同的输入、随机种子 43、各分辨率分别 4000 / 8000 / 16000 步，关闭 GDeflate。低中高档是本项目为官方工具指定的 2.5 / 3.75 / 5 标称 bpp，实际文件含 Mip、权重和头部。单套中档分别 546,940 / 2,119,900 / 8,411,364 B。按组在四个预览视角上决策并封存，随后用另外四个视角测试。所有结果经保存、重新打开、解码和统一 GLSL 着色。屏幕指标取 512² LOD0 前景，球面剔除背景，SSIM 用有效窗口，FLIP 用 LDR 67 ppd。先平均每套四视角，再按材质等权平均。通道误差取整张纹理。

| 方案 | 实际 B | 渲染 PSNR ↑ | SSIM ↑ | FLIP ↓ | 法线角误差 ↓ |
|---|---:|---:|---:|---:|---:|
| 官方低档 | 20,325,656 | 36.017 | .92228 | .04059 | 3.941° |
| 官方中档 | 30,292,648 | 36.692 | .93371 | .03906 | 3.701° |
| 官方高档 | 40,259,636 | 37.114 | .93994 | .03892 | 3.566° |
| 中档统一固定权重 | 30,292,648 | 37.151 | .94108 | .03779 | 3.477° |
| 三档按预览分配 | 30,292,632 | 36.734 | .93528 | .03925 | 3.633° |
| **中档自适应** | **30,292,648** | **37.255** | **.94190** | **.03741** | **3.496°** |
| 最小化字节 | 28,367,784 | 36.827 | .93534 | .03807 | 3.613° |
| BC7 / BC5 / BC7，仅基础层 | 179,306,496 | 47.999 | .99571 | .01532 | .804° |

BC 采用已有 ISPC basic，列出实际块文件，无 Mip、容器和权重。它在更大的存储预算下画质明显领先。上表不能用来计算显存节省率。2M-A 与这里的材质、着色与运行路径不同，不做跨轮数值排名。

### 哪些效果值得保留

- 相对官方中档，PSNR 有 18/18 套、71/72 个视角提升。按材质成对 bootstrap 10000 次，种子 2026，95% 区间 [+0.456, +0.673] dB。1K、2K、4K 组均值分别增加 0.513、0.722、0.652 dB。FLIP 平均下降 4.22%，绝对差区间 [−0.00235, −0.00082]。两套 4K 样本不足以代表全部 4K 材质。
- 相对固定权重，PSNR 12/18 胜，平均差区间 [+0.031, +0.203] dB。FLIP 9 胜 9 负，差值区间跨 0。尚未证明逐材质自适应稳定改善感知质量。
- 相对官方高档，自适应中档总文件小 24.76%，平均 PSNR 高 0.142 dB。探索性差值区间 [−0.001, +0.285] 含 0，无法断言胜过高档。
- 完整四选一和只比较中档两种权重都在全部 18 套中选了加权中档。三档默认权重组合仅提高 0.042 dB，FLIP 变差。只做一次加权编码就能在该样本得到完整方案的分数。省空间模式按预览均分设下限，少用 6.35% 字节，但有 8 套 PSNR 退步，平均差区间 [−0.143, +0.416] dB。

### 代价与反例

对比官方中档，原色 PSNR 从 35.675 升至 36.118 dB。AO、粗糙度、金属度 MAE 分别从 .01128 / .01073 / .00540 增至 .01635 / .01278 / .00630。光照方向和着色模型改变时，参数损失可能更明显。主实验中 aerial_rocks_02 和 concrete_moss 的 FLIP 上升。交互页提供两个反例按钮，跳转到该材质 FLIP 退步最大的视角。建议下一次在独立场景光照下检验，并对参数误差设置统一上限。

### 事后复核

每组按名称取第一套，改用种子 2026，两边均用 CLI 默认 100000 步，文件字节逐对一致。样本与主实验重叠，步数与随机种子同时改变，无法分离二者影响。[包与测量](measurements/long)

| 材质 | 官方 → 加权 PSNR | 官方 → 加权 FLIP |
|---|---:|---:|
| aerial_rocks_02 | 31.913 → 32.207 | .05687 → .05552 |
| MetalPlates013 | 38.744 → 39.912 | .02747 → .02550 |
| brick_floor_003 | 41.879 → 42.551 | .02287 → .02168 |

### 计算成本

RTX 4060 Laptop，驱动 621.01。18 套主实验编码进程时间合计，官方中档 62.83 秒、加权中档 60.57 秒、四种候选合计 256.46 秒。包含 CLI 启动，未计 Python 输入准备、权重估算、评估与预览。部分任务并行，有资源竞争，不据此声称编码加速。额外用未参评的橡木 1K 试跑自定义命令，准备与写入约 0.32 秒。

[串行重测](measurements/timing.csv) 每套随机排列三种模式，每次取 CLI 20 次 Vulkan 整套解压的中位数，组内再取中位数。单位 ms。

| 分辨率 | 官方中档 | 加权中档 | 加权关闭 CoopVec |
|---|---:|---:|---:|
| 1K | 0.316 | 0.316 | 1.486 |
| 2K | 0.920 | 0.915 | 4.358 |
| 4K | 3.7675 | 3.7435 | 17.972 |

CoopVec 加速来自官方实现，关闭后数值路径也可能改变。渲染评分使用开启时的解码输出。此处没有在 Bistro 对着色器逐像素采样计时，没有测显存常驻量。

## 使用和复现

在仓库根目录，使用锁定的 uv 环境。只重算结论需要 Python 和 NumPy，无需下载 SDK、材质或运行 GPU。

```powershell
.venv\Scripts\python.exe -m scripts.report_ntc research/2n/measurements
.venv\Scripts\python.exe -m unittest discover -s tests -p test_ntc.py
```

完整实验使用 [RTXNTC v0.10.1-beta Windows x64](https://github.com/NVIDIA-RTX/RTXNTC/releases/tag/v0.10.1-beta) 的 RTXNTC_windows_x64_v0.10.1b.zip，SHA256 为 `ce87104df62184fd035b4b56fe6ffea870faf82da86295ec5ee6b1909aed9eed`。解压目录 `outputs/runs/ntc_sdk/official` 下应直接包含 bin/windows-x64/ntc-cli.exe、配套动态库及 assets。工具与原图保留本地。需支持 CUDA 训练、Vulkan CoopVec 解码和 OpenGL 的驱动。训练工具与库分别为 main-8311b54 和 HEAD-a8dca62。项目未修改官方二进制。

**压自己的材质**　提供同尺寸 RGB 颜色、OpenGL 法线和按 AO / Roughness / Metallic 排列的 ARM，8 位正方形，边长 256–4096 且为 2 的幂。指定新目录，默认只编码加权版，`--compare` 附加普通权重版。可选 `--steps` 和 `--rate`。产物在 weighted/material.ntc，解码图在 weighted/decoded。

```powershell
$py = '.venv\Scripts\python.exe'
$m = 'data/processed/pbr/oak_wood_planks'
& $py -m scripts.encode_ntc --color "$m/Diffuse.jpg" --normal "$m/nor_gl.jpg" --arm "$m/arm.jpg" --out outputs/runs/oak_demo --compare
```

**复跑实验**　首次在新机器上准备六套开发组和 15 套 Poly Haven 独立组时才需要联网。另三套来自 SDK。原始下载链接和哈希见 fresh.json。原样重跑应使用新输出目录，保留旧记录。

```powershell
$py = '.venv\Scripts\python.exe'
& $py -c "from scripts.cohort_data import download; from scripts.ntc_fit import DEV; download({'dev':DEV})"
& $py -m scripts.ntc_sources --fetch
$d = 'outputs/runs/ntc_2n_replay'
& $py -m scripts.ntc_fit --out $d
& $py -m scripts.ntc_fit --out $d --fixed
& $py -m scripts.ntc_bc --out $d
& $py -m viewer.ntc_panel --out $d
& $py -m viewer.ntc_panel --out $d --test
& $py -m scripts.ntc_timing --out $d
& $py -m scripts.ntc_long --out $d
& $py -m scripts.report_ntc $d --html
```

开发组预览时 HEAD 为 `21fc493`，在独立评分前增加固定权重和最小化字节对照，独立组封存于 `cdbd6be`。重跑会为开发组额外生成 compact 方案，不影响独立组。每组 freeze.json 记录可执行文件、视角、着色器、输入、压缩物和解码输出摘要。报告从预览表独立重算选择并核对封存结果。原始 CSV 以每材质、方案、视角记录。GPU 训练在不同软硬件环境可能不逐字节复现。
