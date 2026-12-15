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
