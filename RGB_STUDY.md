# LatentTex · 真实照片与材质贴图的率失真实验

[交互查看](outputs/runs/rgb_sweep/report.html) · [汇总表](outputs/runs/rgb_sweep/summary.csv) · [逐图数据](outputs/runs/rgb_sweep/results.csv) · [JPEG 数据](outputs/runs/rgb_sweep/jpeg.csv) · [样本清单与哈希](data/processed/real_rgb/manifest.json)

## 先看相同预算

每图 2,067 B（含 19 B 文件头，未计权重），8 通道 × 8 位、16 通道 × 4 位、32 通道 × 2 位的平均 PSNR 为 **24.54、23.98、20.04 dB**。下图只展示种子 42 的两个样例。2 位时猫脸产生明显色块。红砖在三种设置下都丢失了大部分砖缝，尽管前两种仍有约 24.8 dB。对材质来说，检查结构很重要。

![相同文件大小下的三种分配](outputs/runs/rgb_sweep/equal_budget.png)

## 实验设计

- 12 张公开照片或实拍样本来自本地 [scikit-image](https://scikit-image.org/docs/stable/api/skimage.data.html) 和 scikit-learn，含灰度图转换的 RGB。china.jpg 来自 [danielbuechele](https://www.flickr.com/photos/danielbuechele/6061409035/)，flower.jpg 来自 [vultilion](https://www.flickr.com/photos/vultilion/6056698931/)，两者按 [CC BY 2.0](https://creativecommons.org/licenses/by/2.0/) 标注。所有图均中心裁剪并 Lanczos 缩放到 256×256。
- 12 张 [Poly Haven CC0](https://polyhaven.com/license) 游戏用材质贴图只取 1K 漫反射 JPEG，原始文件合计 8,653,701 B。留出 [红砖](https://polyhaven.com/a/red_brick)、[木板](https://polyhaven.com/a/wood_planks)、[岩石](https://polyhaven.com/a/rocky_terrain_02)、[锈金属](https://polyhaven.com/a/rusty_metal_03)。照片留出 Chelsea、china、flower、clock_motion。每类另外 8 张合并训练。按源图划分，检查像素哈希无重复。未测试法线或其他 PBR 通道。
- 使用同一四层卷积网络，空间网格 16×16。每种宽度独立训练 3 次，种子 42、43、44。固定批次顺序、Adam 0.001、MSE、batch 8，每次 300 轮共 600 步，使用末轮权重。改变宽度也会改变参数量。种子固定的是乱序和初始化随机源，形状不同的网络不会拥有完全相同的参数。
- RTX 4060 Laptop、FP32、关闭 TF32。15 次训练循环共 201.87 秒，峰值分配 107.55 MiB、峰值预留 140 MiB，均为 PyTorch 分配器口径。没有增广、早停或量化感知训练。
- 每个模型分别评估 4 种位宽和旧 NPZ。LTX1 对单图整个潜在张量用最小值和最大值量化。步长为 (max−min)/(2^b−1)，常量用步长 1。按高位优先连续打包，末字节不足补零。19 B 小端头含魔数、位数、C/H/W、float32 偏移及步长。解码端需要匹配的 decoder.pt。旧 NPZ 使用对称 int8 和 DEFLATE，与新格式同时改变了量化规则和封装，不单独归因于位数。
- 所有文件均写盘再读回，PSNR、MSE 和 SSIM 对保存后的重建 PNG 评分，SSIM 使用 11×11 均匀窗口和零填充。每个格子取 8 张图 × 3 个模型的算术均值，独立样本仍只有 8 张。浮点解码另记 float_psnr。每张每档预热一次、实测三次取中位，包含传输和潜在文件 I/O，不含模型加载、原图预处理及重建 PNG 写入。

## 结果

| 通道 | 2 位 dB | 4 位 dB | 6 位 dB | 8 位 dB ± 种子标准差 | 8 位 SSIM | Decoder B |
|---:|---:|---:|---:|---:|---:|---:|
| 8 | 20.041 | 24.220 | 24.528 | 24.541 ± 0.265 | 0.594 | 583,757 |
| 16 | 20.692 | 23.976 | 24.171 | 24.184 ± 0.555 | 0.596 | 632,909 |
| 32 | 20.037 | 24.275 | 24.457 | 24.470 ± 0.152 | 0.603 | 731,213 |
| 64 | 19.969 | 23.847 | 23.981 | 23.986 ± 1.229 | 0.609 | 927,821 |
| 128 | 19.562 | 23.034 | 23.164 | 23.169 ± 1.290 | 0.605 | 1,321,037 |

种子标准差由每次训练的 8 图平均 PSNR 计算。8 通道和 32 通道在 8 位下只差 0.072 dB，且三次中 32 通道两次更高。64 通道某次达到 25.09 dB，另一次只有 22.66 dB。数据不足以证明窄网络普遍更好。

| 位宽 | 照片 PSNR | 照片 SSIM | 纹理 PSNR | 纹理 SSIM |
|---:|---:|---:|---:|---:|
| 2 | 17.652 | 0.445 | 22.469 | 0.429 |
| 4 | 22.921 | 0.627 | 24.820 | 0.552 |
| 6 | 23.204 | 0.642 | 24.917 | 0.559 |
| 8 | 23.217 | 0.643 | 24.923 | 0.559 |

按全部通道和种子平均，纹理虽然有更高 PSNR，SSIM 却更低。6 位升至 8 位改善很小。与低位量化相比，重建细节不足在高位时仍然存在。

## 实际开销与 JPEG

**建议下轮保留 8 通道 × 6 位作低开销参照**。每张 1,555 B，0.190 bpp，MSE 0.0052255、PSNR 24.528 dB、SSIM 0.593，编码 4.36 ms、解码 4.95 ms。相对 8 通道 × 8 位每张少 512 B，平均只损失 0.013 dB。单独携带 Decoder 共 585,312 B。8 张共用一份 Decoder 合计 596,197 B，每图 74,524.625 B，相对 PNG 的 103,701.5 B/图为 1.39 倍压缩。未计 Python 环境、Encoder、报告和还原图。

JPEG 采用 4:2:0，扫 12 个质量档。Q5 平均 2,047.25 B、25.676 dB、SSIM 0.645，比平均 2,067 B 的 8 通道 × 8 位更好。两者只匹配均值。逐图限制 JPEG 字节数不超过 2,067 B 时，7 张有可选档，神经方案平均落后 1.454 dB，china 没有候选。1,555 B 时所有样本的候选 JPEG 均超预算，不能据此宣称同码率胜出。表中 matched_count 按图和种子计数，jpeg_gap 为神经方案减匹配 JPEG 的 PSNR。

本次为探索性比较。只有 4 张照片和 4 张纹理作留出集，观察结果后选出的参照组合需要在新数据上复核。下一轮可固定 2,067 B 预算，比较 8×16×16 与 2×32×32 两种空间布局，验证细网格是否更能保留砖缝。

## 复现

在项目根目录用 PowerShell 执行。样本已在本机准备好，可跳过准备命令。仅当缺少贴图时才需要 --fetch。运行目录默认复用配置和训练哈希匹配的完整训练，评估会刷新派生文件。原始样本、模型和图表由 Git 忽略。

```powershell
$py = ".\.venv\Scripts\python.exe"
& $py scripts/prepare_rgb.py --packages "D:\softwave\Conda\Lib\site-packages" --fetch
& $py scripts/train_sweep.py
& $py scripts/evaluate_sweep.py
& $py scripts/sweep_report.py
& $py -m unittest discover -s tests -v
$r = "outputs/runs/rgb_sweep"
& $py scripts/compress.py --checkpoint "$r/c8_s42/autoencoder.pt" --input data/processed/real_rgb/test/texture_red_brick.png --bits 6 --output "$r/example.ltx"
& $py scripts/decompress.py --checkpoint "$r/c8_s42/decoder.pt" --latent "$r/example.ltx" --output "$r/example.png"
```
