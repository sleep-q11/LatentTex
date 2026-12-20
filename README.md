# LatentTex · 动态 PBR 材质压缩

我们研究如何把美术工具烘焙的多组 PBR 贴图交付为小型资产，让使用者按时间取出材质、调节变化进度并重新打光。当前案例为金属生锈。PCA 提取同一像素跨时间和通道的变化规律，NVIDIA RTXNTC 压缩空间系数图。

**[打开本机 17 帧对照](outputs/runs/rust_pca_v2/verified/index.html)** · [实验报告与复跑方法](research/rust_pca/README.md) · [交接记录](PROJECT_HANDOFF.md)

第 39 帧没有参与拟合。下图从左至右分别是烘焙参考、PCA + NTC 质量档和首尾插值。

![第 39 帧生锈位置对照](outputs/runs/rust_pca_v2/verified/compare_039_1.png)

## 当前基线

| 交付方式 | 文件大小 | 8 个中间帧渲染 PSNR |
|---|---:|---:|
| 9 帧独立 NTC，按相邻帧插值 | 4,921,704 B | 37.47 dB |
| 首尾两帧 NTC | 1,093,712 B | 30.10 dB |
| PCA + NTC 质量档 | 954,452 B | 36.38 dB |
| PCA + NTC 紧凑档 | 550,052 B | 34.48 dB |

大小包含重建所需的时间表。此处仅报告单套 1K 材质的离线结果。对照页用固定条件下的预渲染图，尚无实时渲染耗时或显存结论。

## 运行环境

从项目根目录运行。Windows x64、Python 3.11、项目独立的 `.venv`，依赖由 [uv.lock](uv.lock) 锁定。已配置的本机可直接运行以下命令。新环境使用 `uv sync --locked`。

```powershell
& .\.venv\Scripts\python.exe -m unittest discover -s tests -q
& .\.venv\Scripts\python.exe -m scripts.rust_pca --package outputs/runs/rust_pca_v2/k8_7.5/package --frame 39 --out outputs/runs/example_039
```

输出目录必须是新路径。只解码需要 [质量档本机文件](outputs/runs/rust_pca_v2/k8_7.5/package) 中的 `material.ntc` 和 `curves.npz`，以及官方解码环境。训练用 CUDA，解码用 Vulkan CoopVec，评分用 OpenGL 4.5 和 CUDA。

- [RTXNTC v0.10.1-beta](https://github.com/NVIDIA-RTX/RTXNTC/releases/tag/v0.10.1-beta) 的 Windows x64 发行包解压至 `outputs/runs/ntc_sdk/official/`，其下应有 `bin/windows-x64/ntc-cli.exe` 与配套 DLL。编码前会检查 [CLI 哈希](scripts/rust_pca.py)。
- 重新烘焙需要 Blender 和 [UCL 原始场景包](https://ndownloader.figshare.com/files/49944105)，解压至 `data/processed/ucl_ode/`。来源为 Chen Liu 和 Tobias Ritschel 的 [Dynamic Flash Video Data](https://doi.org/10.5522/04/27284667)，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。
- 场景、SDK、已烘焙贴图、压缩包和对照页仅存本机。Git 保存脚本、实验约定和数值记录。

[历史项目归档](archive/README.md) 仅用于回溯。
