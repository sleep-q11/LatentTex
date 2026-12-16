# 2M-A · 六套原生 4K 的场景驻留实验

**问题**　在维持高分辨率颜色、法线和标准过滤的条件下，可以通过神经解码省下一组材质参数贴图，且保持近景质量吗？

沿用 [2L Film](../2l_film/README.md) 的六个镜头与所有灯光。测试原生 DDS 槽 2、3、8、19、51、115，其余 30 套固定为 2L 的 256² 转换输入。每级从源 DDS 相应级别转换 RGB、法线 XY、ARM，遮阳棚槽 2 的高光源为 32² 常数，不计为 4K 参数贴图。参考使用转换后的 8 位通道。源已经过 BC7，无法评估美术母版损失。

- 常规对照只用 ISPC Texture Compressor 的 BC7 basic / BC5 / BC7 basic。保留所有 Mip，另用跳过最高一级和两级的 2K、1K 作分辨率参照，不专门优化传统编码器。
- 探索实验：保留相同 4K BC 颜色和法线，学习每材质一张 512² 单通道特征及小型 MLP，结合采样到的颜色和法线预测材质参数。训练与 GLSL 均访问 Mip。对常数材质直接保留原 BC。区分神经方案与不读取特征的网络消融。主检验为带特征的方案相对常规 4K BC。无额外素材或新依赖。
- 门槛同时考核部署贴图与权重减小至少 20%，独立进程整场景 DXGI 用量下降至少 100 MiB（两轮反序），六镜头可见测试区等权 PSNR 相对参考较 BC4K 损失不超过 0.5 dB，GPU 时间中位数增加不超过 1 ms。另报 FLIP、SSIM、覆盖、负结果。遮罩取参考的六槽可见像素，大小不一致时报告。内部 4K、1080p 输出。计时随机种子 2026，训练 43。内存测试只装一个方案。训练不使用镜头得分。
- 借鉴 [Weinreich 等](https://arxiv.org/abs/2311.16121)、[Ubisoft 的硬件过滤与跨 Mip 训练](https://www.ubisoft.com/en-us/studio/laforge/news/415slmB3ZGzv8d2LhO9QT/shipping-neural-texture-compression-in-assassins-creed-mirage)、[NVIDIA 材质随机访问](https://research.nvidia.com/publication/2023-08_random-access-neural-compression-material-textures)、[RTXNTC](https://github.com/NVIDIA-RTX/RTXNTC)。这是针对本组材质的部分通道神经压缩实验，不代表完整 NTC 复现。资源授权见 [2L](../2l/CREDITS.md)。
