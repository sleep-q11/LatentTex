# LatentTex 第二阶段 · 按 UV 解码的神经材质

## 目标和边界

在给定材质的存储预算下，一次 UV 查询能否从共享特征恢复颜色、切线空间法线、环境遮蔽、粗糙度和金属度？如果能，哪些通道受益，哪些细节被牺牲？

与第一阶段的通用 RGB 自编码器分开维护。此处为每套材质单独训练一份特征和解码器，优化目标是逼近这套材质在不同位置的属性。所有字节都归这套材质，不跨材质摊薄。第一阶段的留出图片 PSNR 与这里的拟合结果不能直接比较。

参考 [Weinreich 等，论文第 3–4 节](https://arxiv.org/html/2311.16121v2) 中的特征优化、坐标采样和 BC6 训练方法，以及 [Ubisoft 上线说明](https://www.ubisoft.com/en-us/studio/laforge/news/415slmB3ZGzv8d2LhO9QT/shipping-neural-texture-compression-in-assassins-creed-mirage) 中的单隐层 MLP、硬件过滤与 BC1 路线。原型采用自选参数，不依赖预训练权重。

## 研究顺序

已完成 [2C 通道容量与空间对齐](PBR_2C.md) 和 [2D 标量量化与实时预览](VIEWER.md)。现按 [2E 性能与 BC1 研究协议](DECODER.md) 引入 Belcour 与 Benyoub 的 HPG 2025 论文。连续 LOD 与独立材质扩样仍待验证。

| 里程碑 | 控制变量和操作 | 验收、决策 |
|---|---|---|
| 2A · 数据与随机访问 | 从同一套贴图采集连续 UV，直接优化网格与 MLP。固定 LOD 0，双线性采样，周期边界 | 像素中心、跨边界和单位法线测试通过。仅凭特征与解码器，可在任意 UV 重建属性 |
| 2B · 联合与独立对照 | 4 套材质 × 2 种结构 × 3 个种子。各自导出 4 位和 8 位。固定总权重、特征数量、UV 序列和训练步数 | 按通道报告逐材质误差，用实测字节审核预算。保留未量化结果以定位损失。不同通道结论冲突时报告取舍 |
| 2C · 相关性与容量 | 固定结构，把法线或 ARM 各自循环平移整数网格单元，保持各通道分布，破坏跨图对齐。分别重训两种结构。交换独立布局中颜色与法线的 2/1 通道分配。增加 3、6、12 通道及 2/6 位率失真点 | 比较对齐与错位时的联合收益差，分离基线容量偏置。对齐收益若不稳定，扩大材质种类后再下结论。更换布局应升级 MAT1 版本并重算解码器开销 |
| 2D · 标量 QAT | 同一检查点分支比较 4 位 PTQ / QAT，导出打包特征并用 GLSL 解码 | 比较连续采样、像素中心和多光照渲染，保留负结果 |
| 2E · GPU 成本与 BC1 | 先固定网络测量着色器，再验证 BC1 端点、索引、文件和硬件采样 | 独立验证误差、真实字节、渲染质量和 GPU 耗时，区分工程改写与论文复现 |
| 后续 · 细节与过滤 | 保持总字节近似相等，比较不同分辨率与多层网格。训练独立 mip 参数，随机采连续 LOD，逐级双线性后跨级插值，目标端匹配过滤并归一法线 | 除像素中心外，保留固定随机 UV/LOD 做验证。检查整数 LOD 两侧连续性、远近变化闪烁和高光稳定性，计入全部 mip 文件 |

### 判断标准

1. 对每项误差先在同一材质、同一种子、同一位宽下配对，再跨种子汇总。通道间不按裸数值大小排序。
2. 颜色报告 PSNR，法线报告平均与 P95 角误差，AO、粗糙度、金属度各报 MAE。用光照预览检查误差是否转化为可见的高光或轮廓变化。
3. 始终分别报告特征字节、解码器字节和总 bpp。训练耗时与显存只用于判断本机实验成本。硬件 BC 基线、缓存、采样和着色耗时要在第三阶段单独实测。
4. 2B 只比较两套完整设计。只有在 2C 的对齐消融和通道预算控制后，才讨论跨图相关性的因果作用。保留其他材质作为后续验证，避免只选择效果最好的样例。

## 当前实现 · 2A 和 2B

### 资产

使用 [Poly Haven CC0 资产](https://polyhaven.com/license) 的 [红砖](https://polyhaven.com/a/red_brick)、[木板](https://polyhaven.com/a/wood_planks)、[锈金属 03](https://polyhaven.com/a/rusty_metal_03)、[锈金属 04](https://polyhaven.com/a/rusty_metal_04)。按 [Poly Haven 贴图规范](https://docs.polyhaven.com/en/technical-standards/textures) 读取 Diffuse、nor_gl 和 arm 三张图。原始 1K JPG 的 URL 与 SHA-256 保存在各自的 source.json。ARM 的 RGB 分别为 AO、粗糙度、金属度。前三套金属度几乎恒定，应单独看第 4 套。JPG 的通道串扰和预处理缩放也是误差来源。

### 结构与预算

训练时从 256×256 参考图按相同 UV 随机取样。每个位置的监督向量为 9 个数，依次是 RGB、单位法线 XYZ、AO、粗糙度和金属度。OpenGL 法线由 2×RGB−1 解码，在缩放后、插值后以及解码输出后都归一化。颜色在原图编码域计算误差。每个材质训练 1000 步，每步 4096 个 UV。Adam 网格学习率 0.04，网络 0.01，FP32。损失为五项等权平均，分别是颜色三通道 MSE、1−法线点积及三个标量各自的 MSE。等系数不保证各项对梯度贡献相等。

- 联合模型从 128×128×6 可学习网格中双线性采样，经过 6→18→9 的单隐层 ReLU 网络。
- 独立模型把同样大小的网格分成 2+1+1+1+1 个互不连通的特征通道，五个网络分别为 2→15→3、1→15→3、1→13→1、1→14→1、1→14→1。单个网格张量便于批处理，五个分支的特征和权重彼此不共享。
- 两种模型都含 98,304 个特征标量和 297 个 MLP 参数。每个网格通道独立做最小值/最大值量化，以免独立方案共享量化范围。每包 6 个 LTX1 文件和 1 个 MAT1 文件。MAT1 保存模式编号、输出与网格尺寸、297 个小端 FP32 参数。各分支在一个文件内，权重总长度相同。解码无需原图。
- 训练位于连续 UV 空间，主评价使用全部像素中心，直接比较读回后的浮点预测和目标。可视化 PNG 的 8 位舍入不计入评分。LTX1 需要先解包到内存，之后按 UV 查询，不支持 BC 硬件直接读取。

### 复现

```powershell
$py = ".\.venv\Scripts\python.exe"
# 已有样本可以跳过此行
& $py scripts/prepare_pbr.py --fetch
& $py -m unittest discover -s tests -v
& $py scripts/train_material.py --config configs/material.yaml
& $py scripts/report_material.py
$r = "outputs/runs/pbr_grid_v1"
& $py scripts/decode_material.py "$r/red_brick/joint_42/b8" "$r/decoded"
```

训练保护已有实验，重跑时请复制配置并更改 run_dir。初次运行结果在 [metrics.csv](outputs/runs/pbr_grid_v1/metrics.csv)，bits=0 表示未量化参照。各模型训练曲线采样和显存位于 training.json。可从 [模型](models/material.py)、[数据与编解码](src/material.py)、[训练](scripts/train_material.py) 和 [测试](tests/test_material.py) 开始阅读。

报告脚本可用 `--run-dir` 指向新目录。它会在 CPU 上重读每一份模型，对照 GPU 计算的全图分数，复查文件大小，并在固定随机种子 2026 的 8,192 个连续 UV 上另行计分。详见 [首轮实验记录](PBR_STUDY.md)。预览的侧光只显示法线与固定光向量的点积，未模拟完整 BRDF。
