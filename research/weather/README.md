# 雨停之后 · 四种地表的动态材质压缩

[本机交互实验台](../../outputs/runs/weather_v1/index.html) · [实验约定](PROTOCOL.md) · [逐时刻结果](scores.csv) · [输入、参数与汇总](summary.json) · [32 份包的散列和编码记录](packages.json)

## 先看动态效果

- 点「局部阵雨」。每块地表左侧四分之一保持遮雨，右边随机落水。4 秒后放晴，10 秒后湿痕消失。可用笔刷在某块地表单独补水。这里只改变每个像素的外观进度，时长和雨点分布由演示指定。
- 切到「共用时钟」。岩石、木材、砖面按各自采集记录中的相对秒数取值，超过末帧就保持最后的状态。拖到约 29 分钟，岩石已到记录末端，木材约在 72%，砖面约在 4%。各次采集的环境条件不同，无法从记录跨度推出材料本身的干燥速度。程序化沙地没有物理时长，始终按归一化进度显示。
- 试一下木材的「完整曲线」「只用首尾」和「差异 × 6」。这三项复用同一份解码系数。拖动光源可以观察两种时间插值对高光的影响。

## 对照结果

74 个时刻中，40 个进入各自采样池，34 个留出。表中 PSNR 为逐时刻、逐光照等权平均，单位 dB，越高越接近参考。联合包使用全采样池，单种子，按预先约定选取。[数据拆分与拟合](../../scripts/weather_fit.py) · [评分](../../scripts/weather_eval.py)

| 材质 | 采样 / 留出 | 五份独立 NTC | 联合包 | 五份独立 dB | 两份独立 dB | 同一联合包仅首尾 dB | 联合包完整曲线 dB |
|---|---:|---:|---:|---:|---:|---:|---:|
| 沙地 | 9 / 8 | 767,740 B | 257,114 B | 27.92 | 28.07 | 29.02 | 28.93 |
| 岩石 | 6 / 5 | 433,680 B | 140,518 B | 33.65 | 30.84 | 30.67 | 32.73 |
| 木材 | 8 / 6 | 549,360 B | 182,750 B | 40.05 | 32.81 | 32.79 | 40.06 |
| 砖面 | 17 / 15 | 278,020 B | 86,658 B | 32.84 | 30.14 | 31.54 | 34.26 |

四套联合包共 **667,040 B**，包含每套的 material.ntc 与 curves.npz。相对每种材质各五份独立 NTC 的 2,028,800 B 节省 **67.12%**，比各存两份独立 NTC 的 811,520 B 小 17.80%。独立包只通过文件名记录时刻。五份独立与一份联合的训练步数均为 20,000，输入状态数、网格与每步开销不同。硬盘字节不含通用代码、实时状态图或网页，未测显存及实时 NTC 吞吐。

**同包的时间对照**是本轮追加的诊断。三种实测材质全部 26 个留出时刻的三光照平均 PSNR 均受益于完整曲线。木材提升 7.27 dB，砖面 2.72 dB，岩石 2.06 dB。沙地平均下降 0.09 dB。与五份独立 NTC 相比，岩石下降 0.92 dB，木材基本持平。更低的文件开销仍需与材质细节损失一起衡量。

## 用五个时刻够不够

| 材质 | 未压首尾 | 未压五点 | 未压自选五点 | 未压全池 | 联合五点 | 联合自选五点 | 联合全池 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 沙地 | 41.95 | 50.43 | 51.61 | 53.83 | 28.91 | 28.85 | 28.93 |
| 岩石 | 31.99 | 36.10 | 35.57 | 37.37 | 32.56 | 31.69 | 32.73 |
| 木材 | 32.84 | 41.14 | 40.72 | 43.18 | 38.57 | 38.83 | 40.06 |
| 砖面 | 29.73 | 34.61 | 36.84 | 39.54 | 32.81 | 33.42 | 34.26 |

未压列直接在相同 8 位输入之间插值。自选五点按当前最大参数重建误差逐次选点，仍需读取整个采样池。砖面选取 0、546、5,508、34,207、41,170 秒，相对接近等距的五点提高 0.61 dB。岩石却降低 0.87 dB。沙地未压完整曲线有 53.83 dB，压缩后只有 28.93 dB，单纯增加时间点收益很小。沙地的主要改进空间在保留空间细节。全池相对五点仅多 220 至 2,640 B，现阶段优先保留已有的中间状态。

## 样本与模型

