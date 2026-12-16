# 2J · 纹理布局与离线尺寸选择

[本机交互报告](../../outputs/runs/layout36/index.html)可切换分辨率、比较尺寸台阶，并按最差视图损失排序。结论适用于 RTX 4060 Laptop、NVIDIA 621.01、OpenGL 4.5 和本次 LOD0 材质墙。保留默认独立纹理布局。

## 固定内容的工程对照

[预设方案与资料](PROTOCOL.md) 于 468ba56 固定，运行版本 1eba088。复用 [2H](../2h/README.md) 已编码的 36 套 256² 材质，种子 43。将同格式、同边长的纹理放入数组，材质表保存层号。没有重新训练。576 组画面核对的最大 RGB 误差均为零。

| 独立 → 数组 | 对象数 | 每组显存增量 MiB | 1080p 绘制中位数 ms |
|---|---:|---:|---:|
| 优化 BC | 108 → 29 | 2.3984 → 2.3940 | 0.0771 → 0.0881 |
| 全神经 Auto | 51 → 2 | 1.8257 → 2.0000 | 0.4490 → 0.4543 |
| 混合 | 102 → 29 | 2.3359 → 2.3315 | 0.1096 → 0.1197 |
| 统一 128 BC | 108 → 2 | 1.7109 → 1.7500 | 0.0771 → 0.0882 |

优化 BC 与 Auto 的差距从 0.5728 降到 0.3940 MiB，缩小 **31.20%**，未达到预设的 50%。主要变化来自 Auto 多占 0.1743 MiB。优化 BC 只省 4.5 KiB。统一 128 BC 的显存更低，但其画质与优化 BC 不同。此处只在同一行内保证像素一致。

[分配明细](measurements/allocation.csv) 区分磁盘、GPU 有效字节、首次增量和两轮重复加载。独立布局下优化 BC 和 Auto 的有效字节分别是 1,802,544 与 1,802,520 B，数组额外计入 864 与 408 B。DXGI 进程本地显存增量按第 33 组减第 1 组再除以 32，两轮结果一致。分配包含驱动开销，推不出具体硬件机制。首次加载也不同，如独立优化 BC 为 6.172 MiB。[计时](measurements/timing.csv) 为预热后每分辨率 60 轮交错 GPU 查询，包含 P95 和同轮差值，范围仅限材质墙绘制。

## 事后探索

[尺寸复核](SIZES.md) 使用合成 BC7 图。边长从 128 变为 136 时，块数据从 16 增至 18.06 KiB，单张平均分配从 18 增至 38 KiB。数组也从 16 增至 36 KiB。[全部尺寸](measurements/sizes.csv)显示另一次跳变发生在 256 到 264。由此提出[离线改选方案](CHOICE.md)，于 cd8133d 固定，33cbb0a 运行。

在相同的每套 49,152 至 50,463 B 范围内，重用 2H 的 36 × 301 份预览得分。从预览 PSNR 距最佳不超过 0.25 dB 的组合中选取本机预测分配最低者。只重新编码尺寸变化的贴图。独立纹理布局不变，运行时无需做选择。

- [23 套改选](measurements/choice.csv)。总文件从 1,800,960 降到 1,799,104 B，少约 0.10%。实测每组从 2.3984 降到 2.2109 MiB，节省 **7.82%**。另行交错比较的 1080p 中位数均为 0.079616 ms，P95 均为 0.080640 ms。
- [视图复核](measurements/quality.csv) 将首张预览排除在统计外。其他三种平面光照平均损失 0.176 dB，四种球面条件平均损失 0.203 dB。达到平均节省至少 5%、两类平均损失各不超过 0.25 dB 的探索目标。
- 平面 19/108、球面 34/144 次损失超过 0.25 dB。red_bricks_02 从 168/144/32 调到 192/112/32，预览只损失 0.116 dB，最差球面损失 1.963 dB。单张预览无法保证不同光照下的画质。这里的视图来自已研究的材质，缺少独立样本验证。暂不启用自动改选。

## 复跑

在仓库根目录用项目环境执行。只复算[归档数据](measurements/)并生成独立 HTML 和三份汇总表，无需本机模型或重新跑 GPU。每次使用新的输出目录。

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m scripts.report_layout --input research/2j/measurements --out outputs/runs/replay2j
& $py -m unittest discover -s tests -q
```

完整测量依赖 Windows DXGI、支持 bindless 的 OpenGL、2H 原始数据和本机压缩包，入口会校验来源。标定与新驱动相关，复测时保留新表。

```powershell
$d = 'outputs/runs/recheck2j'
& $py -m viewer.bench_layout --out $d
& $py -m viewer.size_probe --out "$d/sizes.csv"
& $py -m viewer.size_probe --calibrate --out "$d/calibrate.csv"
& $py -m viewer.memory_choice --out $d
& $py -m scripts.report_layout --out $d
```
