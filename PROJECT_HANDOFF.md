# LatentTex 项目交接 · 2026-12-16

**用户已决定，后续只基于 NVIDIA RTXNTC 官方 SDK 研发。** 2N 已完成，2O 尚未开始。接手时先读本文和 [2N 实验报告](research/2n/README.md)。此前的双路线建议已撤回。[旧交接快照](PROJECT_HANDOFF_2L.md)仅供追溯。

## 研发边界

- 停止独立研发神经编解码器，包括自建网络、训练器、量化格式和自写神经推理内核。保留旧代码、数据、启动器与测量用于复现。历史文档中的“下一步”已失效。
- 官方 SDK 负责神经训练、量化、标准 `.ntc` 和推理。当前使用原版二进制。项目继续做输入处理、通道权重估计、离线预算分配、官方运行时接入、显存测量、质量评价和可视化。现有场景、相机、评价模块可以复用。
- 长期目标是在有限显存下提高可见画质，控制 GPU 时间，做出能实际使用的工具。近期以独立演示验证，Blender 插件留待验证之后。用户偏好全体材质都能使用的规则，避免逐套手调。压缩与策略选择离线完成，运行时执行既定方案。

## 第一次接手

在 Windows 项目根目录 `D:\MyInformation\ZJUT\ZJUTpower\Year3\LatentTex` 运行以下只读检查和回归测试。测试不需要重训材质。

```powershell
git status -sb
git log -5 --oneline
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader
$py = '.\.venv\Scripts\python.exe'
$cli = '.\outputs\runs\ntc_sdk\official\bin\windows-x64\ntc-cli.exe'
& $py --version
& $cli --version
Get-FileHash -LiteralPath $cli -Algorithm SHA256
& $py -m scripts.report_ntc research/2n/measurements
& $py -m unittest discover -s tests -q
```

交接时实测 RTX 4060 Laptop 8188 MiB，驱动 621.01，项目独立 uv 环境 Python 3.11.15。使用已有 `.venv` 和 [uv.lock](uv.lock)。SDK 与 Python 环境分开管理。归档复算仅需 Python 和 NumPy。完整测试在本机为 70 项。

