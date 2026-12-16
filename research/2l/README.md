# 2L · Bistro 街角咖啡馆

双击 [LatentTex-Bistro.cmd](../../LatentTex-Bistro.cmd) 进入实时场景。[街景对照](../../outputs/runs/bistro/street.html) 可拖动分界线、切换六个机位和八倍误差图。[材质对照](../../outputs/runs/bistro/materials.html) 复用 2K 的统计口径，包含其他预算、最差案例和逐材质放大。网页需要同目录的 scene、test 图片，演示和资产保存在本机。

## 如何看

- WASD 平移，按住鼠标右键拖动转向，Q/E 降升，Shift 加速，1–6 切换机位。R 复位，H 隐藏或恢复界面，Esc 退出。使用自由相机，可穿过墙面和物件。街角以外的远景和室内只做布景。
- 默认限 9 混合。在第二个下拉框选 BC | Selected 或 Reference | Selected，拖动 Split 进行同步比较。Error 显示各通道绝对误差乘八，Neural coverage 标出神经解码区域。按 3 看桌边，按 4 看收益最低的店门。画面过亮或偏暗可以调曝光。
- 界面中的 KiB 是离线测得的单组稳态显存。Draw GPU 是偶尔采集的当前窗口绘制时间，分屏时可能绘制两次。正式计时使用独立基准程序。切换方案只装入指定组合的部署包，原材质和比较组按需加载。

## 主检验通过

[预设协议](PROTOCOL.md) 于 a0ae993 冻结。36 套来自同一街区的新材质使用 2K 固定求解器。每套重新训练 QAT4 和 BCF，FP32、种子 43、各 1,000 步。两者训练循环分别约 14.54、17.79 秒，PyTorch 峰值 378.50、361.56 MiB。fbd85b1 复用 2K 的四视图选择与八视图评估，实际共 2,643 个候选。626ba75 在验证前保存了全部 13 份选择和[场景机位](CAMERAS.md)。

| 2 MiB 上限 | 神经数 | 稳态 KiB | 文件 B | 平均 PSNR | SSIM ↑ | FLIP ↓ | 材质墙中位 ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| 优化 BC | 0 | 2,008 | 1,636,672 | 36.704 | 0.92677 | 0.05504 | 0.0760 |
| 限 9 | 9 | 1,996 | 1,686,549 | 37.298 | 0.93315 | 0.05382 | 0.1633 |
| 不限 | 24 | 2,003.5 | 1,744,034 | 37.651 | 0.93806 | 0.05375 | 0.3081 |

相对同预算纯 BC，限 9 的平均 PSNR 提升 **0.593 dB**，10,000 次材质配对重采样的 95% 区间为 [+0.268, +0.973] dB。12 套改善、24 套持平，按材质平均没有下降。最明显的是菜单牌 bistro_097，提升 3.760 dB。限 9 的 1080p 材质墙用时低于 0.20 ms，两轮显存均合格。468 格独立绘制核对全部逐像素相同。主组文件多 49,877 B，含权重和已有头，三组另需 1,102、1,043、948 B 的选型清单。

[全部指标](measurements/summary.csv) · [配对分析](measurements/paired.csv) · [原始视图](measurements/test/views.csv) · [部署检查](measurements/test/check.csv) · [显存](measurements/memory.csv)

1.75 MiB 限 9 组最差一套下降 2.107 dB。单张预览相对四张平均低 0.089 dB，区间跨零且单张的 SSIM 与 FLIP 更好。单个材质的感知收益不能由平均 PSNR 保证。

## 真实网格中的探索性结果

[实现版本 3e1b01c](../../viewer/bench_street.py) 使用 RTX 4060 Laptop、621.01、OpenGL 4.5、1920×1080。保持几何、光照、背景、投影、曝光和相机一致。36 套材质在六个机位合计全部出现，平均覆盖 63.0% 屏幕。画质按六机位等权平均，GPU 时间统计 6 × 30 轮随机交错绘制，含天空、背景和材质，不含界面、读回和预计算静态阴影。

| 部署 | 全帧 PSNR | 测试材质像素 PSNR | 神经像素占全屏 | 绘制中位 / P95 ms |
|---|---:|---:|---:|---:|
| 优化 BC | 35.246 | 33.177 | 0% | 1.356 / 1.696 |
| 限 9 | 36.762 | 34.692 | 22.6% | 1.496 / 1.860 |
| 不限 | 36.696 | 34.626 | 46.8% | 1.678 / 1.932 |

限 9 相比纯 BC 在五个机位提高，桌边 +2.643 dB，店门 −0.015 dB。平均 **+1.516 dB**，中位时间增加 0.140 ms。放开数量上限后材质平均更好，但街景平均略低。可见面积可能影响排序，该数据不足以确定原因。未用场景得分修改分配。

[六机位原始结果](measurements/scene/scores.csv) · [覆盖面积](measurements/scene/coverage.csv) · [GPU 样本](measurements/scene/gpu.csv) · [环境与资源](measurements/scene/run.json)

- Alpha 存储可见测试材质 ID。18 对图像逐帧从 PNG 复算全帧分数和误差图。限 9 与参考帧六图合计 4 个像素的 ID 不同，不限组为 13 个，最大单帧 4 个。不同分批的深度相同面可能更换先后顺序。保留全部像素，局部指标统一按参考帧掩码计。
- 2 MiB 只限制 36 套材质按 (33 组 − 1 组)/32 测得的 DXGI 增量，主组首次增加 4,272 KiB。实际街景有 202 个材质槽和 2,805,126 个三角形。共享网格、固定背景、4096² 阴影与离屏目标等合计实测增加 304.56 MiB，同时装入参考和三组部署后相对初始增加 337.92 MiB。交互程序的窗口尺寸与分屏会改变开销。
- [原始资产与署名](CREDITS.md)。使用已压缩的 DDS，转换为 256² PBR 后作为参考。固定背景简化为颜色、遮罩、发光和近似玻璃。测试材质只用 LOD0，移动时可能出现远处闪烁。结论只覆盖这一个场景和驱动。相同来源的材质存在相关性，区间不能解释为跨场景泛化。

## 复现

在项目根目录运行，使用新输出目录。统计复算不需要 GPU 训练或模型。原图和部署文件未入 Git。可将原运行的 scene、test 子目录与重新生成的页面放在一起。

~~~powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m unittest discover -s tests -q
& $py -m scripts.report_street --input research/2l/measurements --out outputs/runs/replay2l
& $py -m viewer.bistro --smoke
~~~

完整复跑需 Windows、支持 bindless 的 OpenGL 4.5、CUDA 和现有项目依赖。前两步下载并缓存 glTF、网格和贴图。原运行的 [sources.json](measurements/sources.json) 与 [extra_sources.json](measurements/extra_sources.json) 共同记录分批获取的资源哈希。后续一次性获取时要按两份清单的并集核对。所有运行公用同一份 256² 输入 PNG，内容不同会阻止覆盖。

~~~powershell
$d = 'outputs/runs/recheck2l'
& $py -m scripts.bistro_data
& $py -m scripts.bistro_data --extra
& $py -m scripts.bistro_fit --out $d
& $py -m scripts.bistro_mesh --out $d
& $py -m viewer.bistro_transfer preview --out $d
& $py -m viewer.plan_budget --out $d
& $py -m viewer.bistro_transfer test --out $d
& $py -m viewer.bench_street --out $d
& $py -m scripts.report_street --input $d
& $py -m viewer.bistro --out $d
~~~
