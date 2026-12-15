# 2E · 如何降低神经材质的 GPU 解码成本

## 核心文献与复现边界

[Laurent Belcour、Anis Benyoub，Hardware Accelerated Neural Block Texture Compression with Cooperative Vectors](https://arxiv.org/html/2506.06040v1)，HPG 2025，[版本与引用](https://arxiv.org/abs/2506.06040)。纳入 LatentTex 的核心研究范围。记录日期为 2026-12-15。

| 论文部分 | 关键设计 | 项目如何验证 |
|---|---|---|
| §3 特征布局 | BCF1 有四张 BC1 纹理。VarA 的边长倍率为 1、1、½、½，VarB 为 1、½、¼、⅛ | 同时计入所有层、权重、头和 mip。缩为两张六通道的实验应标记为工程变体 |
| §3 训练 | 4×4 块共享两个 RGB565 端点，每个纹素 2 位选择器。训练从一开始就模拟量化，学习端点及插值系数，并采样多级纹理 | 先验证真实块的位序和硬件输出。现有标量 QAT 只模拟独立标量的量化 |
| §4 协作向量 | 可见性阶段后把 8×4 像素分为无需推理、单模型和混合模型三类，混合区域按权重重排 | 当前单材质绘制已经共享同一套权重。多材质阶段才评估分类、重排和回写的成本 |
| §5 表 2 | 在文中两台设备上，隐藏层宽 16 时协作向量约为 1–2 倍，宽 64 时收益大得多 | 本项目宽度 18，先测现有着色器。不能把论文峰值加速套用到 RTX 4060 |

相关实现包括 [Intel TSNC SDK](https://github.com/intel/tsnc) 及其[硬件支持表](https://www.intel.com/content/www/us/en/developer/topic-technology/gamedev/tsnc.html)。未来对照先核对 SDK 版本、网络格式和驱动，分别测 FMA 和 LinAlg。SDK 数据不可直接替代论文条件。另保留 [Ubisoft BC6 原论文 §6.3](https://arxiv.org/html/2311.16121v2)、[上线时的 BC1 与选择性解码](https://www.ubisoft.com/en-us/studio/laforge/news/415slmB3ZGzv8d2LhO9QT/shipping-neural-texture-compression-in-assassins-creed-mirage) 和 [NVIDIA NTC 的三条解码路径](https://github.com/NVIDIA-RTX/RTXNTC/blob/main/docs/Renderer.md)。本轮不移植 SDK，不宣称原创。

## 测量前约定

基线为 Git 3f0cc17 的 1K 红砖 QAT4，种子 42、LOD 0、6→18→9，文件 787,743 B。保持原始着色器、BC7/BC5/BC7 512 对照、同样的相机和光照。一次全屏绘制包含 PBR。比较同轮相减的 GPU 时间，不把差值解释成 MLP 独占时间。

1. **工程假设**　原着色器的动态层数、循环寻址和手动纹理采样存在可消除成本。分别测位宽特化、融合反量化和批量取样。只在模型、文件和画质不变时报告等价加速。
2. **精度**　原始与优化版都对比九通道输出。在周期边界、像素中心与分数位置核对 FP64，最大绝对偏差不超过 2×10⁻⁵。额外检查四套材质在多方向光照下的最终画面。
3. **性能**　720p、1080p、1440p 满屏平面，预热后交错重复，记录顺序、原始查询、中位数、P95、代码与资产哈希。优先选择跨分辨率稳定且实现简单的路径。若同一批前后漂移明显，保留异常数据并独立复测。720p 额外开销低于 0.18 ms 为期望值。
4. **探索假设**　硬件 BC1 过滤可以减少解码前的采样工作，但块内共享索引可能损害质量。必须在接近相同预算下，同时看四方向渲染 PSNR、法线、有效数据、磁盘字节和时间。无质量验证的计时只作成本估计。

## 2E-1 · 保持模型不变的工程优化

Viewer 默认对 4 位材质启用 fast，在缺少 GL_ARB_texture_gather 的设备上用 vector。8 位与 BC 对照保留原路径。用 `python -m viewer --original` 可切回标量版本。新实现保持 297 个 FP32 参数，上传时折叠第一层缩放与偏置，省去 48 B 常数。每次解码仍计算 270 次乘加，未使用 Tensor Core。

第一层按隐藏神经元分为 4 组 vec4 和 1 组 vec2，第二层使用同样布局做点积。三层 R8UI 数组用 [textureGather](https://docs.gl/sl4/textureGather) 每层取四个邻居，仍手动解包和插值。以邻域中心为采样坐标，避免纹素边界取错侧。纹理数组的独立环绕避免跨层串色。

下表为 RTX 4060 Laptop、621.01、OpenGL 3.3 复测 C，单位 ms。每种分辨率预热 1.5 s，随机顺序 60 轮，每次预绘制一遍，再对四遍相同绘制取 GPU 查询均值。计时不含 CPU 准备。原始与优化版本都按此规则重测，不能与 2D 的单次计时直接相除。

| 方法 | 720p 中位 | 1080p 中位 | 1440p 中位 | 1080p P95 |
|---|---:|---:|---:|---:|
| BC 512 | 0.038 | 0.085 | 0.150 | 0.085 |
| original | 0.260 | 0.550 | 0.951 | 0.659 |
| fixed，固定 4 位 | 0.325 | 0.701 | 1.226 | 0.793 |
| fused，fixed 加折叠 | 0.272 | 0.581 | 1.015 | 0.685 |
| gather，fused 加四邻域读取 | 0.215 | 0.449 | 0.779 | 0.523 |
| vector，fused 加向量布局 | 0.107 | 0.260 | 0.447 | 0.334 |
| fast，同时使用后两项 | 0.099 | 0.242 | 0.414 | 0.296 |

前两项单独使用均慢于原版。向量布局对本机最有效，但未采集硬件计数器，不能断言原因。720p 相对 BC 的同轮额外时间中位数从 0.2254 降到 0.0607 ms。两次完整测量 B/C 的 fast 1080p 中位均为 0.242 ms，720p P95 分别为 0.154 和 0.099 ms，尾部仍有波动。以上仅代表单材质热缓存场景。

四套 1K 材质 PTQ4、QAT4 的两种优化路径对 FP64 最大偏差 1.66×10⁻⁶ 以内。QAT4 的四个光照方向相对原始着色器，每个 8 位分量最多相差一级，PSNR 最大漂移低于 0.000005 dB。分屏和纯神经两种窗口各完成 152 帧检查。以下命令均在仓库根目录运行，输出指定新目录。

~~~powershell
$py = ".\.venv\Scripts\python.exe"
& $py -m viewer.profile --out outputs/runs/new_profile
& $py -m viewer.validate_fast --out outputs/runs/new_quality
& $py -m viewer --smoke
& $py -m viewer --smoke --neural-only
~~~

本机保留 [A 标量消融](outputs/runs/decoder_a/raw.csv)。仓库收录 [B 首测](research/2e/decoder_b/raw.csv)、[C 复测](research/2e/decoder_c/raw.csv)、[C 配置及哈希](research/2e/decoder_c/config.json) 和 [16 组九通道校验](research/2e/decoder_quality/quality.csv)。清单中的 Git 值为测量前基线，源码哈希标识当次实现，随后提交为 534c5fb。

## 2E-2 · 两张 BC1 特征纹理的探索实验

双击 [LatentTex-BC1.cmd](LatentTex-BC1.cmd) 进入 256² 材质对照，选择 Rusty Metal 03 和 Red Brick 观察相反结果。默认窗口仍优先显示 1K 的标量特征。所有质量数据都取自磁盘重读后的真实 GPU 输出。

**实现边界**　从论文第 3 节移植端点和插值系数的量化感知训练，沿用本项目的 6→18→9 网络、五项损失与单级纹理。与论文的四纹理、多分辨率、多级过滤及 8×4 调度有区别。两次 textureLod 调用直接返回解压并双线性过滤后的特征。未使用协作向量。没有为提高结果调参或挑选种子。

每张 BC1 为 220×220，55² 块，每块两个 RGB565 端点和 16 个二位选择器。[BC1 格式规则](https://learn.microsoft.com/en-us/windows/win32/direct3d9/opaque-and-1-bit-alpha-textures)要求四颜色模式的首端点较大。序列化时交换端点并反转等级，等值端点强制使用索引 0。PyTorch 用 sigmoid 和直通梯度学习参数，模拟理想插值。硬件舍入并未完全模拟。24 张实测特征对 texture2ddecoder 独立解码的最大差为 1/255。

**控制条件**　重用 2D 四套贴图及 QAT4 包。匹配 42/43/44 种子、初始 MLP、4096 个连续 UV/步、1000 步、Adam 学习率和退火。BC1 从第一步量化，标量最后 300 步量化，网格尺寸和参数数量也不同，因此只能比较完整方案。12 次拟合分三批耗时 13.73 秒，PyTorch 峰值分配 54.86 MiB。GPU 计时沿用 2E-1 的协议，仅红砖种子 42，满屏平面。画质按四套材质、四方向、512² 同曝光画面取 PSNR 均值。

| 256² 目标 | 文件 B | GPU 有效 B | 渲染 dB | 720p ms | 1080p ms | 1440p ms |
|---|---:|---:|---:|---:|---:|---:|
| 传统 BC 128 | 49,152 | 49,152 | 35.54 | 0.039 | 0.088 | 0.158 |
| 向量化 QAT4 | 50,463 | 50,340 | 37.84 | 0.103 | 0.250 | 0.438 |
| 两张 BC1 特征 | 49,588 | 49,588 | 37.68 | 0.086 | 0.213 | 0.368 |

BC1 包按两张裸块文件加 1188 B 解码器计费，QAT4 含文件头，传统 BC 无容器头。未计入实验清单和驱动分配。此次 1080p 绘制中位时间比 QAT4 少 14.8%，P95 为 0.252 与 0.255 ms，尾部差别很小。两个方案都慢于传统 BC。

| 材质 | QAT4 dB | BC1 特征 dB | 差值 dB |
|---|---:|---:|---:|
| 红砖 | 36.57 | 34.41 | −2.17 |
| 木板 | 39.41 | 39.07 | −0.33 |
| 锈金属 03 | 39.67 | 40.97 | +1.29 |
| 锈金属 04 | 35.72 | 36.27 | +0.55 |

BC1 的颜色 PSNR 从 33.10 提升至 33.25 dB，平均法线误差从 1.838° 变为 1.840°，渲染反而低 0.16 dB。红砖还落后于传统 BC 的 35.07 dB。现有证据支持继续按材质对比，尚不足以替换默认模型。后续优先核对砖缝的通道误差与块边界关系，再考察多分辨率布局。

[训练清单](research/2e/bcf_results/fit.json) · [逐材质评分](research/2e/bcf_results/attributes.csv) · [光照结果](research/2e/bcf_results/lights.csv) · [交错计时](research/2e/bcf_results/raw.csv) · [源码与模型哈希](research/2e/bcf_results/run.json) · [本机裁切图](outputs/runs/bcf_results/crops.png)

复跑需要已经按 [2D 步骤](VIEWER.md) 生成 qat_v2 包、BC 对照和四套原图。下例用于首次生成。已有数据时复制配置并更换 run_dir，给研究脚本传入对应的 --root 和全新的 --out，给窗口传入 --bcf-root 和 --bcf-scores。需要支持 S3TC 的 OpenGL 设备。单元测试核对位序、交换、等值端点、梯度与独立解码。

~~~powershell
& $py -m scripts.fit_bcf --config configs/bcf.yaml
& $py -m viewer.study_bcf --out outputs/runs/bcf_results
& $py -m viewer --bcf
& $py -m viewer --bcf --neural-only --smoke
& $py -m unittest discover -s tests -v
~~~
