# 2I · 多看七张预览，能否选到更好的压缩方案？

[本机交互对照](../../outputs/runs/views12_clean/index.html) · [实验协议和文献](PROTOCOL.md) · [原始选择](measurements/preview/choices.csv) · [汇总](measurements/summary.csv) · [配对差值](measurements/paired.csv)

**本轮没有足够证据把默认选型改为八张预览。** 在 12 套新材质上，八张比单张多命中 1 套，但平均选择损失仅少 0.028 dB。按材质配对重采样的 95% 区间为 [−0.128, +0.192] dB，跨过了零。最坏损失从 0.616 增至 0.766 dB。保留现有默认路径，后续应先验证预览场景是否代表实际用途。

## 实验如何回答问题

沿用 [2H](../2h/README.md) 的三种候选。优化 BC 为颜色 BC7、法线 XY BC5、ARM BC7 从 301 组尺寸中挑选。神经方案分别是标量四位网格 QAT4 和两张 BC1 特征图 BCF，共用相同规格的 6→18→9 解码网络。每套上限 50,463 B，按实际文件统计，包含各自的解码权重和已有头。传统候选本身仍由首张预览优化，所有选择策略面对同一组文件。

从 [12 套新材质](../../configs/views_panel.yaml) 逐套生成候选。在种子 42 下用 1、2、4、8 张嵌套预览的平均着色 PSNR 选出一个候选。选型清单先提交，再用神经种子 43、44 和另外 12 个条件验证。更换种子检验选择对重新训练的稳定性。部署演示只加载种子 43 的选中包。每种策略都在离线完成决策，运行时按格式分组绘制。

选择损失等于同一材质事后最佳候选的平均测试 PSNR 减去选中者的平均测试 PSNR，越小越好。命中指选中该最佳候选。物体内 RGB 计分，球外背景剔除。SSIM 只用完整前景窗口，LDR-FLIP 越小越好。预览及测试的光照、倾角和尺度见 [视图配置](../../configs/views.yaml)。

| 选择依据 | 命中 | 损失 dB | PSNR dB | SSIM | FLIP | 平均文件 B |
|---|---:|---:|---:|---:|---:|---:|
| 固定优化 BC | 8/12 | 0.251 | 41.900 | 0.9565 | 0.0410 | 50,032 |
| 固定 QAT4 | 2/12 | 1.785 | 40.366 | 0.9480 | 0.0520 | 50,463 |
| 固定 BCF | 2/12 | 1.913 | 40.239 | 0.9517 | 0.0546 | 49,588 |
| 原始材质属性损失最小 | 2/12 | 1.511 | 40.640 | 0.9528 | 0.0525 | 49,880 |
| 1 张 | 9/12 | 0.135 | 42.017 | 0.9578 | 0.0410 | 50,063 |
| 2 张 | 10/12 | 0.086 | 42.065 | 0.9581 | 0.0433 | 50,124 |
| 4 张 | 8/12 | 0.122 | 42.029 | 0.9589 | 0.0456 | 50,031 |
| 8 张 | 10/12 | 0.107 | 42.044 | 0.9578 | 0.0442 | 50,159 |
| 事后逐材质最佳 | 12/12 | 0 | 42.151 | 0.9587 | 0.0429 | 50,078 |

### 哪些材质改变了选择

| 材质 | 单张 → 八张 | 测试 PSNR 变化 |
|---|---|---:|
| dark_brick_wall | 优化 BC → QAT4 | +0.616 dB |
| brick_wall_005 | 优化 BC → QAT4 | +0.488 dB |
| blue_metal_plate | 优化 BC → QAT4 | −0.518 dB |
| fabric_leather_01 | 优化 BC → QAT4 | −0.251 dB |

其他 8 套未变。八张预览在球面和起伏表面分别提高 0.411、0.240 dB，倾斜平面和平面分别下降 0.496、0.043 dB。八张的 FLIP 误差也高于单张。视图选择改变了几何与光照组合，不能把差异都归因于数量。

单独用第 8 个预览条件（球面，−0.55 rad）事后得到 11/12 命中、0.043 dB 损失。两张预览在嵌套组合中损失最低。这些都是探索性结果，不能据此选定通用最优视图。[属性误差排序](measurements/ranks.csv)与测试 PSNR 排序在 36 个候选对中仅一致 14 次。同一材质的三个候选对相互关联。

