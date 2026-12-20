# 一份神经纹理能保留九个生锈状态吗？

[17 帧交互对照](../../outputs/runs/rust_pca_v2/verified/index.html) · [实验约定](PROTOCOL.md) · [输入和方差](setup.json) · [采样帧选型](selection.json) · [汇总](summary.json) · [逐帧逐视角](scores.csv)

试验只使用 Chen Liu 与 Tobias Ritschel 的 [UCL 场景](https://doi.org/10.5522/04/27284667)（[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)）中的 metal_rusting.blend。以 Blender 5.3.1 从两个 BSDF 混合后烘焙到 1K 贴图的参数为参考。没有使用源程序或显式锈迹遮罩来拟合进度。原始程序化材质本身也能交付给 Blender 使用者，本试验针对需要烘焙、目标端不能求值原始节点的流程。

## 结果

下表使用 9 个采样帧和 8 个留出帧。各数值依次为平面、球面、侧光平面的前景评分等权平均后再对帧平均。中间帧使用相邻时间点插值。首尾方案只使用第 0 和 99 帧。FLIP 越低越好，PSNR 单位 dB。

| 方法 | B | 采样 PSNR | 中间 PSNR | 中间 SSIM | 中间 FLIP |
|---|---:|---:|---:|---:|---:|
| 9 份 NTC | 4,921,704 | 36.93 | 37.47 | .9542 | .03282 |
| 首尾 NTC | 1,093,712 | 30.84 | 30.10 | .8457 | .11262 |
| PCA 8 维 + NTC 紧凑 | 550,052 | 34.47 | 34.48 | .8953 | .04435 |
| PCA 8 维 + NTC 质量 | 954,452 | 36.40 | 36.38 | .9341 | .03923 |
| 浮点 PCA 8 维，仅诊断 | — | 46.29 | 45.58 | .9947 | .02698 |

- 9 帧 × 1024² × 6 个 8 位通道为 56,623,104 B。原始 27 张输入 PNG（含冗余法线 Z 和常量）实际合计 29,102,690 B。烘焙参考的 AO 和金属度恒为 1，双方均从约定恢复。NTC 计完整 Mip 文件，评测只用最高分辨率贴图。文件口径不代表显存或采样时间。
- 每个像素的 54 维轨迹经 PCA 转换为 8 个系数，空间图编码到一个官方 NTC。3,268 B 的 curves.npz 保存 FP32 均值、投影基、量化范围和整数时间。对目标帧插值时间基并与系数点乘即可还原颜色、法线 XY 和粗糙度。只验证了离线重建。素材目录名 7.5 是请求值，工具实际选择 6.667 bpp。3.75 档与独立 NTC 使用相同标称码率。各包固定训练步数，未对齐总训练成本。
- 8 维保留约 99.56% 的方差。12 维质量档的中间帧 FLIP 更低（.03590），但 PSNR 低了 .23 dB。本次按采样帧 PSNR 选 8 维。浮点到最终产物的差距包含系数缩放、量化和有损神经压缩。第 0 帧质量档丢失高光里的细纹（35.96 对 41.24 dB）。第 39 帧首尾模型使锈迹提前扩散（25.27 对质量档 35.85 dB）。只验证单个材质、单种子与离散时间点，未测时间闪烁。
- 非等间隔插值测试发现早期版本用错区间起点，修复后用同一批包完整重评。仅 verified 目录和本页链接的归档有效。第 57 帧额外独立从两文件重建，在三视角与正式评测逐像素相同。

## 本机复跑

环境为 Windows、RTX 4060 Laptop、RTXNTC 0.10.1、项目 .venv 和现有 UCL 数据。脚本要求新目录。已有两批烘焙结果时可跳过 Blender。[主线环境说明](../../README.md) 列出依赖、数据与 SDK 位置。

```powershell
$blender='D:\softwave\develop\Blender\Blender5.3.1\blender.exe'
& $blender -b --factory-startup -Y data/processed/ucl_ode/metal_rusting.blend --python-exit-code 1 -P scripts/bake_ucl_rust.py -- --out outputs/runs/ucl_rust_1k
& $blender -b --factory-startup -Y data/processed/ucl_ode/metal_rusting.blend --python-exit-code 1 -P scripts/bake_ucl_rust.py -- --out outputs/runs/ucl_rust_midpoints --frames 6 18 30 39 46 57 69 86
$py='.\.venv\Scripts\python.exe'
$d='outputs/runs/rust_pca_replay'
& $py -m scripts.rust_pca --out $d
& $py -m scripts.eval_rust $d --dest "$d/verified"
& $py -m scripts.rust_gallery "$d/verified"
```

只从当前交付包恢复一个时间点（允许 0 至 99 的小数帧号），无需训练或读取烘焙参考。恢复到新目录的三张贴图可继续用于 PBR 着色。

```powershell
& .\.venv\Scripts\python.exe -m scripts.rust_pca --package outputs/runs/rust_pca_v2/k8_7.5/package --frame 39 --out outputs/runs/rust_frame39
```
