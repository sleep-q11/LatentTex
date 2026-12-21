# 根据局部变化重建动态材质

[打开本机对照页](../../outputs/runs/time_gates_v1/gallery/index.html) · [实验约定](PROTOCOL.md) · [原档逐时刻评分](scores.csv) · [低档逐时刻评分](low/scores.csv) · [第一轮单峰实验](../local_time/README.md)

**同一张神经纹理，能否让不同位置按各自的方式变化？** 我们把同一材质的完整采样池压成一份神经纹理。解码时，像素的空间系数决定各条时间曲线的混合权重。整张材质只需要一个外部进度变量，颜色、法线、粗糙度等仍可独立取出并重新打光。

建议先看木材干燥，再看木材老化。前者在低码率下还能挽回质量，后者损失明显。切到「同一低码率 NTC」可以单看解码表的贡献。点击任意区域比较局部轨迹，展开底部的空间权重图查看每路响应。页面使用预渲染图，支持 66 个留出状态和 16 个端点。

## 木材干燥的三步对照

| 方法 | 交付字节 | 换光 PSNR ↑ | 变化 RMSE ↓ |
|---|---:|---:|---:|
| 原档 PCA8 + NTC | 182,750 | 40.045 | 3.263 |
| 降低 NTC 码率，仍用原始解码 | 113,378 | 39.865 | 3.265 |
| 同一低码率 NTC，按时间变化选择响应 | 113,160 | 40.292 | 3.165 |

从第一行到第三行，体积下降 38.08%，PSNR 增加 0.247 dB。**降码率贡献了 69,372 B 的节省，换解码表只再省 218 B，却挽回 0.427 dB。** 这是 8 套中的一个成功案例，不能推断其它材质也适合降档。

## 编码与解码

上一轮让每个 16×16 区域只存一个偏离首尾连线的峰位。五套合计只省 0.49%，平均损失 2.40 dB。原因之一是原本多一个时间点只需在共享时间表添加几行数字。这里保留采样池的全部时刻，改用空间系数构造逐像素响应。

1. 对每个像素拼接池内各时刻的 6 个参数，做 PCA8、8 位量化、官方 RTXNTC 编码。每个码率固定一份实际解码出的 8 通道图。核对各方法的 `material.ntc` 文件哈希，确保同档共享相同的空间信息。
2. 记标准化的八维系数为 z。训练时将每个像素的各参数减去自身的时间均值，去掉静态底色等常量，得到随时间变化的目标。取 z 的八个坐标轴以及 z 与目标互协方差的八个左奇异向量。每个方向用九个分位数设阈值，共 144 个候选。先投影掉已有线性特征，再逐次选择能最大幅度降低剩余时变误差的响应，共选八个。筛选最多抽 16,384 个训练像素。
3. 每条响应取 `h_j(z) = max(0, dot(w_j, z) + b_j)`。用全部拟合像素的完整参数做岭回归，得到各时刻的系数表。表以 FP16 存储，计算用 FP32。运行时在相邻采样时刻间插值系数表，再计算下式。

```text
PBR(x, t) = W(t) · [1, z(x), h_1(z(x)), …, h_8(z(x))]
```

每个像素的 8 个权重可以同时非零。空间上连续混合，省去硬分区的索引图。每个时间点是 6×17 个半精度数，原表为 6×9 个单精度数，另外还有归一化、阈值、时间戳和容器开销。预览里的权重图按需计算。该方法保持同一材质各处的时间采样点一致，自适应部分是每个位置的响应组合。它不预测真实含水量，不减少离线采样次数，也不自动分配不同区域的 NTC 码率。

## 结果

8 套材质共 142 个状态，每套单独训练。每行依次列出 PSNR（dB）与变化 RMSE（显示码值）。原档请求 7.5 bpp，SDK 选择 6.67 档。低档请求并选用 3.75 档。这是 SDK 配置，真实字节见[原档记录](summary.json)与[低档记录](low/summary.json)。

| 材质 | 原档基线 | 原档自适应 | 低档基线 | 低档自适应 |
|---|---:|---:|---:|---:|
| 湿沙干燥 | 28.954 / 3.984 | 28.961 / 3.983 | 27.233 / 4.561 | 27.259 / 4.535 |
| 岩石干燥 | 32.721 / 6.439 | 32.890 / 6.288 | 32.421 / 6.437 | 32.644 / 6.224 |
| 木材干燥 | 40.045 / 3.263 | 40.449 / 3.171 | 39.865 / 3.265 | 40.292 / 3.165 |
| 砖面干燥 | 34.298 / 3.880 | 34.314 / 3.876 | 33.654 / 3.890 | 33.675 / 3.885 |
| 涂漆金属锈蚀 | 25.237 / 27.143 | 25.149 / 27.124 | 24.848 / 26.274 | 24.805 / 26.281 |
| 水泥找平 | 27.911 / 11.260 | 28.033 / 11.114 | 27.004 / 11.581 | 27.139 / 11.440 |
| 木材老化 | 40.332 / 1.203 | 40.375 / 1.196 | 38.177 / 1.530 | 38.234 / 1.522 |
| 皮革老化 | 33.499 / 2.379 | 33.691 / 2.338 | 31.284 / 2.662 | 31.444 / 2.636 |
| 材质等权平均 | 32.875 / 7.444 | 32.983 / 7.386 | 31.811 / 7.525 | 31.937 / 7.461 |
| 交付总字节 | 1,695,496 | 1,693,608 | 1,050,628 | 1,048,740 |

