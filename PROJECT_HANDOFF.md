# LatentTex 交接 · 2026-12-15

目标是把神经材质压缩做成能演示、能验证、最终可用于创作的小工具。希望在低显存预算下提高画面质量，同时控制实时采样开销。当前先做独立 Viewer，Blender 集成留到验证之后。

## 接手入口

1. 先运行 `git status -sb`、`git log -5 --oneline`，核查 `nvidia-smi` 和本地 .venv。最近实测 Windows、RTX 4060 Laptop 8 GB、621.01、Python 3.11、PyTorch 2.11.0+cu128。使用 uv 项目环境和 uv.lock，不修改系统或其他项目。工作区有忽略文件，复跑另选新输出目录。
2. [README](README.md) 汇总入口。[第一阶段](PHASE1.md) 与 [RGB 实验](RGB_STUDY.md) 研究通用编码器。[第二阶段](PHASE2.md) 针对单个 PBR 材质优化特征网格和小型 MLP。两者评测口径不同。
3. [GPU 研究](DECODER.md) 记录 2E 的 GLSL 优化、BC1 特征、Intel 论文与相关路线。采用公开资料和自有实现，未接入 Cooperative Vectors。2E 的单材质热缓存计时不能代表整个场景。[2F](research/2f/README.md) 是 24 套开发集。[2G](research/2g/README.md) 用另外 12 套验证选择策略，共 36 套 PBR。模型、贴图和交互页在 data/processed 与 outputs/runs，未入 Git。Git 存测量和复跑方法。
4. Windows 入口 [1K 四套](LatentTex.cmd)、[24 套开发集](LatentTex-24.cmd)、[12 套独立验证](LatentTex-12.cmd)。最新入口比较 Auto 和 PreFit。试用单套编码与解压请看 [2G 操作步骤](research/2g/README.md)。本机样例位于 [one_brick](outputs/runs/one_brick/decoded)。回归命令为 `.\.venv\Scripts\python.exe -m unittest discover -s tests -q`。

## 最近的证据

- 7b56e59 在验证前冻结 2G 源图预测与协议。89cd7eb 加入真实单候选编码。Auto 从两个候选的预览选，仍是默认。PreFit 单次拟合相对两种串行编码合计省 49.3%，但与 Auto 相比平面平均低 0.22 dB，未满足预设的质量条件。不要将结果推广到实时解码、其他分辨率或所有材质。
- 2G 的 12 套已经用于验证。若据此修改选择器，下一轮需保留新验证数据。不要将同一材质的视角、种子或切块视为独立资产。
- 推荐下一步先查文献并固定传统基线预算，检验为颜色、法线和 ARM 分别分配分辨率的 BC7/5/7 能否缩小差距，同时测真实 GPU 采样耗时和实际文件字节。随后再决定是否扩展到 MipMap。尚未实现这两项。

## 协作约定

文献优先，明确工程实现、复现或探索。先列假设和强基线，再控制样本、预算、种子及测量口径，保存负面结果、版本和原始数据。大更新本地 Git 提交，不推送。新依赖先说明，大数据集下载先确认。保留原文件，避免覆盖已有结果。
