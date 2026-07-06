"""
微信公众号封面图生成器

为每篇文章动态生成带标题的封面图（900×500 像素），
代替静态 cover.jpg 文件。
"""
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Optional

from PIL import Image, ImageDraw, ImageFont

from .config import BASE_DIR

log = logging.getLogger(__name__)

# 公众号封面推荐尺寸
COVER_WIDTH = 900
COVER_HEIGHT = 500

# 配色方案（深色科技风）
COLOR_PRIMARY = (26, 35, 53)      # 主背景深蓝灰
COLOR_SECONDARY = (33, 150, 243)  # 强调蓝色
COLOR_ACCENT = (0, 230, 118)      # 绿色点缀
COLOR_TEXT_MAIN = (255, 255, 255)  # 标题白色
COLOR_TEXT_SUB = (180, 190, 200)   # 副文本灰色
COLOR_DIVIDER = (60, 70, 90)       # 分割线

# 缓存字体路径
_FONT_CACHE: dict[str, Optional[ImageFont.FreeTypeFont]] = {}


def _get_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    """获取字体（带缓存），Windows 优先用微软雅黑"""
    key = f"{'bold' if bold else 'regular'}_{size}"
    if key in _FONT_CACHE:
        return _FONT_CACHE[key] or ImageFont.load_default()

    # 中文字体搜索路径（Windows / Linux / macOS）
    candidates = [
        # Windows
        "C:/Windows/Fonts/msyhbd.ttc" if bold else "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/simhei.ttf",
        "C:/Windows/Fonts/STHUPO.TTF",
        # Linux (Ubuntu GitHub Actions, 通过 apt install fonts-wqy-microhei 安装)
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",
        # macOS
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/STHeiti Light.ttc",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                font = ImageFont.truetype(path, size)
                _FONT_CACHE[key] = font
                return font
            except Exception:
                continue
    _FONT_CACHE[key] = None
    return ImageFont.load_default()


def _draw_gradient(draw: ImageDraw, width: int, height: int):
    """绘制从上到下的渐变背景"""
    for y in range(height):
        t = y / height
        r = int(COLOR_PRIMARY[0] * (1 - t) + 20 * t)
        g = int(COLOR_PRIMARY[1] * (1 - t) + 25 * t)
        b = int(COLOR_PRIMARY[2] * (1 - t) + 50 * t)
        draw.line([(0, y), (width, y)], fill=(r, g, b))


def _draw_decorations(draw: ImageDraw, width: int, height: int):
    """绘制装饰元素（科技感线条/圆点）"""
    # 左上角蓝色渐变条
    for i in range(4):
        x = 30 + i * 3
        draw.rectangle([x, 30, x + 2, 80], fill=COLOR_SECONDARY)
    # 右下角装饰圆点
    for cx, cy, r in [(width - 60, height - 60, 25),
                       (width - 40, height - 40, 12)]:
        draw.ellipse([cx - r, cy - r, cx + r, cy + r],
                     fill=(*COLOR_SECONDARY[:3], 30) if hasattr(draw, 'ellipse') else None)
    # 简单绘制半透明圆
    alpha_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    alpha_draw = ImageDraw.Draw(alpha_layer)
    alpha_draw.ellipse([width - 120, height - 120, width - 20, height - 20],
                       fill=(*COLOR_SECONDARY[:3], 20))
    # 由于 ImageDraw 不支持直接 alpha，我们用 Image.blend 的方式
    # 简化：画浅色圆代替
    draw.ellipse([width - 100, height - 100, width - 30, height - 30],
                 fill=(40, 50, 70))
    draw.ellipse([width - 70, height - 70, width - 50, height - 50],
                 fill=(50, 60, 80))


def _wrap_text(text: str, font: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    """将文本按最大宽度换行，返回行列表"""
    lines = []
    current = ""
    for char in text:
        test_line = current + char
        bbox = font.getbbox(test_line)
        if bbox and bbox[2] - bbox[0] > max_width:
            lines.append(current)
            current = char
        else:
            current = test_line
    if current:
        lines.append(current)
    return lines if lines else [text]


def generate_cover(
    title: str,
    source: str = "",
    output_path: str | Path = "",
    date_str: str = "",
) -> str:
    """生成单篇公众号封面图。

    Args:
        title: 文章标题（将自动换行显示）
        source: 来源名称（显示在底部）
        output_path: 输出路径，为空则自动生成到 data/covers/
        date_str: 日期字符串，为空使用当天

    Returns:
        生成的图片文件路径
    """
    width, height = COVER_WIDTH, COVER_HEIGHT

    # ── 创建画布 ──
    img = Image.new("RGB", (width, height), COLOR_PRIMARY)
    draw = ImageDraw.Draw(img)

    # ── 渐变背景 ──
    _draw_gradient(draw, width, height)

    # ── 装饰元素 ──
    _draw_decorations(draw, width, height)

    # ── 顶部品牌条 ──
    font_brand = _get_font(14, bold=False)
    brand_text = "AI 产业观察"
    draw.text((30, 35), brand_text, fill=COLOR_SECONDARY, font=font_brand)

    # ── 下部分割线 ──
    draw.rectangle([30, 65, 180, 67], fill=COLOR_SECONDARY)

    # ── 标题（居中，自动换行） ──
    font_title = _get_font(38, bold=True)
    max_text_width = width - 80  # 左右各 40px 边距
    title_lines = _wrap_text(title, font_title, max_text_width)
    # 最多显示 3 行
    title_lines = title_lines[:3]

    # 计算标题起始 Y（垂直居中，考虑行高）
    line_height = 52
    total_height = len(title_lines) * line_height
    start_y = (height - total_height) // 2 - 20

    for i, line in enumerate(title_lines):
        bbox = font_title.getbbox(line)
        line_w = bbox[2] - bbox[0] if bbox else 0
        x = (width - line_w) // 2
        draw.text((x, start_y + i * line_height), line,
                  fill=COLOR_TEXT_MAIN, font=font_title)

    # ── 底部信息 ──
    date_str = date_str or datetime.now().strftime("%Y-%m-%d")
    font_info = _get_font(16, bold=False)

    if source:
        footer_text = f"来源：{source}  |  {date_str}"
    else:
        footer_text = date_str

    bbox = font_info.getbbox(footer_text)
    footer_w = bbox[2] - bbox[0] if bbox else 0
    draw.text(((width - footer_w) // 2, height - 45),
              footer_text, fill=COLOR_TEXT_SUB, font=font_info)

    # ── 保存 ──
    if not output_path:
        covers_dir = Path(BASE_DIR) / "data" / "covers"
        covers_dir.mkdir(parents=True, exist_ok=True)
        safe_name = title.strip()[:20].replace("/", "_").replace("\\", "_")
        timestamp = datetime.now().strftime("%H%M%S")
        output_path = str(covers_dir / f"cover_{timestamp}_{safe_name}.jpg")

    img.save(output_path, "JPEG", quality=92)
    log.info("🖼️ 封面图已生成: %s", output_path)
    return output_path