同一原档 NTC 下，7 套 PSNR 上升，8 套变化误差下降。三套新检验的 PSNR 平均提高 0.119 dB，变化 RMSE 从 4.947 降到 4.883。涂漆金属两档 PSNR 都下降。若全部从原档基线切到低档自适应，体积下降 38.15%，平均 PSNR 损失 0.938 dB，变化 RMSE 增加 0.017。老化木材与皮革分别损失 2.098 和 2.055 dB。

### 收益来自哪里

| 解码表 | 原档平均 PSNR | 低档平均 PSNR |
|---|---:|---:|
| 原始 PCA | 32.875 | 31.811 |
| 在实际解码值上重拟合线性表 | 32.884 | 31.835 |
| 固定八路逐通道 ReLU | 32.919 | 31.874 |
| 按完整参数值选择八路 | 32.963 | 31.931 |
| 按时间变化选择八路 | 32.983 | 31.937 |

原档总提升 0.108 dB，其中按时间变化筛选相对按完整值筛选只多 0.020 dB。低档差距约 0.006 dB，且三个新场景上按完整值筛选的低档平均 PSNR 更高。较明确的证据支持逐像素非线性解码，时间筛选的额外优势还较弱。各配置只训练一次，微小差异不能当作显著性证据。

## 范围和评价

- 前五套已用于单峰研究。水泥、老化木材、皮革是固定第二轮方法后新增的场景，每套 8 个留出时刻。低档为看过原档后的追加实验。全部 66 个时刻此后均作为开发数据。
- 数据沿用[天气实验来源与通道约定](../weather/README.md)。UCL 的五套程序化材质使用 512² 的 17 个状态，遵照原场景金属度 0，以 GGX 近似单个 Principled 表面，忽略位移和自发光。涂漆金属指表层外观。三个 CAVE 实测样本沿用其 TS 拟合参数，仅限学术研究。原始场景、烘焙贴图、压缩包和预览均只保存在本机。
- 按索引偶数和末帧拟合，其余留出。在同一套 8 位参数贴图的三灯位渲染上计算每帧每灯 PSNR 后平均。变化 RMSE 比较首尾和留出时刻组成的序列中，相邻两次渲染的 RGB 变化与参考变化。按采样间隔等权，未除以实际秒数。这个量反映变化跟踪误差，无法单独衡量高帧率闪烁。
- RTX 4060 Laptop GPU，官方 CLI 20,000 步，种子 43，不启用 GDeflate。原档附加的轨迹拟合平均约 0.47 秒，计时不含前置训练、解码和文件读写。每套产物为 `material.ntc` 和 `curves.npz`。新表多了八个 ReLU 和矩阵运算。后续的 [Godot 自适应解码实测](../godot_adaptive/README.md)单独测量帧耗、纹理内存及 BC7 转码后的效果。

## 复跑

使用[项目环境](../../README.md)和新的运行目录。先按[天气数据准备](../weather/README.md)获取 sand、rock、wood、brick。下例从本机已有源文件完整重建，执行后会新建 31 份神经纹理。

```powershell
$py='.\.venv\Scripts\python.exe'
$b='D:\softwave\develop\Blender\Blender5.3.1\blender.exe'
$root='outputs/runs/time_replay'
$src="$root/weather_sources"
$dest="$root/reports"
$scenes=@{sand='sand_drying';paint='paintedmetal_rusting';cement='cement_leveling';agedwood='wood_aging';leather='leather_aging'}
foreach($key in $scenes.Keys){
    & $b -b --factory-startup -Y "data/processed/ucl_ode/$($scenes[$key]).blend" --python-exit-code 1 -P scripts/bake_weather_sand.py -- "$src/$key"
}
& $b -b --factory-startup -Y --python-exit-code 1 -P scripts/read_weather_staf.py -- data/processed/cave_drying $src 20 29 27
$dev=@('sand','rock','wood','brick','paint')
$new=@('cement','agedwood','leather')
$all=$dev+$new
& $py -m scripts.local_time fit $src "$root/local_time_v1" @dev
& $py -m scripts.eval_local_time $src "$root/local_time_v1" "$dest/local_time" @dev
& $py -m scripts.local_time fit --full-only $src "$root/local_time_v1" @new
& $py -m scripts.local_time fit --full-only --rate 3.75 $src "$root/local_time_low" @all
foreach($suffix in 'v1','low'){
    $base="$root/local_time_$suffix"
    $run="$root/time_gates_$suffix"
    $report="$dest/time_gates"
    if($suffix -eq 'low'){ $report="$report/low" }
    & $py -m scripts.time_gates fit $src $base $run @all
    & $py -m scripts.eval_time_gates $src $base $run $report @all
}
& $py -m scripts.time_gallery "$root/gallery" --root $root --research $dest
& $py -m unittest discover -s tests -q
```

只需恢复指定进度时，使用下列命令。CAVE 时间以序列开始后经过的秒数计，输出 reflectance.npz。UCL 使用帧号，输出颜色、切线法线和 ARM。可传小数。

```powershell
& .\.venv\Scripts\python.exe -m scripts.time_gates restore outputs/runs/time_gates_low/wood/motion/package 541 outputs/runs/wood_adaptive_541
& .\.venv\Scripts\python.exe -m scripts.time_gates restore outputs/runs/time_gates_v1/leather/motion/package 56 outputs/runs/leather_adaptive_56
& .\.venv\Scripts\python.exe -m scripts.local_time restore outputs/runs/local_time_v1/paint/local/package 56 outputs/runs/paint_peak_56
```
