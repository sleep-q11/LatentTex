# 文献清单与借鉴关系

[返回项目](../README.md) · [实验报告](report.md) · [技术清单](technology.md)

编号与综合报告一致。A 组有代码调用、数据文件或研究记录可追溯。B 组用于说明实际采用的数学方法与渲染模型，不能据此断言当时逐篇阅读或照搬了论文。C 组为本次整理时检索到的相关工作，用于比较研究边界。没有把所有关联文献都当成直接来源。

## A　直接使用的系统、数据与格式

**[1] Vaidyanathan K, Salvi M, Wronski B, Akenine-Möller T, Ebelin P, Lefohn A. [Random-Access Neural Compression of Material Textures](https://research.nvidia.com/publication/2023-08_random-access-neural-compression-material-textures). 2023.**

神经压缩联合表示材质通道并支持随机访问。项目借用多通道联合压缩思路，把输入换成同一表面跨时间的空间系数。论文中的随机访问性能不能作为本项目的运行数据。

**[2] NVIDIA. [RTX Neural Texture Compression SDK, v0.10.1-beta](https://github.com/NVIDIA-RTX/RTXNTC/releases/tag/v0.10.1-beta). 软件。**

直接调用官方 CLI 训练、解码、转码。见 [CLI 适配](../src/ntc.py)、[Godot 缓存](../engine/godot/loader.gd)。早期生锈实验还使用 [manifest 通道权重](https://github.com/NVIDIA-RTX/RTXNTC/blob/v0.10.1-beta/docs/Manifest.md)。未改动官方网络结构。

**[3] Gu J, Tu C-I, Ramamoorthi R, Belhumeur P, Matusik W, Nayar S. [Time-Varying Surface Appearance: Acquisition, Modeling and Rendering](https://www.cs.columbia.edu/CAVE/publications/pdfs/Gu_TOG06.pdf). ACM Transactions on Graphics, 2006.**

动态表面外观采集、反射模型及空间与时间关系是本课题的重要先例。项目按论文式 1 与格式说明解释镜面项。只取拟合参数，不使用已有 SIM 分解。见 [STAF 读取](../scripts/read_weather_staf.py) 与 [简化光照](../src/weather.glsl)。

**[4] Columbia University CAVE. [STAF 样本与使用条件](https://www1.cs.columbia.edu/CAVE/databases/staf/download.php) · [格式说明](https://www.cs.columbia.edu/CAVE/databases/staf/STAF_format.html). 数据库。**

使用 tvBTF20 岩石、29 木材、27 砖面，读取 TSparamNew 与时间戳。21 缺少所需逐时刻 Kd，排除。限研究或学术用途，项目保留本机数据与派生包，仓库记录脚本与汇总。详见[来源与通道](../research/weather/README.md)。

**[5] Liu C, Ritschel T. [Dynamic Flash Video Data (Raw) with Time-varying Appearance](https://doi.org/10.5522/04/27284667.v1). UCL, 2024. 数据集。[元数据镜像](https://b2find.eudat.eu/dataset/b6737e89-1d3b-598d-9e94-f563ccdd525b)。**

实际使用文件 49944105，synthetic_blender_scenes.zip。[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。在 Blender 烘焙、量化、压缩、重建和换光。七个场景中，早期用 metal_rusting，主实验用 sand_drying、paintedmetal_rusting、cement_leveling、wood_aging、leather_aging。ceramics_dirtcovering 未列入主实验。未把原始闪光视频计入样本。

**[6] Liu C, Ritschel T. [Neural Differential Appearance Equations](https://discovery.ucl.ac.uk/id/eprint/10203234/). ACM Transactions on Graphics, 43(6), Article 256, 2024. [DOI](https://doi.org/10.1145/3687900)。**

数据配套论文。该文用神经常微分方程学习外观动力学。项目采用其场景来构建对齐的时间序列，运行时直接按时间查表，无 ODE 积分，也没有复现其训练流程。

## B　方法依据与数学对应

| 编号与原文 | 对应实现与适用范围 |
|---|---|
| [7] Jolliffe I T, Cadima J. [Principal component analysis: a review and recent developments](https://doi.org/10.1098/rsta.2015.0202). Phil. Trans. R. Soc. A, 2016. | [PCA](../src/trajectory.py) 把每个像素作为观测，时间与通道拼接后求主方向。八维是项目选择。 |
| [8] Chen S, Grant P M, Cowan C F N. [Orthogonal least-squares algorithm for training multioutput radial basis function networks](https://www.southampton.ac.uk/~sqc/listP/IEEptF1992-139-6.pdf). IEE Proceedings F, 139(6), 1992. | [choose](../src/adaptive.py) 按投影后残差下降选择多输出回归项，接近正交最小二乘前向选择。论文使用 RBF，本项目候选为 ReLU。早期协议曾简称 OMP，具体准则以代码为准。 |
| [9] Hoerl A E, Kennard R W. [Ridge Regression: Biased Estimation for Nonorthogonal Problems](https://doi.org/10.1080/00401706.1970.10488634). Technometrics, 1970. | [fit_table](../src/adaptive.py) 先固定响应，再对完整参数做带岭正则的线性求解，偏置不惩罚。 |
| [10] Nair V, Hinton G E. [Rectified Linear Units Improve Restricted Boltzmann Machines](https://www.cs.toronto.edu/~hinton/absps/reluICML.pdf). ICML, 2010. | 解释整流非线性。项目只使用 max(0,x) 形式，未使用 RBM。见 [activate](../engine/godot/material.gdshader.txt)。 |
| [11] Walter B, Marschner S R, Li H, Torrance K E. [Microfacet Models for Refraction through Rough Surfaces](https://www.cs.cornell.edu/~srm/publications/EGSR07-btdf.html). EGSR, 2007. | GGX 微表面分布的依据。项目用于 [UCL 换光反射近似](../src/weather.glsl)，未实现论文完整折射模型。 |
| [12] Torrance K E, Sparrow E M. [Theory for Off-Specular Reflection From Roughened Surfaces](https://opg.optica.org/josa/abstract.cfm?uri=josa-57-9-1105). JOSA, 57(9), 1967. | CAVE 反射模型的历史依据。拟合参数以 [3][4] 为准，街景又做了一次近似映射。 |

## C　相关研究与选题边界

**[13] Müller G, Meseth J, Klein R. [Compression and Real-Time Rendering of Measured BTFs Using Local PCA](https://cg.cs.uni-bonn.de/publications/mueller-2003-compression). VMV, 2003.**

测量外观的低秩压缩及实时重建已有先例。该文讨论 BTF 与局部 PCA。这里每套材质使用同一个 PCA 基，空间差异由系数和非线性响应表达，变化轴是时间。

**[14] Narumoto T, Santo H, Okura F. [Synthesizing Time-varying BRDFs via Latent Space](https://www.ecva.net/papers/eccv_2024/papers_ECCV/html/8964_ECCV_2024_paper.php). ECCV, 2024.**

已有工作在潜空间中学习 BRDF 的时间变化。本项目关注给定序列的交付字节、时间插值、逐像素误差及引擎开销。没有与该方法做同数据复现实验，无法推断优劣或宣称首创。

## 工程资料与展示素材

- Godot [RenderingServer 视口 GPU 计时](https://docs.godotengine.org/en/4.6/classes/class_renderingserver.html#class-renderingserver-method-viewport-get-measured-render-time-gpu)对应引擎计时与纹理统计。实验版本为 4.6.2。
- Daniel Greenheck 的 [EZ Tree](https://github.com/dgreenheck/ez-tree) 与 Poly Haven 的 [盆栽一](https://polyhaven.com/a/potted_plant_01)、[盆栽二](https://polyhaven.com/a/potted_plant_02)、[石块](https://polyhaven.com/a/namaqualand_stones_01)、[树皮](https://polyhaven.com/a/bark_debris_01)只用于街景。版本、授权与处理过程见[素材记录](../research/godot_green/README.md)。
