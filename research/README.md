# 实验索引与演示入口

[项目首页](../README.md) · [综合报告](../docs/report.md) · [复现指南](../docs/reproduce.md)

以下按当前演示到历史探索排列。每轮使用的材质、划分与基线各自独立。输出链接需要本机资产。

我们研究如何把烘焙或采集的多组反射参数交付为小型资产，让使用者调节变化进度并重新打光。PCA 提取同一像素跨时间和通道的变化规律，NVIDIA RTXNTC 压缩空间系数图。

## 雨后街角 · 三维演示

**[一键运行 Godot 街景](../engine/godot/Run-street.cmd)** · [雨停到放晴的动图](../outputs/runs/godot_green_v1/after-rain.webp) · [树木、陶盆与地面细节对照](godot_green/README.md) · [场景与按键说明](godot_street/README.md) · [场景源文件](../engine/godot/street/street.tscn)

雨停后，石路、木椅、花坛沙土和砖墙按各自的时间曲线干燥。按 1–5 选择视角，空格暂停，R 再次降雨，H 隐藏面板。固定日照并关闭水膜后，按 A 可比较同一份神经纹理的自适应重建和首尾插值。本机 RTX 4060 Laptop 在 1080p 下播放干燥片段，完整街景 GPU 中位耗时 4.224 ms。

## 动态材质的时空自适应压缩

**[一键启动 Godot 自适应解码](../engine/godot/Run-adaptive.cmd)** · [八材质动图](../outputs/runs/godot_adaptive_v1/adaptive.webp) · [1080p 和 4K 实测](godot_adaptive/README.md)

按空格播放，1 至 8 选择材质，拖动分屏线比较同一时刻的两种解码。独立的八材质测试视口中，RTX 4060 Laptop 上原档自适应解码的 GPU 中位耗时为 1080p 0.335 ms、4K 1.186 ms。两档均在载入时转成 BC7 并缓存。原有天气六组对照仍使用原入口。

**[打开八种材质的局部变化对照页](../outputs/runs/time_gates_v1/gallery/index.html)** · [实验报告与复跑](time_gates/README.md) · [分块单峰的反例](local_time/README.md) · [解码器](../src/adaptive.py)

从神经纹理的八维系数计算每个像素的权重，混合学习到的时间曲线。在 8 套材质、66 个留出时刻上，共用原档 NTC 文件时，平均渲染 PSNR 提高 0.108 dB，8 套的变化误差均下降。木材干燥可降档节省 38.08% 交付字节，同时提高 0.247 dB。全体一起降档会损失 0.938 dB。页面可查看选区变化和八组空间权重图，使用离线渲染结果。

## Godot 4.6.2 · 生产管线验证

**[本机启动六方案对照](../engine/godot/Run-weather.cmd)** · [独立混合工程](../outputs/runs/godot_weather_v1/standalone/project.godot) · [实机界面](../outputs/runs/godot_weather_v1/ui_test/preview.png) · [数据、限制与复跑](godot/README.md)

按 3 查看五点 BCn，按 4 和 5 比较直接存系数与 NTC 交付，按 6 查看按材质混合的配置。混合方案在四种地表上相对五点 BCn 节省 53.67% 资产字节与 52.43% 引擎纹理内存，平均下降 0.39 dB。NTC 路径在载入时由官方 CLI 转码到 BC7，优势集中在传输体积。离线生成的实际材质包仅留本机。

## 雨停之后 · 动态天气

**[打开四种地表的天气实验台](../outputs/runs/weather_v1/index.html)** · [实验报告与复跑](weather/README.md) · [逐时刻评分](weather/scores.csv)

点「局部阵雨」对照遮雨区和淋雨区，再试试「共用时钟」与「只用首尾」。三个 CAVE 实测干燥序列和一个 UCL 程序化湿沙样本共 74 个时刻，34 个留出。四套包共 667,040 B，相比每种材质各存五份独立 NTC 节省 67.12%。网页使用已解码系数，局部补水为外观控制。CAVE 样本仅限学术和研究用途。

## 金属生锈

**[打开交互材质实验台](../outputs/runs/rust_weights/demo.html)** · [25 帧对照与时间曲线](../outputs/runs/rust_weights/verified/index.html) · [第 2 轮报告与复跑](rust_weights/README.md) · [交接记录](../PROJECT_HANDOFF.md)

把进度拉到第 53 帧，切换「九个时间点」与「只用首尾插值」。在同一个压缩包上，粗糙度越过中间值的像素占比分别为 14.57% 和 57.71%，烘焙参考为 14.60%。再拖动光源，观察同一进度下的高光。浏览器使用提前解码的 8 MiB 系数图，运行 WebGL 2 着色器。

本轮九帧共用一个 [954,452 B 的材质包](../outputs/runs/rust_weights/impact32/package)，比九份独立 NTC 节省 80.61%。在 16 个新增插值时间点上的渲染 PSNR 为 39.88 dB，九份独立 NTC 为 37.24 dB。等权长训练的时间误差略低，详细取舍见第 2 轮报告。

## 第 1 轮基线

[17 帧对照](../outputs/runs/rust_pca_v2/verified/index.html) · [实验报告与复跑方法](rust_pca/README.md)

第 39 帧没有参与拟合。下图从左至右分别是烘焙参考、PCA + NTC 质量档和首尾插值。

![第 39 帧生锈位置对照](../outputs/runs/rust_pca_v2/verified/compare_039_1.png)

| 交付方式 | 文件大小 | 8 个中间帧渲染 PSNR |
|---|---:|---:|
| 9 帧独立 NTC，按相邻帧插值 | 4,921,704 B | 37.47 dB |
| 首尾两帧 NTC | 1,093,712 B | 30.10 dB |
| PCA + NTC 质量档 | 954,452 B | 36.38 dB |
| PCA + NTC 紧凑档 | 550,052 B | 34.48 dB |

大小包含重建所需的时间表。此处仅报告单套 1K 材质的离线结果。对照页用固定条件下的预渲染图，此轮未测实时渲染耗时或显存。
