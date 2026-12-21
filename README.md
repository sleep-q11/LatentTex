# LatentTex · 动态 PBR 材质的时空自适应压缩

将一套材质在多个时间点的反射参数压成共享空间系数与时间表。引擎输入位置和时间，重建当前材质，可以拖动、倒放、重新打光。研究重点是给定序列的压缩与还原。

**[实验报告](docs/report.md)** · [文献与借鉴关系](docs/references.md) · [技术清单](docs/technology.md) · [复现指南](docs/reproduce.md) · [历轮实验索引](research/README.md)

## 从哪里开始

- **看效果**　[启动雨后街角](engine/godot/Run-street.cmd) · [本机实机动图](outputs/runs/godot_green_v1/after-rain.webp)。按 2、L、F 观察固定光照、关闭水膜后的木椅，再拖动时间轴。A 比较完整时间响应和首尾插值。
- **看方法**　[启动八材质分屏](engine/godot/Run-adaptive.cmd) 对比同一码流的 PCA 与逐像素响应。[算法](src/adaptive.py) · [引擎解码](engine/godot/material.gdshader.txt) · [消融记录](research/time_gates/README.md)。
- **复核结果**　从项目根目录执行 `python -m scripts audit`。只读 CSV 和 JSON，无需 GPU。安装环境、取得数据和重新训练见[复现指南](docs/reproduce.md)。

## 核心结果

| 问题 | 条件 | 结果 |
|---|---|---|
| 时间共享能省多少 | [四种干燥材质](research/weather/README.md)，对比每种各存五份独立 NTC | 交付字节减少 67.12%，岩石 PSNR 下降 0.92 dB |
| 非线性表贡献多少 | [八套材质、66 个留出时刻](research/time_gates/README.md)，同原档 NTC | 平均 PSNR 增加 0.108 dB，变化 RMSE 从 7.444 降至 7.386 |
| 转码后是否有效 | [八材质 Godot 视口](research/godot_adaptive/README.md)，原档自适应相对原档 PCA | 平均 PSNR 增加 0.092 dB，1080p GPU 中位耗时增加 0.123 ms |
| 场景能否流畅播放 | [新版完整街景](research/godot_green/README.md)，RTX 4060 Laptop，1080p Forward+ | 干燥播放片段 GPU 中位耗时 4.224 ms，实测 211 FPS |

四项测量的基线不同。NTC 在载入时转为 BC7，运行时计算轻量响应和时间表。交付文件、缓存和纹理分配分开计量。

## 项目布局

| 位置 | 职责 |
|---|---|
| [docs/](docs/) | 可直接阅读的课程设计文档，统一为 Markdown |
| [src/](src/) | [材质数据](src/surfaces.py) → [轨迹 PCA](src/trajectory.py) → [RTXNTC 接口](src/ntc.py) → [响应拟合](src/adaptive.py)，另有评测渲染函数 |
| [scripts/](scripts/) | 采样、训练、评分、打包、展示脚本。[统一命令](scripts/__main__.py)保留原有模块调用方式 |
| [engine/godot/](engine/godot/) | [街景](engine/godot/street/street.tscn)、[八材质对照](engine/godot/adaptive.tscn)和[六方案基准](engine/godot/Run-weather.cmd) |
| [tests/](tests/) | 数学、打包、指标、场景报告与实验记录回归测试 |
| [research/](research/README.md) | 分轮实验协议、测量与反例。历史数据按原路径保存 |
| `data/processed/`、`outputs/runs/` | 本机数据、SDK、压缩包、缓存与演示媒体，未随 Git 分发 |
| [archive/](archive/README.md) | 更早的独立探索，与当前运行路径隔离 |

[交接记录](PROJECT_HANDOFF.md)保留开发背景。UCL 场景归属 Chen Liu 与 Tobias Ritschel，采用 CC BY 4.0。CAVE 数据限学术和研究用途。[原始来源、使用范围与第三方素材](docs/references.md)。
