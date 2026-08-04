"""
微信公众号封面图生成器

为每篇文章动态生成带标题的主题化封面图（900×500 像素），
优先使用 AI 根据文章首屏视觉描述生成独特背景，失败时回退到品牌渐变模板。
"""
import io
import logging
import os
import time
import urllib.parse
from datetime import datetime
from pathlib import Path
from typing import Optional

import requests
from PIL import Image, ImageDraw, ImageFont

from .config import BASE_DIR

log = logging.getLogger(__name__)

# 公众号封面推荐尺寸
COVER_WIDTH = 900
COVER_HEIGHT = 500

# 品牌配色
COLOR_PRIMARY = (26, 35, 53)        # 主背景深蓝灰
COLOR_SECONDARY = (33, 150, 243)    # 强调蓝色
COLOR_ACCENT = (7, 193, 96)         # 微信绿 #07C160
COLOR_TEXT_MAIN = (255, 255, 255)   # 标题白色
COLOR_TEXT_SUB = (200, 210, 220)    # 副文本浅灰

# 缓存字体路径
_FONT_CACHE: dict[str, Optional[ImageFont.FreeTypeFont]] = {}


def _get_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    """获取字体（带缓存），Windows 优先用微软雅黑"""
    key = f"{'bold' if bold else 'regular'}_{size}"
    if key in _FONT_CACHE:
        return _FONT_CACHE[key] or ImageFont.load_default()

    candidates = [
        "C:/Windows/Fonts/msyhbd.ttc" if bold else "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/simhei.ttf",
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/System/Library/Fonts/PingFang.ttc",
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


def _draw_text_with_shadow(
    draw: ImageDraw,
    pos: tuple[int, int],
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: tuple,
    shadow: tuple = (0, 0, 0, 160),
    offset: int = 2,
    stroke_width: int = 3,
):
    """绘制带描边+阴影的文字，提升在复杂背景上的可读性"""
    x, y = pos
    # 外层描边
    for dx in range(-stroke_width, stroke_width + 1):
        for dy in range(-stroke_width, stroke_width + 1):
            if dx == 0 and dy == 0:
                continue
            draw.text((x + dx, y + dy), text, font=font, fill=(0, 0, 0))
    # 阴影
    draw.text((x + offset, y + offset), text, font=font, fill=(0, 0, 0, 180))
    # 主文字
    draw.text((x, y), text, font=font, fill=fill)


def _build_cover_prompt(title: str, visual: str = "") -> str:
    """为封面背景图构建 Pollinations prompt。

    封面图需要：构图横向、主体偏一侧（给标题留空）、色调统一、高级感。
    """
    base = "Wide cinematic cover image for a WeChat tech editorial article"
    style = (
        "editorial photography style, atmospheric lighting, clean composition, "
        "one-third negative space for text overlay, cohesive color palette, "
        "high-end magazine cover aesthetic, no text, no watermark, 4K quality"
    )

    # 从标题提取核心意象
    title_hint = f"theme: {title}"

    # 如果有 panel 视觉描述，提取核心场景名词（不要整段复制，避免污染构图）
    visual_hint = ""
    if visual:
        # 取前 120 个字符已经足够描述主体
        visual_core = visual.strip()[:120].strip(",.")
        visual_hint = f", scene: {visual_core}"

    prompt = f"{base}, {title_hint}{visual_hint}, {style}"
    return prompt


def _generate_ai_background(
    title: str,
    visual: str = "",
    width: int = COVER_WIDTH,
    height: int = COVER_HEIGHT,
    max_retries: int = 2,
) -> Optional[Image.Image]:
    """调用 Pollinations.ai 生成封面背景图，失败返回 None。"""
    prompt = _build_cover_prompt(title, visual)
    encoded = urllib.parse.quote(prompt)
    url = (
        f"https://image.pollinations.ai/prompt/{encoded}?"
        f"width={width}&height={height}&nologo=true&seed={abs(hash(title)) % 10000}"
        f"&enhance=true&negative_prompt=text,watermark,logo,ui,interface,button"
    )

    for attempt in range(max_retries):
        try:
            log.info("🎨 生成 AI 封面背景 (尝试 %d/%d)...", attempt + 1, max_retries)
            resp = requests.get(url, timeout=90)
            resp.raise_for_status()
            ctype = resp.headers.get("content-type", "")
            if "image" not in ctype or len(resp.content) < 1000:
                log.warning("Pollinations 返回非图片: %s, %d bytes", ctype, len(resp.content))
                continue
            bg = Image.open(io.BytesIO(resp.content)).convert("RGB")
            # 确保尺寸正确
            if bg.size != (width, height):
                bg = bg.resize((width, height), Image.LANCZOS)
            log.info("✅ AI 封面背景生成成功")
            return bg
        except Exception as e:
            log.warning("⚠️ AI 封面背景生成失败: %s", e)
            if attempt < max_retries - 1:
                time.sleep(1.5)
    return None


def _draw_fallback_background(width: int, height: int) -> Image.Image:
    """绘制品牌渐变 fallback 背景"""
    img = Image.new("RGB", (width, height), COLOR_PRIMARY)
    draw = ImageDraw.Draw(img)
    for y in range(height):
        t = y / height
        r = int(COLOR_PRIMARY[0] * (1 - t) + 20 * t)
        g = int(COLOR_PRIMARY[1] * (1 - t) + 25 * t)
        b = int(COLOR_PRIMARY[2] * (1 - t) + 50 * t)
        draw.line([(0, y), (width, y)], fill=(r, g, b))
    return img


def _apply_text_safe_overlay(img: Image.Image) -> Image.Image:
    """在图片下半部分叠加深色渐变，确保白色标题可读"""
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    width, height = img.size

    # 从 35% 高度处开始渐变加深到底部
    for y in range(int(height * 0.35), height):
        t = (y - height * 0.35) / (height * 0.65)
        alpha = int(40 + 160 * t)  # 40 ~ 200
        odraw.line([(0, y), (width, y)], fill=(0, 0, 0, alpha))

    # 顶部也轻微压暗，突出品牌栏
    for y in range(0, int(height * 0.18)):
        t = 1 - (y / (height * 0.18))
        alpha = int(80 * t)
        odraw.line([(0, y), (width, y)], fill=(0, 0, 0, alpha))

    return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")


def _draw_brand_bar(draw: ImageDraw, width: int):
    """顶部品牌标识条"""
    font_brand = _get_font(15, bold=True)
    # 微信绿小圆点
    draw.ellipse([28, 32, 36, 40], fill=COLOR_ACCENT)
    draw.text((44, 28), "AI 每日观察", fill=COLOR_TEXT_MAIN, font=font_brand)
    # 装饰短线
    draw.rectangle([44, 52, 140, 54], fill=COLOR_ACCENT)


def generate_cover(
    title: str,
    source: str = "",
    output_path: str | Path = "",
    date_str: str = "",
    visual: str = "",
    use_ai_background: bool = True,
) -> str:
    """生成单篇公众号封面图。

    Args:
        title: 文章标题（自动换行）
        source: 来源名称（底部显示）
        output_path: 输出路径，为空自动生成到 data/covers/
        date_str: 日期字符串，为空使用当天
        visual: 首屏/主题视觉描述，用于生成 AI 背景；为空则使用 fallback 渐变
        use_ai_background: 是否尝试 AI 生成背景

    Returns:
        生成的图片文件路径
    """
    width, height = COVER_WIDTH, COVER_HEIGHT

    # ── 1. 准备背景 ──
    img: Image.Image
    used_ai = False
    if use_ai_background and visual:
        bg = _generate_ai_background(title, visual, width, height)
        if bg:
            img = bg
            used_ai = True
        else:
            log.info("🖼️ 使用 fallback 渐变封面")
            img = _draw_fallback_background(width, height)
    else:
        img = _draw_fallback_background(width, height)

    # ── 2. 压暗处理，保证文字可读 ──
    img = _apply_text_safe_overlay(img)
    draw = ImageDraw.Draw(img)

    # ── 3. 品牌栏 ──
    _draw_brand_bar(draw, width)

    # ── 4. 标题（居中偏下，自动换行，最多 3 行） ──
    font_title = _get_font(42, bold=True)
    max_text_width = width - 80
    title_lines = _wrap_text(title, font_title, max_text_width)[:3]

    line_height = 58
    total_height = len(title_lines) * line_height
    # 标题放在垂直中心偏下一点，避开顶部品牌栏
    start_y = int(height * 0.52) - (total_height // 2)

    for i, line in enumerate(title_lines):
        bbox = font_title.getbbox(line)
        line_w = bbox[2] - bbox[0] if bbox else 0
        x = (width - line_w) // 2
        _draw_text_with_shadow(
            draw, (x, start_y + i * line_height), line,
            font_title, COLOR_TEXT_MAIN, stroke_width=4,
        )

    # ── 5. 底部信息 ──
    date_str = date_str or datetime.now().strftime("%Y-%m-%d")
    font_info = _get_font(15, bold=False)
    footer_parts = [f"{date_str}"]
    if source:
        footer_parts.insert(0, f"来源：{source}")
    footer_text = "  |  ".join(footer_parts)

    bbox = font_info.getbbox(footer_text)
    footer_w = bbox[2] - bbox[0] if bbox else 0
    draw.text(((width - footer_w) // 2, height - 50),
              footer_text, fill=COLOR_TEXT_SUB, font=font_info)

    # ── 6. 保存 ──
    if not output_path:
        covers_dir = Path(BASE_DIR) / "data" / "covers"
        covers_dir.mkdir(parents=True, exist_ok=True)
        safe_name = title.strip()[:20].replace("/", "_").replace("\\", "_")
        timestamp = datetime.now().strftime("%H%M%S")
        suffix = "_ai" if used_ai else "_fallback"
        output_path = str(covers_dir / f"cover_{timestamp}_{safe_name}{suffix}.jpg")

    img.save(output_path, "JPEG", quality=92, optimize=True)
    log.info("🖼️ 封面图已生成 (%s): %s",
             "AI背景" if used_ai else "渐变背景", output_path)
    return str(output_path)


# 兼容旧调用：保留原始纯渐变封面入口
def generate_fallback_cover(
    title: str,
    source: str = "",
    output_path: str | Path = "",
    date_str: str = "",
) -> str:
    """生成纯渐变 fallback 封面（旧版行为）"""
    return generate_cover(
        title=title,
        source=source,
        output_path=output_path,
        date_str=date_str,
        visual="",
        use_ai_background=False,
    )

