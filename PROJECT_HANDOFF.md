# LatentTex · 动态材质研究交接

当前目标是从烘焙序列恢复可调进度、可重新打光的 PBR 参数。先读 [阶段报告](research/rust_weights/README.md) 与 [实验约定](research/rust_weights/PROTOCOL.md)，打开[交互材质实验台](outputs/runs/rust_weights/demo.html)。常规研究从本页列出的材料出发，旧项目仅在明确需要复现或比较时查阅。

## 工作入口

| 环节 | 文件与数据 |
|---|---|
| 烘焙 | [Blender 脚本](scripts/bake_ucl_rust.py) · [读回检查](scripts/check_ucl_rust.py) · 本机 `data/processed/ucl_ode/` |
| 输入 | `outputs/runs/ucl_rust_1k/` 的 9 帧用于拟合。另 8 帧在 `outputs/runs/ucl_rust_midpoints/` |
| 压缩、解码 | [PCA 与时间插值](scripts/rust_pca.py) · [官方 SDK 适配](src/ntc.py) |
| 评价 | [评分入口](scripts/eval_rust.py) · [渲染器](src/ggx.py) · [着色器](src/ggx.frag) · [指标](src/view_metrics.py) |
| 复核 | [对照页生成器](scripts/rust_gallery.py) · [逐帧测量](research/rust_pca/scores.csv) · [单元测试](tests/test_rust_pca.py) |
| 第二轮 | [权重筛选](scripts/rust_weights.py) · [新时间点评价](scripts/eval_rust_weights.py) · [粗糙度越阈时间](scripts/rust_timing.py) · [WebGL 2 演示生成](scripts/rust_demo.py) |

基线运行目录为 `outputs/runs/rust_pca_v2/`，只采用其中 `verified/` 的评分。质量档目录 `k8_7.5` 中的 7.5 是请求值，SDK 实际选择 6.667 bpp。不要覆盖已有数据和原始场景，复跑指定新目录。

## 下一轮需要分清的问题

1. 第二轮已分离 8 位量化和 NTC 的影响。优先研究动态过程本身，例如能否根据变化速度自动决定在哪些进度烘焙、保留多少时间点。对比固定、非均匀及仅首尾采样，按相同文件预算检验时间变化。
2. `outputs/runs/rust_weights/` 的 `impact32` 为本轮演示包，`uniform36` 的粗糙度越阈时间略准。第 1 轮 8 个中点和第 2 轮 `outputs/runs/ucl_rust_quarters/` 16 个时间点均已使用。后续选型另留未用帧。原始锈迹遮罩仅作参考。当前材质的 AO、金属度恒定。
3. 保留独立逐帧 NTC 和首尾插值对照，区分同包时间消融与不同包。按真实字节、时间误差、渲染质量分别评价。浏览器预览使用预解码系数，显存和实时 NTC 性能需要独立测量。

后续沿用官方 RTXNTC 训练与解码。中文协作，保留实验配置、原始测量和反例。安装依赖前说明用途，下载大型数据集前先确认，未经授权不推送。
