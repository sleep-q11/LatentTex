# LatentTex 交接 · 2026-12-16

目标是把神经材质压缩做成能演示、能验证、最终可用于创作的小工具。希望在低显存预算下提高画面质量，同时控制实时采样开销。当前先做独立 Viewer，Blender 集成留到验证之后。

## 接手入口

最新为 [2L · Bistro 街角咖啡馆](research/2l/README.md)。[启动漫游](LatentTex-Bistro.cmd)，或看[六机位对照](outputs/runs/bistro/street.html)和[36 套新材质对照](outputs/runs/bistro/materials.html)。共 58 项测试。请保留 outputs/runs/bistro、data/processed/bistro 和 data/processed/pbr/bistro_*。复算统计使用 scripts.report_street。以 2L 报告为准。

上一阶段 [2K · 显存预算下的混合解码](research/2k/README.md) 可启动 [LatentTex-2K.cmd](LatentTex-2K.cmd) 或打开[逐材质交互对照](outputs/runs/budget36/index.html)，需同目录 test。2K 复用 2H 的 36 套。自定义演示可用项目 Python 运行 `-m viewer.budget_demo --out outputs/runs/custom1920`。此前的 [2J 单文件报告](outputs/runs/layout36/index.html)、[2I 的 12 套验证](outputs/runs/views12_clean/index.html)和 [2H 交互页](outputs/runs/allocation36/index.html)仍可用。

1. 先运行 `git status -sb`、`git log -5 --oneline`，核查 `nvidia-smi` 和本地 .venv。最近实测 Windows、RTX 4060 Laptop 8 GB、621.01、Python 3.11、PyTorch 2.11.0+cu128。使用 uv 项目环境和 uv.lock，不修改系统或其他项目。工作区有忽略文件，复跑另选新输出目录。
2. [README](README.md) 汇总入口。[第一阶段](PHASE1.md) 与 [RGB 实验](RGB_STUDY.md) 研究通用编码器。[第二阶段](PHASE2.md) 针对单个 PBR 材质优化特征网格和小型 MLP。两者评测口径不同。
3. [GPU 研究](DECODER.md) 记录 2E 的 GLSL 优化、BC1 特征、Intel 论文与相关路线。采用公开资料和自有实现，未接入 Cooperative Vectors。2E 的单材质热缓存计时不能代表整个场景。[2F](research/2f/README.md) 是 24 套开发集。[2G](research/2g/README.md) 用另外 12 套验证选择策略，共 36 套 PBR。模型、贴图和交互页在 data/processed 与 outputs/runs，未入 Git。Git 存测量和复跑方法。
4. Windows 入口 [1K 四套](LatentTex.cmd)、[24 套开发集](LatentTex-24.cmd)、[12 套独立验证](LatentTex-12.cmd)。12 套入口比较 Auto 和 PreFit。试用单套编码与解压请看 [2G 操作步骤](research/2g/README.md)。本机样例位于 [one_brick](outputs/runs/one_brick/decoded)。回归命令为 `.\.venv\Scripts\python.exe -m unittest discover -s tests -q`。

## 最近的证据

- 2L 用 a0ae993 固定迁移协议，626ba75 冻结选型与机位。限 9 相对纯 BC 在新材质上 +0.593 dB，六机位街景平均 +1.516 dB，店门略降，场景绘制时间增加 0.140 ms。36 套均已看过。下一步可先查文献，再比较可见面积加权与等权选择，冻结新路线，避免复用六个机位做无偏验证。尚未验证神经 MipMap。

- 2K 在 452c511 预注册，dab3cac 冻结 13 个选型结果。2 MiB 稳态增量下限 9 混合比同预算优化 BC 高 0.745 dB，1080p 用时 0.1664 对 0.0760 ms。主实验通过，单次首次加载为 4272 KiB。多预览没有明显优势。下一轮可冻结同一方法，优先用新材质检验收益，保留强 BC 对照与较差个例。不要把这批材料再当独立验证集。

- 7b56e59 在验证前冻结 2G 源图预测与协议。89cd7eb 加入真实单候选编码。Auto 从两个候选的预览选，仍是默认。PreFit 单次拟合相对两种串行编码合计省 49.3%，但与 Auto 相比平面平均低 0.22 dB，未满足预设的质量条件。不要将结果推广到实时解码、其他分辨率或所有材质。
- 2G 的 12 套已经用于验证。若据此修改选择器，下一轮需保留新验证数据。不要将同一材质的视角、种子或切块视为独立资产。
- 2H 已完成传统分辨率分配、多材质 GPU 计时和 DXGI 显存测量。主方案 072fc1b，传统枚举 3577a0d，多材质 cf3604b，混合探索 77ecba3。优化 BC 将 Auto 平面领先幅度缩小到 0.014 dB。混合只给 3/36 套启用神经解码，1080p 材质绘制比 Auto 快，但球面质量下降。两个假设都未全面成立。
- 2I 在 30b7454 冻结选择后测试。单张和八张命中 9/12、10/12，平均损失差 0.028 dB，区间跨零，未改默认。只使用 views12_clean 的有效结果，旧 views12 的传统搜索因灯光参数异常作废。选型应离线执行，运行时按既定格式解码。当前 48 套都已看过，新的选择策略需要新验证集。
- 2J 在 468ba56 固定协议，1eba088 验证同尺寸纹理分组。优化 BC 与 Auto 显存差距缩小 31.20%，主要由 Auto 增大造成，保留独立布局。33cbb0a 按本机显存成本离线改选 BC 尺寸，节省 7.82%，最坏视图损失 1.96 dB。后续建议先对照多视图约束能否降低最差损失，再评估加入 MipMap 后的收益。新策略需另做独立验证。

## 协作约定

文献优先，明确工程实现、复现或探索。先列假设和强基线，再控制样本、预算、种子及测量口径，保存负面结果、版本和原始数据。大更新本地 Git 提交，不推送。新依赖先说明，大数据集下载先确认。保留原文件，避免覆盖已有结果。
