# 2K · 在同一显存上限下分配传统与神经材质

双击 [LatentTex-2K.cmd](../../LatentTex-2K.cmd) 打开实时材质墙。也可打开[交互报告](../../outputs/runs/budget36/index.html)，默认展示收益最大的 rusty_metal，点「退步最大」查看反例。报告使用本机同目录 test 下的 PNG。

**主实验达到预设条件。** 在这 36 套材质上，2 MiB 稳态预算、最多 9 套神经解码的方案相对同预算纯 BC 提高 0.745 dB，材质配对 95% 区间 [+0.302, +1.283] dB。绘制中位数 0.1664 ms，低于预设的 0.20 ms。代价为相对纯 BC 多用 0.0904 ms 和 74,796 B 文件空间。两者显存相差 6.5 KiB。

## 从结果看取舍

[预设协议与文献](PROTOCOL.md) · [全部结果](measurements/summary.csv) · [配对差异](measurements/paired.csv) · [逐材质画质](measurements/assets.csv) · [分配清单](measurements/plans/mix_2048_v0/plan.json)

| 2 MiB 方案 | 神经套数 | 稳态 KiB | 文件 B | PSNR ↑ | SSIM ↑ | FLIP ↓ | GPU 中位 / P95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| 纯 BC 分配 | 0 | 2008 | 1,618,624 | 37.318 | 0.9136 | 0.05901 | 0.0760 / 0.0778 |
| 限 9 混合 | 9 | 2014.5 | 1,693,420 | 38.063 | 0.9239 | 0.05672 | 0.1664 / 0.1874 |
| 数量不限 | 23 | 1993 | 1,798,726 | 38.418 | 0.9322 | 0.05722 | 0.3031 / 0.3514 |
| 单预览限 9 | 9 | 2014.5 | 1,732,972 | 38.062 | 0.9266 | 0.05585 | 0.1673 / 0.2190 |

- 8 套 QAT4、1 套 BCF 和 27 套传统贴图用于主方案。9 套神经材质均提升，包括 rusty_metal 的 +7.305 dB、wood_planks 的 +4.031 dB。排除收益最大的一套，余下平均 +0.557 dB，此项为事后诊断。两套仍为 BC 的材质也更换了尺寸，rocky_terrain_02 提升 0.763 dB，rusty_metal_02 下降 0.139 dB。其他 25 套不变。
- 取消数量限制多得 0.355 dB，但中位耗时再增 0.1367 ms，FLIP 略差。单预览减四预览的 PSNR 为 −0.00028 dB，区间 [−0.267, +0.256]，单预览 SSIM 和 FLIP 略优，不能断言增加预览更好。
- 1.75 和 2.25 MiB 下限 9 相对纯 BC 分别为 +0.695、+0.715 dB。最紧预算下最差一套下降 1.018 dB。优化平均值仍可能伤害个别材质。
- 旧方案在同一轮重新绘制。2H 全神经 Auto 为 1869.5 KiB、37.762 dB、0.4285 ms，SSIM 0.9273 高于主方案。统一 BC128 为 1752 KiB、35.386 dB。2J 改选为 2264 KiB、37.647 dB，超过主预算，其 FLIP 0.05481 优于限 9。主对照为使用同一优化器的纯 BC。

## 实现与测量边界

1. [候选生成](../../viewer/budget.py) 复用种子 43 的压缩包，按颜色、法线 XY 和 ARM 组合 BC7、BC5、BC7。每套 70 个基础组合，加入 2H、2J 的两种选型并去重，再加入 QAT4 和 BCF。总计 2,651 项、10,604 次[预览](measurements/preview.csv)，本机约 173 秒，包含 BC 编码、文件操作和渲染，未计过去的神经训练。
2. [分组背包](../../src/budget.py) 为每个材质保留不同 KiB、神经数量下最高的预览总分，再回溯出组合。在同一计算类别中，更贵且得分不高的候选可以安全排除。主分配耗时约 14 ms，仅计求解。成本来自 2J 实测尺寸表与 2H 同类墙平均值，QAT4 取 51 KiB，BCF 取 58 KiB。精确最优仅限离散估计成本和预览目标。没有穷举全部尺寸、使用率或所有传统编码器。
3. [离线打包](../../viewer/plan_budget.py) 只复制选中的文件并生成清单。表内文件计入模型权重和已有头。主预算三组清单按表顺序额外占 1,229、1,177、1,091 B。GPU 有效载荷分别为 1,620,208、1,693,992、1,798,568 B，含命令和句柄表等。[两轮独立进程测量](measurements/memory.csv) 完全相同，无需超额重算。预算指同一进程共享着色程序后，重复加载 36 套的平均本地显存增量 (33−1)/32。三组首次增量均为 4,272 KiB，2 MiB 不适用于首次加载或进程总量。
4. [部署检查](../../viewer/eval_budget.py) 将同格式材质分批绘制，着色器按需采样解码。计时在 RTX 4060 Laptop、驱动 621.01、OpenGL 4.5 下进行。13 方案共 468 格与独立绘制逐像素一致。[60 轮 GPU 查询](measurements/test/gpu.csv) 只测 1080p 满屏 6×6 墙，不含界面、上传和选型。演示显示预先测得的基准，点击放大不会改变选型。
5. [测试条件](../../configs/budget_views.yaml) 每材质八个 512² 视图。相同材质与相同包复用一份结果，共 [1,568 份测量](measurements/test/views.csv)。逐视图前景评分后对每材质等权平均，以材质为单位配对重采样 10,000 次，种子 2026。区间描述固定方案在此样本上的差异，各材质共享预算，未重新求解重采样后的分配。没有独立新材质验证，未测试 MipMap、复杂场景可见率和其他驱动。

## 使用与复跑

预设演示可选预算、策略、光照和贴图通道，点击材质放大，再点返回。自定义例子从本机预览缓存构建一个独立目录。最多用 6 套神经解码，本机两轮均为 1,868 KiB，未对该例外加画质测试。选择新目录避免覆盖。自定义计划不会更改冻结的研究数据。

~~~powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m viewer.custom_budget --kib 1920 --limit 6 --out outputs/runs/my1920
& $py -m viewer.budget_demo --out outputs/runs/my1920
~~~

研究版本 452c511 固定协议，134347d 实现候选生成，9c01523 固定求解器，dab3cac 在测试前提交全部选择。预览开始时为 134347d，结束时记录到 9c01523，期间只添加独立的求解与测试文件。原始 attempts.csv 的成功行也包含复核值，后续版本把复核值只保留在 plans.csv。只复算统计不需要模型。图像浏览需原始 test 子目录。

~~~powershell
& $py -m scripts.report_budget --input research/2k/measurements --out outputs/runs/replay2k
& $py -m unittest discover -s tests -q
~~~

完整复跑需要 Windows、DXGI、支持 bindless 的 OpenGL 4.5、项目虚拟环境、2F/2G 原图与模型、2H 和 2J 原目录。先核对驱动及 2J 标定的适用性。各阶段只向新目录写入。跨机器时要重新标定，不能直接承诺达到本机显存上限。

~~~powershell
$d = 'outputs/runs/recheck2k'
& $py -m viewer.budget --out $d
& $py -m viewer.plan_budget --out $d
& $py -m viewer.eval_budget --out $d
& $py -m scripts.report_budget --input $d
& $py -m viewer.budget_demo --out $d --smoke
~~~