### 保留 1 dB 成本门槛的结果

只有 metal_plate_02 在验证时最佳神经相对优化 BC 的优势超过 1 dB。单张门槛策略全部使用 BC，分类准确率 11/12，召回率为 0，精确率无定义。八张门槛策略只给这套材质选用 BCF，分类准确率 12/12，精确率和召回率均为 1。正例只有一个，不能推断泛化表现。这里判断的是是否值得支付神经计算成本，与上表三选一的命中率不同。

## 实际部署成本

RTX 4060 Laptop，驱动 621.01，OpenGL 4.5。12 套各重复 3 次填满 6×6 平面，每格独立分配资源。1080p 预热 1.5 秒、随机顺序 60 轮，每轮 GPU 查询绘制 4 遍。显存是独立进程 DXGI 本地用量由 1 组增至 33 组的平均每组增量，每策略测一轮。每组 36 格只对应 12 个独立资产。这里测材质绘制，不代表游戏帧率。

| 策略 | 神经材质数 | 中位 ms | P95 ms | 显存增量 MiB |
|---|---:|---:|---:|---:|
| 优化 BC | 0 | 0.075 | 0.127 | 2.52 |
| 单张 | 1 | 0.103 | 0.206 | 2.46 |
| 八张 | 5 | 0.239 | 0.362 | 2.08 |
| 单张加门槛 | 0 | 0.075 | 0.078 | 2.52 |
| 八张加门槛 | 1 | 0.103 | 0.153 | 2.46 |

八张选中更多神经材质，因此实测绘制开销增加。相同部署组合不同轮次的 P95 仍有波动。显存差异可能包含分配粒度和资源布局的影响。没有测 MipMap、动态遮挡、真实 HDR 环境或主观质量。第一阶段的 SSIM 窗口定义不同，不宜横向比较。

## 版本、异常与复核

- a704e1d 固定协议、[输入哈希](sources.json)和训练条件。FP32 三种子训练循环共 27.08 秒，PyTorch 峰值分配 141.24 MiB。[QAT 配置](measurements/qat.json)、[BCF 配置](measurements/bcf.json)、[训练曲线](measurements/training.json)均已归档。
- 第一轮传统搜索的 3,612 条 MSE 全为零。当时修改了着色器，已运行的旧加载器未设置新灯光参数。该轮作废，异常数据保留在本机 outputs/runs/views12/invalid_archive。93bac68 增加退化搜索和读盘复核，复用同一批已训练的神经包，在 views12_clean 重跑了[全部搜索](measurements/search.csv)和预览。训练清单仍记录原目录。重跑后[选中包](measurements/picks.csv)与独立预览 MSE 最大差约 6×10⁻¹¹。
- 30b7454 在测试前冻结[预览记录](measurements/preview/views.csv)和选择。[正式测试](measurements/test/views.csv)共 1,008 条，另存[属性](measurements/test/attributes.csv)、[逐材质分数](measurements/assets.csv)和[测试环境及文件哈希](measurements/test/run.json)。dbff215 实现[部署验证](measurements/deployment/check.csv)、[计时](measurements/deployment/gpu.csv)与[显存](measurements/deployment/memory.csv)。252 格与单独绘制逐像素一致。
- 新增 flip-evaluator 1.7，已写入 uv.lock。离线统计可用项目虚拟环境运行 `python -m unittest tests.test_views`，无需训练。交互页依赖同目录下 test 文件夹，图片、模型与本机 HTML 均不入 Git。

完整复跑使用新目录。先确保以前 36 套原图可用，以便核验数据隔离。仅缺少新图时执行带 --fetch 的命令，首次约 20.4 MiB。请勿在运行中修改渲染程序。CUDA 反传可能产生微小差异。

~~~powershell
$py = ".\.venv\Scripts\python.exe"
$d = "outputs/runs/recheck2i"
& $py -m scripts.views_data --fetch
& $py -m scripts.views_data --train $d
& $py -m viewer.views preview --root $d
& $py -m viewer.views test --root $d
& $py -m scripts.report_views --root $d
& $py -m viewer.bench_views --root $d
& $py -m viewer.bench_views --root $d --collect
& $py -m scripts.views_report --root $d
~~~
