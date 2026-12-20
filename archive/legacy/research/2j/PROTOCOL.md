# 2J · 固定材质内容后，资源布局能解释多少显存差距？

2H 观察到全神经 Auto 与优化 BC 的 GPU 有效字节只差 24 B，但每 36 套的 DXGI 增量相差约 0.57 MiB。这里给两者同等的合并机会。[Khronos EXT_texture_array](https://registry.khronos.org/OpenGL/extensions/EXT/EXT_texture_array.txt) 规定同尺寸、同格式分层及层间不混合的采样行为。沿用 [ARB_bindless_texture](https://registry.khronos.org/OpenGL/extensions/ARB/ARB_bindless_texture.txt)、[2H 实现](../2h/README.md) 和 [DXGI 本地 CurrentUsage](https://learn.microsoft.com/en-us/windows/win32/api/dxgi1_4/ns-dxgi1_4-dxgi_query_video_memory_info)。这是工程对照实验。

- 主假设是按格式与尺寸分组后，优化 BC 与全神经 Auto 的平均显存差距绝对值缩小至少一半。令 D 为优化 BC 减 Auto 的每组增量。比较 |D数组| 和 |D独立|。如果独立差值为零，该检验无定义。不将差异直接归因于具体驱动机制。
- 沿用 2H 的 36 套材质、种子 43、LOD0、6×6 满屏、同一解码器与光照。只换内存布局，不缩图、不重压、不加边框、不去重。对照优化 BC、全神经 Auto、混合与统一 128 BC。独立布局用原生 2H。数组布局在同一着色器族内按格式、边长合并，包含层号与句柄开销。记录对象数、存储字节、GPU 有效字节和 DXGI 增量。数组合并范围限于每组 36 套。
- 有效性要求各方法两种布局在三种光向、每格 256² 的 8 位 RGB 输出逐像素相同，单独检查 1080p。失败时保留记录、排除错误结果。计时采用同一进程、预热 1.5 s，随机种子 2026、60 轮、每轮 4 次绘制，记录 720p、1080p、1440p 的中位数、P95 与同轮配对差。GPU 查询不含 CPU 上传和资源加载。
- 显存测量每条件各两次新进程，第二轮反序。每次采集 0、1、2、5、9、17、33 组累计分配，同一着色程序共享。DXGI 主指标采用 (33 组 − 1 组)/32，另报首次加载和各阶段值。重复副本用于放大分配信号，不当作独立内容样本。报告两次原始差异。单机器、单驱动、单一组大小，不能从本实验推断其他平台的物理页大小、通用压缩率或完整游戏帧率。
- 若任一实现无画质变化但显存或时间变差，保留该结果。默认路径不因一次测试自动切换。
