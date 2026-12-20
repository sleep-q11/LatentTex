# 2L · Bistro 跨资产验证

冻结于查看新材质得分之前。只评估既有算法的迁移与工程部署，不声称创新。[2K 协议](../2k/PROTOCOL.md) 与 2def3fe 的求解器、成本表、网络、FP32 步数、文件限制、4 张预览、8 张测试条件、主预算 2048 KiB 和 9 个解码名额保持不变。保留三档预算和附加对照。每套材质单独拟合两种表示，种子 43，验证对象是分配方法在新资产上的表现。Auto 辅助对照取本次种子 43 首张预览最优神经包。

- 来源为 [Amazon Lumberyard Bistro, ORCA](https://developer.nvidia.com/orca/amazon-lumberyard-bistro) 和 [NVIDIA RTXGI Assets](https://github.com/NVIDIA-RTX/RTXGI-Assets/tree/main/Bistro)。按街角用途挑选 36 个有独立颜色资源、法线且不透明的槽位，见 scripts/bistro_data.py 中的 PANEL。共享部分法线或同一街区的材质有相关性，不能解释为 36 个独立场景。源 DDS 已使用 BC7。按 [Khronos 材质模型](https://github.com/KhronosGroup/glTF/tree/main/extensions/2.0/Archived/KHR_materials_pbrSpecularGlossiness)对漫反射和镜面颜色线性化、应用因子并近似转为金属度工作流，粗糙度取 1 减光泽，缺 AO 设 1。各组共用转换后的 256² 参考，非正方形贴图保留原 UV。只量化二次压缩相对该参考的损失。
- 主检验与 2K 相同。限 9 相比同预算纯 BC，平均 PSNR 提升至少 0.20 dB，配对重采样 95% 下界为正，均不超稳态显存上限，1080p 材质墙绘制中位数不超过 0.20 ms。保留负面结果，选型先提交再评测。
- 附加场景实验使用同一批选中包，在街口、露台、桌椅、店门、铺地和沿街机位比较。先用参考图确定相机坐标，再冻结机位。分别报告全画面和实际覆盖到的测试材质像素误差、着色时间和可见比例。独立固定的背景、几何和渲染目标另计。2 MiB 仅限 36 套测试材质的稳态分配，不是场景总量。
