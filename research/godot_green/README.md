# 雨后街角 · 植被与地面细节

[启动街景](../../engine/godot/Run-street.cmd) · [原版](../../outputs/runs/godot_street_v1/preview/street.png) · [新版](../../outputs/runs/godot_green_v1/preview/street.png) · [木椅与盆栽](../../outputs/runs/godot_green_v1/preview/view1.png) · [树池](../../outputs/runs/godot_green_v1/preview/view3.png) · [实机动图](../../outputs/runs/godot_green_v1/after-rain.webp)

五棵树采用程序化分枝和有透明遮罩的枝叶面片。靠街角的树抬高了低枝，给招牌留出空间。风力跟随降雨强度。两款盆栽共放置三盆，树池和路缘按固定随机种子分布碎石、树皮和折起的落叶。新增资产使用常规贴图，未加入动态压缩统计。

## 本机复测

Godot 4.6.2 Forward+，Vulkan，RTX 4060 Laptop，1920×1080，关闭垂直同步。先跑原版再跑新版，每个状态 3 轮，每轮 180 帧。表中 GPU 时间是整个视口的中位数。帧率按总帧数除以总用时计算。动图采用单独的演示时间轴。

| 状态 | 原版 ms | 新版 ms | 原版 FPS | 新版 FPS |
|---|---:|---:|---:|---:|
| 降雨 | 3.397 | 3.970 | 262 | 226 |
| 湿润 | 3.410 | 3.852 | 261 | 229 |
| 干燥过程 | 3.688 | 4.224 | 240 | 211 |
| 干燥后 | 3.416 | 3.855 | 261 | 230 |

[原版数据](simple.json) · [新版数据及四种材质检查](summary.json)。两版动态纹理载荷均为 1,915,040 字节，不含新增模型和普通纹理。测试未单独测量载入时间和显存占用。

## 资源准备

已有[街景依赖](../godot_street/README.md)后，在仓库根目录执行以下命令。原始资源与转换结果缓存到 data/processed/street_ph，随本机项目读取，Git 不含这些缓存。缺少资源会自动退回简单几何。在场景路径后传入 `-- --simple` 可强制使用原版。

```powershell
python -m scripts.street_fetch
blender -b --factory-startup -Y --python-exit-code 1 -P scripts/street_assets.py
```

- [EZ Tree 1.1.0](https://github.com/dgreenheck/ez-tree) 提供橡树枝叶、树皮颜色和法线。Daniel Greenheck，MIT，脚本同时提取 LICENSE，分发时保留。
- Poly Haven 提供 CC0 模型及纹理，包括 [Potted Plant 01](https://polyhaven.com/a/potted_plant_01)、[Potted Plant 02](https://polyhaven.com/a/potted_plant_02)、[Namaqualand Stones](https://polyhaven.com/a/namaqualand_stones_01) 和 [Bark Debris](https://polyhaven.com/a/bark_debris_01)。采用 1K 资源，Blender 简化几何后由 Godot 载入。
