# LatentTex Viewer · 4 位神经材质的实时重建

双击项目根目录的 [LatentTex.cmd](LatentTex.cmd)。本机已有四套 1K 和 256² 模型，启动时优先选择 1K 的种子 42。选择 Wood Planks，在 Plane 模式下放大木纹，拖动 Split，依次看 QAT 4-bit、PTQ 4-bit、BCn 512。切到 Normal 和 Error x10 可定位木板缝隙。鼠标左键拖动球面或平移平面，滚轮缩放，Esc 退出。

![1K 红砖实测界面](outputs/runs/qat_1k/viewer.png)

## 实验 2D · 训练时模拟量化是否有用

**研究问题**　在文件长度、网络结构和训练步数固定时，提前让网络看到四位量化误差，能否降低最终连续采样的材质损失？假设是共享特征和解码器可以在后期共同适应仅有 16 个取值的限制。主指标为重读文件后在 8192 个固定随机 UV 上的五项平均损失，种子 2026。次指标包括像素中心颜色 PSNR、法线平均夹角、AO / 粗糙度 / 金属度 MAE 和多光照画面 PSNR。

**方法来源**　[Ubisoft 等的 BC 特征论文](https://arxiv.org/abs/2311.16121) 和[游戏落地方案](https://www.ubisoft.com/en-us/studio/laforge/news/415slmB3ZGzv8d2LhO9QT/shipping-neural-texture-compression-in-assassins-creed-mirage)启发了逐 UV 解码的工程实现。训练时模拟量化和直通梯度参考 [Jacob 等](https://openaccess.thecvf.com/content_cvpr_2018/papers/Jacob_Quantization_and_Training_CVPR_2018_paper.pdf) 和 [Fujieda 与 Harada](https://gpuopen.com/download/2024_NeuralTextureBCCompression.pdf)。本轮是已有方法在标量量化特征上的探索实验。未复现 Ubisoft 的 BC1 特征训练，未接入 NVIDIA NTC，未主张算法创新。

**控制变量**　复用四套 Poly Haven 材质，来源链接和文件哈希在每个 data/processed/pbr 子目录的 source.json。每套独立拟合一张六通道半分辨率网格和 297 个 FP32 参数。使用与 2C 一致的损失、循环双线性采样和单位法线。Adam 的初始网格 / 解码器学习率为 0.04 / 0.01。前 70% 步骤结束时将参数和两组 Adam 动量逐位复制并断言一致，后续共享 UV，学习率线性降至初始值的 5%。PTQ 在导出时量化，QAT 在最后 30% 步骤对每个特征重算极值，前向取整后还原，反向把梯度直接传给网格。PTQ8 与 PTQ4 来自同一个 FP32 模型。初次试跑 qat_v1 仅共享初始化，CUDA 反向累加造成分叉前的漂移，保留原始数据，表中使用改正后的 qat_v2。重复运行仍可能有浮点差异。

## 主实验 · 256²，种子 42 / 43 / 44

1000 步，每步 4096 UV。24 次拟合分三批执行，训练循环共 13.78 s，PyTorch 峰值分配 58.17 MiB。指标先按每个包计算再平均。BC 使用固定编码，无需重复三个种子。

| 方案 | 文件 B | 颜色 dB | 法线 ° | 中心损失 ×10⁶ | 连续损失 ×10⁶ | 渲染 dB |
|---|---:|---:|---:|---:|---:|---:|
| BC 128 | 49,152 | 31.28 | 2.386 | 1383 | 705 | 35.54 |
| PTQ4 | 50,463 | 32.98 | 1.823 | 573 | 311 | 37.48 |
| QAT4 | 50,463 | 33.10 | 1.838 | 581 | 295 | 37.84 |
| PTQ8 | 99,615 | 33.66 | 1.706 | 499 | 236 | 38.87 |
| BC 256 | 196,608 | 45.62 | 0.519 | 35 | 18 | 49.74 |

QAT4 对 PTQ4 的连续损失下降 5.31%，12/12 配对改善。像素中心损失增加 1.53%，仅 4/12 改善，平均法线角和 P95 都有退步。三个种子重复使用四套材质，不能视为十二个独立资产。

[逐包评分](outputs/runs/qat_v2/scores.csv) · [逐光照结果](outputs/runs/qat_v2/render.csv) · [GPU 原始计时](outputs/runs/qat_v2/timings.json) · [训练清单](outputs/runs/qat_v2/manifest.json)

## 1K 演示 · 种子 42

512² 网格，4000 步，每步 16384 UV。8 次拟合并行耗时 80.82 s，PyTorch 峰值分配 555.73 MiB。训练条件改变，单独列出。窗口中 GPU payload 表示当前候选材质的有效数据量。

| 方案 | 文件 B | GPU 有效数据 B | 颜色 dB | 法线 ° | 连续损失 ×10⁶ | 渲染 dB | 绘制中位 / P95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| BC 512 | 786,432 | 786,432 | 34.56 | 2.684 | 389 | 37.92 | 0.061 / 0.318 |
| PTQ4 | 787,743 | 787,668 | 34.28 | 2.253 | 289 | 37.67 | 0.319 / 1.123 |
| QAT4 | 787,743 | 787,668 | 34.90 | 2.171 | 240 | 38.83 | 0.319 / 1.112 |
| PTQ8 | 1,574,175 | 1,574,100 | 36.01 | 1.913 | 153 | 40.86 | 0.334 / 1.140 |
| BC 1024 | 3,145,728 | 3,145,728 | 47.47 | 0.597 | 19 | 49.60 | 0.062 / 0.321 |

| 四方向平均渲染 dB | PTQ4 | QAT4 | BC 512 | QAT4 相对 BC 512 |
|---|---:|---:|---:|---:|
| 红砖 | 35.66 | 36.79 | 36.55 | +0.24 |
| 木板 | 38.68 | 40.35 | 38.23 | +2.12 |
| 锈金属 03 | 40.26 | 41.67 | 41.55 | +0.12 |
| 锈金属 04 | 36.06 | 36.51 | 35.37 | +1.14 |

同文件长度下 QAT4 相对 PTQ4 的连续损失下降 16.9%，渲染提升 1.16 dB。但法线 P95 从 5.98° 增至 6.06°。红砖颜色单项 34.31 dB 低于 BC 512 的 35.47 dB。QAT4 比 BC 512 多 1311 B，渲染平均高 0.90 dB，代价为更长的绘制时间。原分辨率 BC 仍有明显质量优势。尚未尝试按通道分配 BC 分辨率，无法据此判断全局最优方案。

![参考、BC 512、QAT4、放大十倍的最大 RGB 分量绝对误差](outputs/runs/qat_1k/gallery.png)

[逐包评分](outputs/runs/qat_1k/scores.csv) · [逐光照结果](outputs/runs/qat_1k/render.csv) · [GPU 计时](outputs/runs/qat_1k/timings.json) · [配置、源代码与输入哈希](outputs/runs/qat_1k/manifest.json) · [训练曲线原始数据](outputs/runs/qat_1k/42/training.json)

## 从文件到像素

1. [配对训练](scripts/fit_qat.py) 输出每材质六份 LTX1 和 decoder.bin。每包独立计入全部权重和头。例子是 786432 B 特征、114 B 特征头和 1197 B 解码文件。
2. [载入器](viewer/render.py) 在 CPU 校验文件，将同位置两个四位特征并为一字节，按三层排入 R8UI 纹理。上传 1188 B 权重与 48 B 反量化常数。八位使用六层。
3. [片元着色器](viewer/material.frag) 手动解包四邻域后插值，在每个可见位置执行 6 → 18 ReLU → 9，颜色和 ARM 经 sigmoid，法线加 Z 偏置后归一化。纯神经模式不载入原图或完整重建贴图。比较模式还会持有参考和切换过的 BC 资源。驱动对齐、常量实际分配、窗口、参考资源等未计入有效数据，尚未测得进程净显存节省。
4. [BC 对照](src/bcn.py) 用带抗锯齿的双三次降采样后编码，也保留原尺寸。颜色和 ARM 使用 ISPC 的 slow BC7，切线 XY 用 BC5，重建正 Z。磁盘为三个原始块文件，不含 DDS 头。属性指标走 CPU 解码，渲染走硬件 BC 过滤后恢复法线，两种路径的插值顺序略有差异。
5. [验证器](viewer/verify.py) 单独加载神经包，测试所有像素中心及 4096 个带偏移和接缝的 UV。48 个包与 PyTorch FP64 的最大绝对差为 8.32×10⁻⁷ 以内。PyTorch FP32 在带循环填充的坐标缩放中有精度损失，1K 最大差 1.16×10⁻⁴ 以内，超过早期 10⁻⁴ 检查值。最终以 FP64 差异低于 2×10⁻⁵ 验收，两个偏差都写入 CSV。

渲染采用简化 [GGX 光照](https://google.github.io/filament/main/filament.html) 与固定补光。参考使用浮点纹理。平面输出边长为输入两倍，光源方位参数为 ±0.45 和 ±1.15 弧度。以相同曝光、色调映射后的 8 位画面计算每张 PSNR，再平均。球面画廊仅供预览。只测 LOD 0，不含 Mipmap 和各向异性过滤。未比较未见材质的泛化，每套材质需要重新拟合。

计时使用 RTX 4060 Laptop、驱动 621.01、OpenGL 3.3。红砖 1280×720 满屏平面，GPU 时间查询包含解码和光照。固定种子交错各模式，预热 30 轮，记录 50 轮。频率和系统负载未锁定，不能将两次运行的绝对速度直接比较。隐藏窗口 1240×800 各跑 152 帧，稳定 120 帧分屏约 163 FPS、纯神经约 164 FPS，含窗口同步，不代表游戏帧率。21 项单元测试通过。

## 复跑

本机可直接运行。另一个环境需 Windows x64、支持 OpenGL 3.3 和 BPTC / RGTC 的驱动，以及 CUDA 训练环境。模型和资源位于 Git 忽略目录。更换机器后可使用已有数据副本或按需执行脚本获取四套小型材质。

~~~powershell
uv sync --locked --link-mode copy
$py = ".\.venv\Scripts\python.exe"
& $py -m viewer
& $py -m viewer --neural-only
& $py -m viewer --run outputs/runs/qat_v2
& $py -m unittest discover -s tests -v
~~~

从零复跑时先复制配置并将 run_dir 改为新目录，训练拒绝覆盖，评分和验证会刷新指定目录下的派生结果。256² 对照使用 [qat.yaml](configs/qat.yaml)，高清使用 [qat_1k.yaml](configs/qat_1k.yaml)。下例适用于未生成过高清结果的目录。

~~~powershell
# 仅缺少原始贴图时执行
& $py scripts/prepare_pbr.py --fetch
& $py -m scripts.fit_qat --config configs/qat_1k.yaml
& $py -m scripts.score_qat --run outputs/runs/qat_1k
& $py -m viewer.verify --run outputs/runs/qat_1k
& $py -m viewer --run outputs/runs/qat_1k --smoke
& $py -m viewer --run outputs/runs/qat_1k --neural-only --smoke
~~~

后续最有价值的问题是能否减少解包和插值的采样成本，同时保留四位网格的画质与体积。扩大独立材质样本和种子后再判断收益是否稳定。
