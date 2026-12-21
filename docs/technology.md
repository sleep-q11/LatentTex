# 技术清单与实现归属

[实验报告](report.md) · [文献依据](references.md) · [复现指南](reproduce.md)

## 核心数据流

| 环节 | 输入 → 输出 | 采用的技术、原因和实现归属 |
|---|---|---|
| 程序材质采样 | Blender 时间轴 → 对齐贴图 | Blender 5.3.1 提供节点与烘焙。项目编写[多场景采样](../scripts/bake_weather_sand.py)与[早期生锈采样](../scripts/bake_ucl_rust.py)，固定 UV 便于逐像素建模。 |
| 实测数据读取 | tvBTF → Kd、Ks、Sigma、时间戳 | CAVE 提供拟合值。项目[读取与校正跨午夜时间](../scripts/read_weather_staf.py)，保留非均匀采样间隔。 |
| 参数统一 | 浮点反射参数或 GGX 图 → T×H×W×6 | [surfaces](../src/surfaces.py) 对 Kd 做 sRGB 编码，Ks 开方、Sigma 取对数，第六维补零。GGX 用 RGB、法线 XY、粗糙度。两者语义不同。 |
| 数据拆分 | 时间戳 → 拟合池和留出集 | 每套按索引 0、2、4… 加终点取样，留出其余时刻。采样池只参与本套材质拟合。 |
| 时空低秩表示 | 像素轨迹矩阵 HW×6T → HW×8 | [trajectory](../src/trajectory.py) 用 NumPy 分块累加中心化 Gram 矩阵、特征分解，逐通道 min-max 量化。T 为拟合时刻数。 |
| 神经纹理编码 | 两张 RGBA → material.ntc | [ntc](../src/ntc.py) 调用官方 NVIDIA RTXNTC CLI，检查版本散列，打包两张系数图。项目未自研 NTC 编码器。 |
| 解码后再拟合 | NTC 解码值 → 标准化特征 z | 用实际解码值拟合，部分吸收编码误差。离线使用 PNG 回读，Godot 的二次 BC7 误差仍需单独评估。 |
| 候选构造 | z、去静态分量的轨迹 → 144 个候选 | [adaptive.choose](../src/adaptive.py) 用 8 个坐标轴与互协方差 SVD 的 8 个左奇异向量，各取 9 个分位阈值。 |
| 非线性响应选择 | 候选 → 8 路 ReLU | 投影掉常数项与线性项，用剩余误差下降量贪心选择。最多抽 16,384 像素，种子 43。可多路激活，无逐块索引图。 |
| 时间权重求解 | 全训练像素 → 每个时间点 6×17 表 | [fit_table](../src/adaptive.py) 对完整参数做岭回归。惩罚系数为像素数乘 10⁻⁵，偏置豁免。训练累积用双精度，参数半精度，预测单精度。 |
| 连续时间求值 | 指定时刻与空间特征 → 六通道参数 | [predictor](../src/adaptive.py) 在原始时间戳间线性插值权重，直接跳转或倒放。限制在采样区间内。 |
| 引擎打包 | NPZ + NTC → NTC、curve.bin、gates.bin、清单 | [打包器](../scripts/godot_adaptive_pack.py) 重排 FP16 参数，曲线每个节点 26 个 vec4 与时间戳，保留相同空间码流。 |
| 引擎加载 | NTC → BC7 DDS、Mip、时间查找表 | [loader.gd](../engine/godot/loader.gd) 用官方工具转码并缓存。时间轴重采样到 256 列，基线 14 行、自适应 26 行。 |
| 像素着色 | UV、时间 → 反射属性 | [Godot 空间着色器](../engine/godot/material.gdshader.txt) 采样两张系数图，计算 ReLU、时间查表和点积。每帧不重新训练或调用 CLI。 |
| 场景集成 | 材质时间 → Godot PBR | [街景控制](../engine/godot/street/street.gd)分配时长，[表面着色](../engine/godot/street/surface.gdshader.txt)加入局部进度扰动、水膜、缝隙与细节。实测 TS 参数在这里近似映射。 |
| 场景装饰 | glTF → GLB 与实例批次 | [资源准备](../scripts/street_fetch.py)、[Blender 减面](../scripts/street_assets.py)、[程序化树木与散布](../engine/godot/street/nature.gd)。普通贴图、透明裁剪和风动画不进入压缩指标。 |

## 实验测量与对照

| 技术 | 目的和取舍 | 入口 |
|---|---|---|
| 多角度换光、PSNR、参数 MAE | 同一量化参考下比较光照结果和参数误差，区分 GGX 与简化 TS | [离线评分](../scripts/weather_eval.py)、[GLSL](../src/weather.glsl) |
| 相邻误差差分 RMSE | 看变化跟踪，降低静态偏差的影响。没有按真实秒数求导 | [五种表对照](../scripts/eval_time_gates.py) |
| 引擎回读、视口 GPU 中位数与 P95 | 区分离线、转码后、显示端和整场景的成本 | [平面对照](../scripts/godot_adaptive_report.py)、[街景](../scripts/street_report.py) |
| 文件散列、样本完整性、自动化回归 | 按材质、时刻、灯位、轮次检查缺失与重复，复算聚合指标 | [审计](../scripts/audit_project.py)、[单元测试](../tests/) |
| 渲染误差加权 | 用通道扰动估计敏感性，修改官方编码损失权重。仅用于早期生锈 | [rust_weights](../scripts/rust_weights.py) |
| 分块单峰时间模型 | 每 16×16 块存 4 位峰位，属于未采用的对照 | [local_time](../scripts/local_time.py) |
| 传统 BCn、五点与首尾插值 | 引擎交付基准，另有事后选择的混合配置 | [六方案](../scripts/godot_pack.py) |
| WebGL 2、离线图集 | 浏览预解码系数或预渲染结果，不能当作实时 NTC 吞吐 | [天气](../scripts/weather_demo.py)、[响应图集](../scripts/time_gallery.py) |

## 工具边界

Python 3.11、NumPy、Pillow、ModernGL 负责数据处理和离线评估。Blender 后台脚本使用其内置 Python。GPU 训练由 RTXNTC 完成，Godot 使用 GDScript、空间着色器与 Vulkan。项目锁文件也包含历史工具依赖，主解码器的参数求解使用 NumPy，无需在 Godot 内部署 PyTorch。版本以 [pyproject.toml](../pyproject.toml)、[uv.lock](../uv.lock) 和[环境说明](reproduce.md)为准。

**项目的设计工作**包括把已压缩的空间系数与时间响应结合、构造去静态分量的候选筛选目标、同码流消融、双端参数布局和实机测量。PCA、SVD、ReLU、正交最小二乘、岭回归、GGX 与 NTC 均有既有方法依据。当前证据支持这套组合在本批资产上的取舍，不能推出算法首创。