- [官方 Windows 发行版](https://github.com/NVIDIA-RTX/RTXNTC/releases/tag/v0.10.1-beta) 为 v0.10.1-beta，LibNTC 0.10.1 HEAD-a8dca62，Tools main-8311b54。CLI SHA256 为 `cb2353fc7e14a42d27399c700915d4cb303a2396ac90fdc800a5fd2d5cbfdb49`。更换 SDK 后应重测基线。
- 本机 `outputs/runs/ntc_sdk/official/` 含 CLI、配套 DLL、ntc-renderer.exe、ntc-explorer.exe 和样例资产。已验证 CLI，尚未验证渲染样例能直接加载本项目材质。新机器按 [2N 复现说明](research/2n/README.md) 核验压缩包并解压。
- Git 保存源码、协议和原始测量。本地 SDK、材质、模型、交互页和场景主要在 `data/processed/`、`checkpoints/`、`outputs/runs/`，克隆仓库不会自动带上。保护这些目录，复跑时指定新目录。保留原有 Bistro 资源与[归属说明](research/2l/CREDITS.md)。

## 当前能跑什么

[交互对照](outputs/runs/ntc_2n_v1/index.html) 可对比参考、官方权重、固定权重、自适应和常规 BC，切换四个测试视角。橡木试跑的[标准压缩包](outputs/runs/ntc_2n_v1/custom_oak/weighted/material.ntc)为 546,940 B。页面展示预渲染图片。

| 入口 | 用途 |
|---|---|
| [单套编码](scripts/encode_ntc.py) | `python -m scripts.encode_ntc --help`。输入 RGB、OpenGL 法线、ARM，默认只训练加权版，`--compare` 同时跑官方普通权重 |
| [批量实验](scripts/ntc_fit.py) | 输入校验、GGX 有限差分、生成 Manifest、调用官方 CUDA 编码和 Vulkan 解码 |
| [离线选择](src/ntc_select.py) · [预览与测试](viewer/ntc_panel.py) | 预览按文件字节选型并封存，再独立渲染和评分 |
| [常规 BC](scripts/ntc_bc.py) · [GPU 计时](scripts/ntc_timing.py) · [长训练](scripts/ntc_long.py) | 现成传统对照、串行全量解压、三套 10 万步复核 |
| [报告](scripts/report_ntc.py) · [回归测试](tests/test_ntc.py) | 从归档复算封存决策和统计，完整本机产物可生成 HTML |

## 2N 的证据与限制

实验代码与记录依次见 `21fc493`、`cdbd6be`、`640adde`。[研究方案和文献](research/2n/PROTOCOL.md) · [原始数据](research/2n/measurements) · [输入哈希](research/2n/fresh.json)

1. 工程探索。用四个光向下的 GGX 颜色变化估计八个通道的重要性，传入官方 [lossFunctionScale](https://github.com/NVIDIA-RTX/RTXNTC/blob/main/docs/Manifest.md)。未修改 SDK，未主张首创。所有 18 套评估材质最终都选加权中档，四候选搜索未带来额外收益。
2. 六套开发，十八套独立评估，含两套原生 4K。主实验种子 43，1K / 2K / 4K 分别训练 4000 / 8000 / 16000 步。相同 30,292,648 B，平均 PSNR 从 36.692 到 37.255 dB，18/18 改善，平均 FLIP 下降 4.22%。相对统一固定权重额外增加 0.105 dB，FLIP 仅 9/18 改善。三套 10 万步复核为事后探索。
3. 两个主实验 FLIP 退步样本为 aerial_rocks_02 与 concrete_moss。AO、粗糙度和金属度的平均绝对误差上升。省空间策略少用 6.35% 文件字节，但 8 套 PSNR 退步。旧材质和机位可做回归，修改策略后应另留独立验证组。
4. **2N 尚无常驻显存收益数据。** CLI 把文件解码为图，再做 512²、LOD0 的渲染评价。4K 加权版 3.7435 ms 为官方 Vulkan CoopVec 整套解压的组内中位时间，不能换算成游戏每帧耗时。官方 NTC 文件含完整 Mip，BC 对照只计基础层块数据。
5. [2M-A](research/2m/README.md) 的 Bistro 进程显存减少 104.875 MiB，PSNR 同时下降 0.759 dB。这是历史自研结果，画质未达门槛。[4K 漫游](LatentTex-4K.cmd) 和 [Bistro 漫游](LatentTex-Bistro.cmd) 均未接入 RTXNTC，不能拿来演示 SDK 收益。

## 2O 建议起点 · 尚未实施

**首个问题**　在同一场景、相同 Mip 和可接受的 GPU 帧时间下，官方按需神经采样能否相对常规 BC 降低真实常驻显存，同时保住画质？

1. 先查[官方运行模式及样例](https://github.com/NVIDIA-RTX/RTXNTC)与固定版本资源。用现成的一套 4K `.ntc` 验证官方 Inference on Sample，记录 API、驱动、过滤方式和通道映射。先检查样例接受的场景与材质格式，需要适配时优先做官方接口的输入转换。若只跑通 Inference on Load，则单列加载和转码成本，明确最终驻留格式。
2. 先写实验协议并提交，预定画质、显存、GPU 时间门槛。保持相同输入、分辨率、Mip、机位、光照和输出，记录过滤与抗锯齿差异。对照常规 BC7 / BC5 / BC7、官方普通权重和 2N 加权，固定权重用于消融。沿用成熟 BC 工具，避免投入定制传统压缩策略。
3. 各方案分进程单独运行，记录空场景基线、稳定驻留与加载峰值、GPU 帧时间中位数与尾部、PSNR、SSIM、FLIP、法线和参数误差。包大小单列。检查是否同时保留完整解压纹理，避免分屏双份资源污染测量。先出一套可复测的原始记录，再扩到 Bistro 和独立素材。

## 协作约定

用中文沟通。先查文献和现有实现，再明确问题、假设、对照与评价指标。区分论文复现、工程实现和探索。保留负面结果、配置、种子、版本及原始测量。每个模块实际测试，大更新本地 Git 提交。未经授权不推送，不改系统或其他项目，不删除原文件。安装依赖前说明用途，下载大型数据集前先确认。
