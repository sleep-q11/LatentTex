# LatentTex 历史项目

这里保留旧方案的实现、当时的判断、原始测量、数据来源和启动器。历史文档中的计划与交接说明只对应当时的项目。当前工作以[主目录](../README.md)为准。

| 归档内容 | 入口 |
|---|---|
| 原始索引和最后交接 | [旧 README](legacy/README.md) · [旧交接](legacy/PROJECT_HANDOFF.md) |
| RGB、自研 PBR 编解码和量化 | [第一阶段](legacy/PHASE1.md) · [第二阶段](legacy/PHASE2.md) · [解码器](legacy/DECODER.md) |
| 材质选型、资源预算和街景 | [实验目录](legacy/research/) · [Bistro 资源归属](legacy/research/2l/CREDITS.md) |
| 官方 SDK 静态加权和演示 | [2N](legacy/research/2n/README.md) · [Studio](legacy/STUDIO.md) · [Studio 启动器](legacy/LatentTex-Studio.cmd) |
| 本机数据、模型和结果 | [数据](legacy/data/processed/) · [权重](legacy/checkpoints/) · [运行结果](legacy/outputs/runs/) |
| 已被替代的动态试验 | 本机 `superseded/` 下保留烘焙探针、未完成的 v1 和插值修复前的无效评分，均不作为基线 |

## 复现旧项目

在 `archive/legacy/` 下运行原有命令。此目录保留了旧项目内部的相对路径。双击其中的 `LatentTex*.cmd` 可启动旧演示。启动器使用主目录的 Python 环境，旧版编码脚本在归档内找不到 SDK 时回退到主目录的 SDK。旧文档中的绝对路径和旧日志保留原值。

```powershell
Push-Location archive/legacy
try {
    & ..\..\.venv\Scripts\python.exe -m unittest discover -s tests -q
    & ..\..\.venv\Scripts\python.exe -m scripts.report_ntc research/2n/measurements
} finally {
    Pop-Location
}
```

[迁移清单](manifest.json) 记录原路径、归档位置、文件数和字节数。`index` 是对每个迁移项按相对路径排序后的“相对路径|字节数”逐行求 SHA-256，用于核对目录结构和大小，不是文件内容校验。启动器和 SDK 路径适配前的字节数单列。共享的环境清单、空包入口与评价模块另有副本。大型本地资产继续按原规则排除在 Git 外，归档与主项目位于同一磁盘。

主目录的 `.ignore` 将这里排除在默认 ripgrep 搜索之外。查历史时可用 `rg --no-ignore -g '*.md' '关键词' archive/legacy`。
