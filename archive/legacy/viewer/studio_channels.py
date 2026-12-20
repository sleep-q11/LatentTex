"""Presentation board for the three encoder inputs and eight effective channels."""
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

from scripts.studio_job import inputs

ROWS = (
    ("颜色贴图", "Diffuse", ("红色", "绿色", "蓝色"), "#57e2bd"),
    ("法线贴图", "Normal", ("法线 X", "法线 Y"), "#89b5ff"),
    ("参数贴图", "ARM", ("环境遮蔽", "粗糙度", "金属度"), "#ffbf74"),
)


def decompose(folder, weights, side=512):
    """Preserve absolute intensities, including constant AO and metallic maps."""
    if len(weights) != 8:
        raise ValueError("需要 8 个通道权重")
    result = []
    values = iter(weights)
    for path, (_, _, names, _) in zip(inputs(folder), ROWS):
        with Image.open(path) as src:
            rgb = src.convert("RGB")
            rgb.thumbnail((side, side), Image.Resampling.BOX)
        channels = [(rgb.getchannel(i), next(values)) for i in range(len(names))]
        result.append((rgb, channels))
    return result


@lru_cache(maxsize=32)
def font(size, bold=False):
    return ImageFont.truetype("msyhbd.ttc" if bold else "msyh.ttc", size)


def board(rows, name, resolution, size=(1920, 1080)):
    """Draw at presentation resolution with a layout matching the window aspect."""
    w, h = size
    canvas = Image.new("RGB", size, "#11151c")
    draw = ImageDraw.Draw(canvas)
    white, muted = "#f2f6ff", "#b9c5d6"
    gap = 16
    col = (w - 5*gap) // 4
    height = (h - 180) // 3
    side = min(height-66, col-20)

    def text(x, y, value, px=24, color=white, bold=False, anchor="lm"):
        draw.text((x, y), value, font=font(px, bold), fill=color, anchor=anchor)

    text(gap, 40, "通道分解", 40, white, True)
    text(208, 43, f"{name[:20]}   /   {resolution}²", 27, muted)
    text(w-gap, 42, "智能权重   /   LatentTex Studio", 26, "#57e2bd", True, "rm")
    for j, title in enumerate(("原始贴图", "R   /   红通道", "G   /   绿通道", "B   /   蓝通道")):
        text(gap+j*(col+gap)+col//2, 100, title, 24, muted, True, "mm")

    for i, ((original, channels), (title, key, names, color)) in enumerate(zip(rows, ROWS)):
        y = 130+i*(height+gap)
        for j in range(1+len(channels)):
            x = gap+j*(col+gap)
            cx = x+col//2
            draw.rounded_rectangle((x,y,x+col,y+height), 14, "#1d2531" if j else "#253242")
            image = original if not j else channels[j-1][0]
            canvas.paste(image.resize((side,side), Image.Resampling.LANCZOS), (cx-side//2,y+12))
            base = y+height-29
            if j == 0:
                text(cx, base, f"{title}   {key}", 25, color, True, "mm")
            else:
                value = channels[j-1][1]
                text(cx-12, base, names[j-1], 25, white, False, "rm")
                text(cx+12, base, f"× {value:.3f}", 26, color, True)
    return canvas
