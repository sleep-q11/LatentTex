# 2H · 通道预算与多材质实测

工程基线与探索性复测。在 2F 和 2G 已看过的 36 套材质上比较，保留 24 / 12 子集结果。全程复用原图和已冻结的编码包，本轮没有新的独立验证集。先提交此方案再测量。原始研究背景见 [2E](../../DECODER.md)。

## 问题和方法

1. 在同一文件上限 50,463 B 下，如果让成熟 BCn 方法也以预览选型，Auto 是否仍有平均着色质量优势？参考 [Dumont 等的纹理内存分配](https://jamesferwerda.com/wp-content/uploads/2015/06/j11_dumont03_tog.pdf) 的质量约束思想，在这里做离散枚举。[BC 格式](https://learn.microsoft.com/en-us/windows/win32/direct3d11/texture-block-compression-in-direct3d-11) 与 [ISPC Texture Compressor](https://github.com/GameTechDev/ISPCTextureCompressor) 沿用 2F 的 BC7 slow / BC5 XY / BC7 ARM。另见 [Intel 神经块压缩](https://arxiv.org/abs/2506.06040)。没有声称复现完整论文算法。
2. 256² LOD0，三张正方形图独立取 32 至 216，步长 8，枚举实际合计 49,152 至 50,463 B 的 301 组（含 128³ 对应的三张 128² 图）。三张裸块的边长由各自文件长度还原。只看 −0.45 弧度、512² 平面预览的 RGB MSE，取最小，平局优先小文件再按尺寸字典序。另取上限收紧到每材质 Auto 文件字节的子集。传统原分辨率 BC 作为高预算参考。Auto 复用种子 42、同一预览选型，神经文件包含解码权重与已有头。不要求填充无用字节。编码搜索成本与部署大小分开记录。
3. 主指标为其余三个光向平面 PSNR，次指标为 2F 四种球面视图，仅统计球内。Auto 用种子 43、44，保持 2G 复核口径。按材质先平均再等权汇总。差值采用 10,000 次按材质配对重采样，种子 2026。仅当主指标 Auto 减优化 BC 的 95% 百分位区间下界大于零时支持平均优势。报告传统优化对统一 128 基线的收益及负结果。
4. 工程问题是 36 套同时使用时，相近文件大小会否对应相近 GPU 成本。用种子 43，固定 6×6 平面图集，同分辨率比较统一 128、优化 BC、原分辨率 BC、QAT4、BCF 和预览 Auto。每轮随机顺序，预热，GPU 计时查询中位数和 P95，记录实现与原始数据。另以独立进程逐步增加常驻纹理副本，用 [DXGI 的进程本地显存 CurrentUsage](https://learn.microsoft.com/en-us/windows/win32/api/dxgi1_4/ns-dxgi1_4-dxgi_query_video_memory_info) 观察分配粒度。给出测量边界和驱动噪声，禁止直接从文件大小推算进程显存。若设备无法可靠测量则保留失败记录。
5. 不把分辨率、文件大小、实际分配显存、运行时间相互替代。该基线不覆盖混合 BC 格式、离线联合优化、MipMap、视距和真实场景遮挡。样本少，材料族内可能相关，区间仅为描述性结果。
