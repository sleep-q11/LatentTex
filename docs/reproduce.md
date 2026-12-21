# 复现指南

[项目首页](../README.md) · [实验报告](report.md) · [技术清单](technology.md) · [数据来源](references.md)

所有命令从仓库根目录运行，示例使用 Windows PowerShell。审计只读，不会重训。生成资产、日志或截图的命令应使用新目录，防止覆盖旧实验。

## 1　只复核数字，无需 GPU 和模型

Python 3.11 标准库即可。下列命令使用仓库中的 CSV 和 JSON，完整项目需包含 research/godot_green/ 下的 simple、timings 与 summary 记录。

```powershell
python -m scripts audit
```

预期原档离线 full / motion 的 PSNR 为 32.87462 / 32.98266 dB，Godot 对应 31.73442 / 31.82651 dB。最后显示 76 个拟合时刻、66 个留出时刻、15,360 个稳态视口帧、4,320 个新旧街景帧。

[审计脚本](../scripts/audit_project.py)核对拆分、同档 NTC 散列记录、重复和缺失行，按材质重算两档五种解码器与引擎四种方案的 PSNR、变化 RMSE，并复算两种分辨率和新旧街景的 GPU 中位数与 P95。首轮只从八材质稳态计时中排除。早期生锈、天气和单峰实验仍查各自记录。本命令不从原图重算像素误差，也不重测 GPU 或首次加载。

## 2　使用已准备好的本机资产

完整项目依赖 Windows x64、Python 3.11。新环境具备 uv 后运行 `uv sync --locked`。版本见 [pyproject.toml](../pyproject.toml) 与 [uv.lock](../uv.lock)。已有环境可直接执行以下命令。

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -B -m scripts --help
& $py -B -m unittest discover -s tests -q
& $py -B -m scripts audit --assets
```

`--assets` 额外核对 80 个离线包和 4 组 Godot 包的实际字节与 SHA-256。它按保存记录查找 outputs/runs/ 下的 local_time_v1、local_time_low、time_gates_v1、time_gates_low、godot_adaptive_v1。缺少模型时使用第 1 节，不要把缺文件解释为数值复核失败。

**本机快速复现一个材质。** 下例用已有原档 NTC 的解码系数重拟合木材四种表，随后恢复第 541 秒的反射参数。这一步保留原版 NTC，输出是 TS 的 reflectance.npz。若只需复核数字，无需执行。

```powershell
$r = 'outputs/runs'
$out = "$r/check_wood_$(Get-Date -Format yyyyMMdd_HHmmss)"
& $py -m scripts decode fit "$r/weather_sources" "$r/local_time_v1" $out wood
& $py -m scripts decode restore "$out/wood/motion/package" 541 "$out/wood_541"
& $py -m scripts score "$r/weather_sources" "$r/local_time_v1" $out "$out/report" wood
```

**本次整理的验证范围。** 重新拟合木材原档的四种替代表，逐文件散列匹配。第 541 秒恢复的 Kd、Ks 与 Sigma 均为有限数值，五种方案的木材逐时刻评分与原 CSV 完全一致。使用已有压缩包重新构建了四组 Godot 资产，字节与散列匹配。其余材质的神经纹理未重训，性能数字来自原始计时记录。

**启动演示。** 设置 `$env:GODOT4` 为本机 Godot 4.6.2 可执行文件的完整路径，已有默认安装则可直接双击启动脚本。首次进入需准备 BC7 缓存。八材质和街景使用 godot_adaptive_v1 的资产，六方案使用独立的 godot_weather_v1。

| 目的 | 入口与操作 |
|---|---|
| 展示雨后变化 | [Run-street.cmd](../engine/godot/Run-street.cmd) 使用 Forward+。先按 2 看木椅，L 锁光，F 关闭水膜，拖动时间轴，A 对照首尾。R 重启降雨。 |
| 验证解码表贡献 | [Run-adaptive.cmd](../engine/godot/Run-adaptive.cmd) 使用 Mobile。1–8 选择材质，拖分屏线观察相同进度下的原始表与自适应表。 |
| 对照传统交付 | [Run-weather.cmd](../engine/godot/Run-weather.cmd) 对比五点 BCn、直接存系数、NTC 和混合方案。 |

## 3　从来源重建

1. 从 [UCL 数据](https://doi.org/10.5522/04/27284667.v1) 取得[合成场景包](https://ndownloader.figshare.com/files/49944105)，解压到 `data/processed/ucl_ode/`。从 [CAVE](https://www1.cs.columbia.edu/CAVE/databases/staf/download.php) 获取 tvBTF20、27、29 的 .tar.gz 放在 `data/processed/cave_drying/`。遵守科研用途限制。
2. 使用 Blender 5.3.1 的内置 Python 烘焙和读取。将 [RTXNTC v0.10.1-beta](https://github.com/NVIDIA-RTX/RTXNTC/releases/tag/v0.10.1-beta) 的 Windows x64 包解压到 `outputs/runs/ntc_sdk/official/`，使 `bin/windows-x64/ntc-cli.exe` 和配套 DLL 可用。CLI 散列见 [src/ntc.py](../src/ntc.py)。编码需要 CUDA，解码需要兼容 Vulkan CoopVec 的环境，离线评分用 OpenGL。
3. 按[主实验复跑段](../research/time_gates/README.md)完成采样、PCA 及 NTC、响应拟合与离线评分。该段同时重做早期单峰对照，计算量较大。只复现主线时，两档各对八种材质运行 `scripts.local_time fit --full-only`，原档与低档分别设 `--rate 7.5` 和 `--rate 3.75`，跳过单峰评分。
4. 若第 3 步根目录为 `outputs/runs/time_replay`，将其显式传给打包器，避免默认读取旧实验。用下面的 `$bundle` 替代[八材质复跑命令](../research/godot_adaptive/README.md)里的 `$r`，跳过其中重复的打包步骤。引擎复跑使用新的缓存和输出路径。

```powershell
$bundle = Join-Path (Get-Location) 'outputs/runs/engine_replay'
& $py -m scripts pack $bundle --root outputs/runs/time_replay
```

5. [街景素材](../research/godot_green/README.md)为可选项。先取资源再用 Blender 减面。参照[街景录制与计时](../research/godot_street/README.md)，在 Godot 的双横线后加 `--assets $bundle` 传入新包。新版保持默认装饰，复跑简单版加 `--simple`，输出到不同目录。检查控制台出现 `Street props loaded` 再记录新版成绩，缺少素材时会回退。

## 4　新旧命令映射

| 统一入口 | 保留的模块 | 内容 |
|---|---|---|
| `python -m scripts audit` | scripts.audit_project | 证据复核 |
| `python -m scripts encode fit` | scripts.local_time fit | PCA 和 NTC，附可选单峰对照 |
| `python -m scripts decode fit` | scripts.time_gates fit | 冻结码流，拟合四种替代表 |
| `python -m scripts decode restore` | scripts.time_gates restore | 查询任意区间内时刻 |
| `python -m scripts score` | scripts.eval_time_gates | 加上原始表做五组评分 |
| `python -m scripts pack` | scripts.godot_adaptive_pack | 构建四种引擎包 |
| `python -m scripts engine-report` | scripts.godot_adaptive_report | 汇总八材质视口 |
| `python -m scripts street-report` | scripts.street_report | 汇总街景与可选动图 |

通过 `--help` 查看参数。原版脚本仍保留模块入口，Blender 后台脚本按原来的 `-P` 方式运行。
