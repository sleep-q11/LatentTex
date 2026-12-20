# 2N · 相同 NTC 文件预算下的材质选择

研究问题：给定相同的官方解码器和压缩文件字节上限，能否通过训练权重与离线分配让独立光照下的重建更接近参考？这轮不做自定义传统编码。继承项目全局预算的研究方向，暂不声称新算法或实时显存下降。

## 公开路线与取舍

- 直接复用 [NVIDIA RTXNTC 0.10.1 beta](https://github.com/NVIDIA-RTX/RTXNTC/releases/tag/v0.10.1-beta) 的联合特征、完整 Mip、CUDA 训练、[Manifest 通道损失权重](https://github.com/NVIDIA-RTX/RTXNTC/blob/main/docs/Manifest.md)和 Vulkan Cooperative Vector 解码。官方也有[按目标 PSNR 搜索](https://github.com/NVIDIA-RTX/RTXNTC/blob/main/docs/SettingsAndQuality.md)，与本文跨材质文件预算的约束不同。
- [Ubisoft](https://arxiv.org/abs/2311.16121) 与 [Intel](https://arxiv.org/abs/2506.06040) 的 BC 特征和硬件过滤适合运行时直接采样。项目已有 BC1 路线，这轮固定解码器，避免同时改变格式和分配。另见 [Intel TSNC](https://github.com/intel/tsnc)。
- [AMD 各向异性采样](https://arxiv.org/abs/2611.12650)、[共享解码与材质聚类](https://arxiv.org/abs/2608.27888)分别处理足迹与线程分歧，完整解压基准无法验证这些收益。[特征字节压缩](https://arxiv.org/abs/2612.12666)强调文件与运行时的区别。本轮关闭 GDeflate，直接使用实际文件长度。
- [基于渲染结果的纹理评价](https://www.nist.gov/publications/objective-image-quality-assessment-texture-compression)与 [FLIP](https://research.nvidia.com/publication/2020-07_flip-difference-evaluator-alternating-images) 作为评价依据。代码复用项目既有 GGX、视角和评价模块。

## 预先约定

- 训练开发组为 6 套既有 1K Poly Haven。新增 13 套 1K、2 套原生 4K Poly Haven 与 3 套 SDK 自带原生 2K ambientCG 属于独立评估组。原材质不重叠。每套独立编码是实验的一部分，验证的是规则而非跨材质共享网络。非方形输入用边缘补齐到长边。统一颜色 RGB（sRGB）、法线 XY、AO/粗糙度/金属度，DirectX 法线转换为 GL，缺失金属度按非金属。8 通道。所有配置读同一份转存 PNG。无人工逐材质决策。
- 常规 BC7 / BC5 / BC7 沿用 ISPC basic，LOD0 对照，单列 LOD0 字节，不推算全链。NTC 含全部 Mip，固定随机种子 43，默认训练权重的低、中、高 2.5、3.75、5 bpp 和敏感度加权的中档。每个候选 1K 4000 步，2K 8000 步，4K 16000 步。标称值不作字节依据。SDK 随附 CLI 原样使用，非默认步数。
- 探索 A：仅由输入材质对八个通道做正负扰动，以多个光照下的 GGX 显示 RGB 变化估计局部敏感度，缩减极端值、归一后传入 lossFunctionScale。检验同码率重建。探索 B：从三档默认权重选取。主方法 C：三档加中档加权候选中每材质选一个。B/C 都仅根据四个预览视角的平均 PSNR 和实际字节，精确求解多选背包。另测固定中档内只选普通或加权两者。按来源、原生分辨率独立编组，组预算为官方中档实际字节总和。统计并披露训练成本。
- 每材质用 configs/views.yaml 的前四个 preview 决策，先封存方案，之后才计算前四个 test（平面、球、倾斜、波浪，均 512²）。评估 LOD0，GLSL 双线性读取解压到 8 位的纹理；与 RGB、法线和参数的全图误差分开。每材质等权、每视角等权。主判据为 18 套独立评估材质在不超预算下平均 PSNR 提高且平均 FLIP 下降。列出差值、胜负与负面结果，按材质成对重采样 10000 次（种子 2026）。额外报告 SSIM、法线角误差和 20 次 Vulkan 全量解压中位时间。独立组中的 2K / 4K 数量小，不能据此宣称普遍优越。

补充检验（开发组预览后、独立组评分前）：六套开发材质都选加权版，故加入开发集八个权重的逐列算术平均作为统一固定权重对照。它不加入候选，检验自适应部分能否独立贡献。另以官方中档预览平均 PSNR 为下限，在相同四个候选中最小化总字节，作为次要节省实验；不根据测试结果调整下限。
