# LatentTex

Latent Texture Representation & Compression

**研发方向 · 仅基于 NVIDIA RTXNTC 官方 SDK。** [项目交接与 2O 建议起点](PROJECT_HANDOFF.md) 汇总运行环境、代码入口、当前证据和未验证事项。LatentTex 继续研究输入处理、训练权重、资源预算与场景集成。独立神经编解码器已停止研发。

**2N · 按渲染敏感度训练神经材质**　[18 套材质交互对照](outputs/runs/ntc_2n_v1/index.html) · [研究结果与编码命令](research/2n/README.md) · [原始测量](research/2n/measurements)。与相同步数和文件大小的 RTXNTC 官方中档相比，平均渲染 PSNR 提高 0.563 dB，其中自适应相对固定权重多获 0.105 dB。两套材质 FLIP 退步，本轮未测显存。

## 历史实验与演示

以下旧版 Viewer 和 Bistro 启动器保留供复现，尚未接入官方 RTXNTC。旧路线的显存数据仅适用于原实验。

**2M-A · 原生 4K 神经材质**　[启动漫游](LatentTex-4K.cmd) · [交互对照](outputs/runs/bistro/native4k/scene/index.html) · [实验记录](research/2m/README.md)。六槽测试中进程显存节省 104.875 MiB，平均 PSNR 损失 0.759 dB，未达到画质目标。

**2L Film · 日夜街景**　[打开同步对照页](outputs/runs/bistro/film_v2/index.html)，按 4 看日间桌椅，按 3 看门厅反例。双击 [LatentTex-Film.cmd](LatentTex-Film.cmd) 自由探索。查看[六镜头测量与显存口径](research/2l_film/README.md)。

**2L · Bistro 街角咖啡馆**　双击 [LatentTex-Bistro.cmd](LatentTex-Bistro.cmd) 自由漫游。WASD 移动，右键拖动转向，数字键 1–6 切换机位。在[街景对照页](outputs/runs/bistro/street.html)拖动分界线，或查看[新材质测试](outputs/runs/bistro/materials.html)和[实验记录、来源与复跑步骤](research/2l/README.md)。

**2K · 按显存预算挑选解码方案**　双击 [LatentTex-2K.cmd](LatentTex-2K.cmd) 试用 36 套实时材质墙，切换显存预算与神经解码数量上限。打开[逐材质交互对照](outputs/runs/budget36/index.html)同步放大原材质、纯 BC 和混合重建。查看[研究记录与自定义预算](research/2k/README.md)。

**2J · 纹理布局与显存**　[打开 36 套材质的交互报告](outputs/runs/layout36/index.html)，比较分组前后的显存和绘制耗时，查看按本机分配成本改选尺寸的画质损失。[研究记录与复跑步骤](research/2j/README.md) 包含原始数据和结论边界。

**2I · 离线材质选型**　[打开 12 套新材质的交互对照](outputs/runs/views12_clean/index.html)，查看单张与八张预览的选择差异。[研究报告](research/2i/README.md) 记录了未见视图的画质、部署开销、实验异常和复跑方法。

**36 套材质对照**　打开[离线交互报告](outputs/runs/allocation36/index.html)，逐套比较优化 BC、全神经 Auto 与混合解码。查看 [2H 研究记录](research/2h/README.md) 中的强基线、GPU 计时、Windows 进程显存和复跑步骤。

**12 套独立验证**　双击 [LatentTex-12.cmd](LatentTex-12.cmd) 切换 Auto 预览选型和 PreFit 源图选型，或打开[离线同步对照](outputs/runs/holdout12/results/index.html)。[2G 报告](research/2g/README.md) 包含单套 PBR 编码、解压和实测时间。[项目交接](PROJECT_HANDOFF.md) 汇总当前状态与研究约定。

**24 套材质对照**　双击 [LatentTex-24.cmd](LatentTex-24.cmd) 试用 256² 自动选型，或查看[离线同步放大对照](outputs/runs/cohort24/results/index.html)。[2F 复测报告](research/2f/README.md) 收录实验条件、原始测量与复跑步骤。默认 1K 入口保留原四套。

[2E · GPU 解码性能与 BC1 研究](DECODER.md) 纳入 Intel HPG 2025 论文、公开 SDK 与本项目的验证方案。

默认 Viewer 已启用 4 位向量化解码。双击 [LatentTex-BC1.cmd](LatentTex-BC1.cmd) 进入 256² 实验，切换 BC1 features、QAT 4-bit 和 BCn 128。训练和评分步骤见 [2E 实验记录](DECODER.md)。

**实时演示**　双击 [LatentTex.cmd](LatentTex.cmd) 或在根目录运行 `.\.venv\Scripts\python.exe -m viewer`。本机已有 1K 材质包。查看 [Viewer 使用说明与 4 位量化训练报告](VIEWER.md)，包含对照结果、操作方法与复跑步骤。

[2C · 通道分配与贴图错位实验](PBR_2C.md) 对比了两种独立法线预算与联合解码，包含两组空间偏移和 3、6、12 通道的率失真结果。

