# 2L Film · 预先约定

研究问题：改变光照与视角后，冻结的 2L 混合分配在降低预算时是否仍能优于更高预算的优化 BC？

- 主检验 mix_1792 对 bc_2048。36 材质两次独立 DXGI 稳态增量均须更低，六镜头等权平均可见材质 PSNR 须更高、LDR-FLIP 须更低。逐镜头报告，包括反例。辅助指标 SSIM、全屏 PSNR、GPU 耗时。不给肉眼偏好或统计显著性下结论。
- 探索性对照：1792 / 2048 / 2304 KiB 每档的 bc、mix、open，含同上限对照。无重新训练或按镜头重新分配。沿用 2L 的独立进程重复分配读数与首载读数，另记本次共享资源成本。禁止用文件大小代替显存。
- 先只看原图调整镜头，夜景街角、入口、车身，日景露台、桌椅、侧街，共六张。固定相机、光照、色调映射和采样，3840×2160 内部渲染到 1920×1080。参考为同一 256² 输入。材质遮罩取每个输出像素固定一个子样本的 ID。FLIP 使用 67 ppd，SSIM 仅统计完整覆盖窗口。局部展示按固定网格找相对参考的均方误差改善和退步最大处，禁止把极值当整体效果。
- GPU 时间包括场景绘制与后处理，不含读取、写盘、评估、交互 UI 和静态阴影预计算。预热后固定种子 2026 打乱顺序。报告原始测量，注明资源同时在场与单路径预算的区别。
- 工程实现，沿用 2K 解码器。参考 [GGX](https://learnopengl.com/PBR/Lighting)、[HDR 光晕](https://learnopengl.com/Advanced-Lighting/Bloom)、[屏幕空间遮蔽](https://learnopengl.com/Advanced-Lighting/SSAO)、[FLIP](https://research.nvidia.com/publication/2020-07_flip-difference-evaluator-alternating-images)。非路径追踪或论文复现。场景与署名见 [2L](../2l/CREDITS.md)。