- 沙地来自 Chen Liu 与 Tobias Ritschel 的 [UCL 数据](https://doi.org/10.5522/04/27284667)，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。[Blender 脚本](../../scripts/bake_weather_sand.py) 在完整 UVMap 上烘焙 sand_drying.blend 的基础色、切线法线与粗糙度。按非金属 GGX 评估，忽略几何位移和自发光。原始动画第 0 至 99 帧的 17 个时刻，512²。
- 三个实测序列来自 Gu 等的 [Columbia CAVE STAF 样本目录](https://www.cs.columbia.edu/CAVE/databases/staf/STAF_download.html)，**限学术与研究使用**。本机保留原始与派生资产，仓库只收录脚本及测量结果。tvBTF20 为 360² 岩石，跨度 1,272 秒。tvBTF29 为 420² 木材，跨度 2,401 秒。tvBTF27 为 260² 湿砖，跨午夜，跨度 41,170 秒。最初检查的 tvBTF21 缺少逐帧 Kd，排除在统计外。
- [读取程序](../../scripts/read_weather_staf.py) 只取 TSparamNew 的逐帧拟合参数和时间戳。没有采用 SIM 的现成分解。依照[格式说明](https://www.cs.columbia.edu/CAVE/databases/staf/format.php)和[原论文式 1](https://www.cs.columbia.edu/CAVE/publications/pdfs/Gu_TOG06.pdf)，文件中的 Sigma 是论文宽度的负二次幂。用 sRGB 编码 Kd，sqrt(Ks/4) 编码镜面强度，log(1+Sigma)/log(1025) 编码指数。各项限制到 0 至 1，最后补一个零通道，统一量化为 8 位。实测拟合值中最大越界比例为岩石 Ks 的 1.28%，逐项比例在汇总中。
- [共用着色器](../../src/weather.glsl) 用平面正视、入射角 0.08、0.55、1.15 弧度，直接光加固定填充光，再做色调映射和显示变换。参考是相同八位参数的离线渲染，未与真实光照照片比较。颜色 MAE 与辅助通道 MAE 均以编码后的 8 位码值计。change_rmse 是按首尾和留出时刻排序、前后误差差分的 RMS，间隔不等。
- [浏览器实验台](../../scripts/weather.html) 预先用官方 SDK 解出系数图，共 4.85 MiB，内嵌在独立网页中。WebGL 2 将 256² 的单通道局部时间偏移从整体进度中减去，按像素插值 8 维 PCA 系数对应的重建表。实时预览直接对浮点结果着色，离线评分先取整为 8 位。无界面 Chrome 检查显示，阵雨时四个遮雨区变化的 RGB 分量数均为零，淋雨区均有变化。放晴结束后各画布通道总和恢复。[浏览器检查数据](browser.json)

## 在本机复跑

沿用[主线环境](../../README.md)。CAVE 页面中的 tvBTF20.tar.gz、tvBTF27.tar.gz、tvBTF29.tar.gz 位于 data/processed/cave_drying/。原始文件散列在 summary.json 的各材料 split.info 下。使用新的输出目录。

```powershell
$py='.\.venv\Scripts\python.exe'
$b='D:\softwave\develop\Blender\Blender5.3.1\blender.exe'
$src='outputs/runs/weather_sources_replay'
$run='outputs/runs/weather_replay'
& $b -b --factory-startup -Y data/processed/ucl_ode/sand_drying.blend --python-exit-code 1 -P scripts/bake_weather_sand.py -- "$src/sand"
& $b -b --factory-startup -Y --python-exit-code 1 -P scripts/read_weather_staf.py -- data/processed/cave_drying $src 20 29 27
& $py -m scripts.weather_fit $src $run sand rock wood brick
& $py -m scripts.weather_eval $src $run "$run/report" sand rock wood brick
& $py -m scripts.weather_demo $run "$run/report/summary.json" "$run/index.html"
& $py -m unittest discover -s tests -q
```

单独恢复只需要两文件包与官方解码环境。木材等实测样本的 --frame 按从首个采集时刻起的秒数输入，输出 reflectance.npz 内的浮点 Kd、Ks、Sigma。沙地按动画帧号，输出基础色、法线和 ARM 贴图。

```powershell
& .\.venv\Scripts\python.exe -m scripts.rust_pca --package outputs/runs/weather_v1/wood/full/package --frame 541 --out outputs/runs/wood_541s
& .\.venv\Scripts\python.exe -m scripts.rust_pca --package outputs/runs/weather_v1/sand/full/package --frame 56 --out outputs/runs/sand_56
```