第二阶段已开始研究按 UV 解码的神经材质。查看 [第二阶段计划与复现步骤](PHASE2.md) 和 [首轮等预算实验](PBR_STUDY.md)。下文保留第一阶段的 RGB 卷积自编码器说明。

新增 [真实照片与纹理实验](RGB_STUDY.md)，比较 5 种潜在通道数、4 种真实位打包精度和旧版 NPZ。已生成结果的本机可直接查看 [交互报告](outputs/runs/rgb_sweep/report.html)。

第一阶段把 256×256 图片编码到空间特征网格，量化并写盘，再用独立 Decoder 重建。从 [第一阶段实测记录](PHASE1.md) 查看质量、实际文件大小和限制。

## 本机环境

在项目根目录用 PowerShell 运行。Windows x64，uv 管理 CPython 3.11.15。PyTorch 2.11.0+cu128、TorchVision 0.26.0+cu128、NumPy 2.4.6、Pillow 13.0.0、PyYAML 6.0.3。版本来源为 `pyproject.toml` 和 `uv.lock`，`requirements.txt` 仅列直接依赖。

```powershell
uv sync --locked --offline --link-mode copy
uv pip check --offline --python .\.venv\Scripts\python.exe
$py = ".\.venv\Scripts\python.exe"
& $py -m unittest discover -s tests -v
```

已配置的本机环境可离线运行。首次在新机器安装或删除 .venv 后缓存缺失时，使用 `uv sync --locked --link-mode copy` 允许下载。锁文件使用本机配置的清华 PyPI 镜像和 PyTorch cu128 官方索引。无需激活 Conda。不要把其他项目的 .venv 加入 PYTHONPATH。

## 先观察现有结果

本机的 `outputs/runs/fp32-single` 和 `outputs/runs/fp32-multi` 已包含实验结果。每次训练使用新目录以保护已有权重。评估会刷新指定运行目录里的对比图和指标。以下示例使用新的目录名，重复运行时换名。

```powershell
$py = ".\.venv\Scripts\python.exe"
$single = "outputs/runs/try-single"
$multi = "outputs/runs/try-multi"
& $py scripts/train.py --run-dir $single
& $py scripts/evaluate.py --run-dir $single
& $py scripts/make_samples.py
& $py scripts/train.py --config configs/multi.yaml --run-dir $multi
& $py scripts/evaluate.py --run-dir $multi
```

单图默认读取 `data/samples`，当前只放了 demo.png。多图脚本只补充缺失的样本，生成训练种子 0–7 和测试种子 100–103。评估使用训练时保存的配置，留出集和训练集若有预处理后像素完全相同的图片，评估会报错。换用自己的图片时，复制 `configs/multi.yaml`，分别指定 `data_dir`、`test_dir` 和新的 `run_dir`。调整超参数应另设验证集。

## 独立压缩和解码

下面使用上面训练的多图模型。解码时只需要匹配的 decoder.pt 和 latent.npz，原图仅用于质量评价。输出为预处理分辨率。不同训练轮次的 Decoder 即使形状相同也不能混用。

```powershell
& $py scripts/compress.py --checkpoint "$multi/autoencoder.pt" --input data/processed/demo/test/pattern_100.png --output "$multi/example.npz"
& $py scripts/decompress.py --checkpoint "$multi/decoder.pt" --latent "$multi/example.npz" --output "$multi/example.png"
& $py scripts/inspect_latent.py "$multi/example.npz"
```

## 如何读代码

| 文件 | 实验步骤和检查方法 |
|---|---|
| src/dataset.py | 图片转换为 RGB，Lanczos 缩放为正方形，像素除以 255。检查单张张量形状为 3×H×W。非正方形会拉伸，透明度不保留。 |
| models/autoencoder.py | 4 层 4×4 步幅 2 卷积，通道 3→32→64→96→64。末层保留正负值。Decoder 使用反向通道序列的转置卷积和 Sigmoid，恢复到 [0,1]。 |
| scripts/train.py | Adam 通过反向传播降低像素 MSE。观察 loss.png 和训练集外的质量。可改学习率、轮数、批大小和 latent_channels，边长需为 16 的倍数。CUDA 关闭 TF32，启用确定性 cuDNN 卷积。 |
| src/utils.py、src/codec.py | 对每张图设 s=max(max(abs(z))/127, 1e-8)，保存 round(z/s) 的 int8 与 FP32 的 s，读回后乘 s。NPZ 内含形状和类型并使用 DEFLATE。量化误差约束为半个步长加浮点误差。 |
| scripts/inspect_latent.py | 展示 int8 空间标准差最大的 8 个通道。每格对应 16×16 网格中的一个位置。色标统一为 −127 到 127，蓝负、白零、红正。 |
| src/metrics.py、scripts/evaluate.py | 对比连续重建、磁盘 int8 解码、输出 PNG 回读和 JPEG。每张结果在 sample_NNN 下，汇总在 metrics.json。 |

观察输入区域在多个特征通道中的响应。网络通过共享卷积核学习能降低 MSE 的空间模式，每个通道不一定对应某种可命名的物体或颜色。训练没有直接优化实际字节数。
