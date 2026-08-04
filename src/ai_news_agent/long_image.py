"""
长图文生成器 —— Pillow 手绘排版

两种模式：
1. generate_long_image() — 传统文字排版（兼容旧格式）
2. generate_comic_long_image() — 画册式插图排版（新格式）
"""

import re
import logging
from datetime import datetime
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

log = logging.getLogger(__name__)

# ── 尺寸 ──
W = 750
PAD = 45
LH = 1.75

# ── 颜色 ──
G = (7, 193, 96)
G_DARK = (10, 46, 26)
G_MID = (18, 100, 56)
CARD = (244, 251, 246)
TXT = (42, 42, 42)
TXT_LIGHT = (120, 120, 120)
WHITE = (255, 255, 255)
QUOTE_C = (140, 140, 140)
DIM_BG = (0, 0, 0)  # 半透明遮罩底色

# ── 字体（跨平台） ──
import os as _os

def _find_font(bold: bool = False, light: bool = False, kai: bool = False) -> str:
    """跨平台字体查找：Windows 微软雅黑 → Linux 文泉驿 → macOS 苹方"""
    candidates = []
    if kai:
        candidates = [
            "C:/Windows/Fonts/simkai.ttf",
            "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",  # zenhei 接近楷体风格
            "/System/Library/Fonts/STKaiti.ttf",
        ]
    elif bold:
        candidates = [
            "C:/Windows/Fonts/msyhbd.ttc",
            "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",  # zenhei 较粗
            "/System/Library/Fonts/PingFang.ttc",
        ]
    elif light:
        candidates = [
            "C:/Windows/Fonts/msyhl.ttc",
            "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",  # microhei 较细
            "/System/Library/Fonts/PingFang.ttc",
        ]
    else:  # regular
        candidates = [
            "C:/Windows/Fonts/msyh.ttc",
            "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
            "/System/Library/Fonts/PingFang.ttc",
        ]
    for p in candidates:
        if _os.path.exists(p):
            return p
    return ""  # fallback to default

F_B = _find_font(bold=True)
F_R = _find_font()
F_L = _find_font(light=True)
F_K = _find_font(kai=True)


def _font(path: str, size: int) -> ImageFont.FreeTypeFont:
    if path and Path(path).exists():
        return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _wrap(text: str, font: ImageFont.FreeTypeFont, max_w: int, draw: ImageDraw.Draw) -> list:
    lines, cur = [], ""
    for ch in text:
        test = cur + ch
        bb = draw.textbbox((0, 0), test, font=font)
        if bb[2] - bb[0] <= max_w:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = ch
    if cur:
        lines.append(cur)
    return lines


def _text_height(text: str, font: ImageFont.FreeTypeFont, max_w: int, draw: ImageDraw.Draw) -> int:
    return len(_wrap(text, font, max_w, draw)) * int(font.size * LH)


# ═══════════════════════════ 画册式排版 ═══════════════════════════

def _load_and_fit(img_path: str | None, target_w: int, target_h: int) -> Image.Image | None:
    """加载图片并缩放/裁剪到目标尺寸。None 则返回纯色占位。"""
    if img_path and Path(img_path).exists():
        img = Image.open(img_path).convert("RGB")
        # 等比缩放填满宽度
        ratio = target_w / img.width
        new_h = int(img.height * ratio)
        img = img.resize((target_w, new_h), Image.LANCZOS)
        # 如果太高则裁剪中间部分
        if target_h and new_h > target_h:
            top = (new_h - target_h) // 2
            img = img.crop((0, top, target_w, top + target_h))
        return img
    return None


def _gradient_rect(draw: ImageDraw.Draw, x: int, y: int, w: int, h: int,
                   color_top: tuple, color_bot: tuple):
    """绘制垂直渐变矩形"""
    for i in range(h):
        t = i / max(h - 1, 1)
        r = int(color_top[0] + (color_bot[0] - color_top[0]) * t)
        g = int(color_top[1] + (color_bot[1] - color_top[1]) * t)
        b = int(color_top[2] + (color_bot[2] - color_top[2]) * t)
        draw.line([(x, y + i), (x + w, y + i)], fill=(r, g, b))


def _panel_cover(img: Image.Image, draw: ImageDraw.Draw, y: int,
                 title: str, description: str, minutes: int,
                 illustration: Image.Image | None) -> int:
    """封面 panel：全幅图 + 渐变遮罩 + 标题"""
    PH = 900  # 封面高度

    if illustration:
        ill = _load_and_fit(None, W, PH) if illustration is None else illustration
        # place illustration
        if illustration:
            ill = illustration.resize((W, PH), Image.LANCZOS)
        else:
            ill = Image.new("RGB", (W, PH), G_DARK)
        img.paste(ill, (0, y))
    else:
        _gradient_rect(draw, 0, y, W, PH, G_DARK, G_MID)

    # 底部渐变遮罩（从透明到深色）
    overlay = Image.new("RGBA", (W, 400), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    for i in range(400):
        alpha = int(180 * i / 400)
        od.line([(0, i), (W, i)], fill=(0, 0, 0, alpha))
    img.paste(overlay, (0, y + PH - 400), overlay)

    # 日期
    today = datetime.now().strftime("%Y.%m.%d")
    f_date = _font(F_L, 14)
    draw.text((50, y + 60), today, fill=(200, 200, 200), font=f_date)

    # 标题
    f_title = _font(F_B, 36)
    title_y = y + PH - 260
    lines = _wrap(title, f_title, W - 100, draw)
    for ln in lines:
        draw.text((50, title_y), ln, fill=WHITE, font=f_title)
        title_y += 52

    # 描述
    if description:
        f_desc = _font(F_R, 16)
        desc_y = title_y + 10
        desc_lines = _wrap(description, f_desc, W - 100, draw)
        for ln in desc_lines[:2]:
            draw.text((50, desc_y), ln, fill=(200, 200, 200), font=f_desc)
            desc_y += 28

    # 阅读时长
    badge = f"\u9605\u8bfb\u7ea6 {minutes} \u5206\u949f"
    f_bd = _font(F_R, 12)
    bb = draw.textbbox((0, 0), badge, font=f_bd)
    bw, bh = bb[2] - bb[0] + 28, 28
    by = y + PH - 70
    draw.rounded_rectangle([(50, by), (50 + bw, by + bh)], radius=14, fill=(255, 255, 255, 40))
    draw.text((64, by + 5), badge, fill=WHITE, font=f_bd)

    return y + PH


def _panel_scene(img: Image.Image, draw: ImageDraw.Draw, y: int,
                 text: str, illustration: Image.Image | None) -> int:
    """场景 panel：全幅图 + 底部文字遮罩"""
    PH = 650

    if illustration:
        ill = illustration.resize((W, PH), Image.LANCZOS)
        img.paste(ill, (0, y))
    else:
        # 占位纯色块
        colors = [(40, 60, 90), (30, 50, 70), (50, 40, 80), (20, 55, 65)]
        c = colors[hash(text) % len(colors)]
        draw.rectangle([(0, y), (W, y + PH)], fill=c)

    # 底部渐变遮罩
    overlay = Image.new("RGBA", (W, 280), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    for i in range(280):
        alpha = int(160 * i / 280)
        od.line([(0, i), (W, i)], fill=(0, 0, 0, alpha))
    img.paste(overlay, (0, y + PH - 280), overlay)

    # 文字
    f_txt = _font(F_R, 19)
    max_w = W - 100
    lines = _wrap(text, f_txt, max_w, draw)
    ty = y + PH - 120 - (len(lines) - 1) * 18
    for ln in lines:
        draw.text((50, ty), ln, fill=WHITE, font=f_txt)
        ty += 32

    return y + PH


def _panel_explain(img: Image.Image, draw: ImageDraw.Draw, y: int,
                   text: str, illustration: Image.Image | None) -> int:
    """科普 panel：上方插图 + 下方文字区"""
    ILL_H = 420

    if illustration:
        ill = illustration.resize((W, ILL_H), Image.LANCZOS)
        img.paste(ill, (0, y))
    else:
        draw.rectangle([(0, y), (W, y + ILL_H)], fill=(245, 248, 250))

    y += ILL_H

    # 文字区
    f_txt = _font(F_R, 17)
    max_w = W - 100
    lines = _wrap(text, f_txt, max_w, draw)
    text_h = len(lines) * 32 + 60

    # 白色背景
    draw.rectangle([(0, y), (W, y + text_h)], fill=WHITE)

    # 左侧绿色竖条
    draw.rectangle([(PAD, y + 18), (PAD + 4, y + text_h - 18)], fill=G)

    ty = y + 24
    for ln in lines:
        draw.text((PAD + 16, ty), ln, fill=TXT, font=f_txt)
        ty += 32

    return y + text_h


def _panel_data(img: Image.Image, draw: ImageDraw.Draw, y: int,
                text: str, illustration: Image.Image | None) -> int:
    """数据 panel：全幅图 + 大字居中数据"""
    PH = 550

    if illustration:
        ill = illustration.resize((W, PH), Image.LANCZOS)
        img.paste(ill, (0, y))
    else:
        draw.rectangle([(0, y), (W, y + PH)], fill=(25, 35, 55))

    # 半透明遮罩
    overlay = Image.new("RGBA", (W, PH), (0, 0, 0, 120))
    img.paste(overlay, (0, y), overlay)

    # 大字
    f_txt = _font(F_B, 28)
    max_w = W - 80
    lines = _wrap(text, f_txt, max_w, draw)
    th = len(lines) * 44
    ty = y + (PH - th) // 2
    for ln in lines:
        bb = draw.textbbox((0, 0), ln, font=f_txt)
        tw = bb[2] - bb[0]
        draw.text(((W - tw) // 2, ty), ln, fill=WHITE, font=f_txt)
        ty += 44

    # 底部装饰线
    draw.line([(W // 2 - 30, y + PH - 40), (W // 2 + 30, y + PH - 40)],
              fill=G, width=2)

    return y + PH


def _panel_insight(img: Image.Image, draw: ImageDraw.Draw, y: int,
                   text: str, illustration: Image.Image | None) -> int:
    """金句 panel：全幅图 + 大字 + 装饰引号"""
    PH = 500

    if illustration:
        ill = illustration.resize((W, PH), Image.LANCZOS)
        img.paste(ill, (0, y))
    else:
        draw.rectangle([(0, y), (W, y + PH)], fill=(20, 20, 30))

    # 深色遮罩
    overlay = Image.new("RGBA", (W, PH), (0, 0, 0, 140))
    img.paste(overlay, (0, y), overlay)

    # 装饰引号
    f_quote = _font(F_K, 72)
    draw.text((W // 2, y + 60), "\u201c", fill=(G[0], G[1], G[2], 80),
              font=f_quote, anchor="ma")

    # 正文
    f_txt = _font(F_B, 24)
    max_w = W - 120
    lines = _wrap(text, f_txt, max_w, draw)
    th = len(lines) * 38
    ty = y + (PH - th) // 2 + 10
    for ln in lines:
        bb = draw.textbbox((0, 0), ln, font=f_txt)
        tw = bb[2] - bb[0]
        draw.text(((W - tw) // 2, ty), ln, fill=WHITE, font=f_txt)
        ty += 38

    return y + PH


def _panel_transition(img: Image.Image, draw: ImageDraw.Draw, y: int,
                      text: str, illustration: Image.Image | None) -> int:
    """过渡 panel：插图 + 居中短文字"""
    PH = 400

    if illustration:
        ill = illustration.resize((W, PH), Image.LANCZOS)
        img.paste(ill, (0, y))
    else:
        draw.rectangle([(0, y), (W, y + PH)], fill=(30, 45, 65))

    # 轻遮罩
    overlay = Image.new("RGBA", (W, PH), (0, 0, 0, 80))
    img.paste(overlay, (0, y), overlay)

    # 文字
    f_txt = _font(F_R, 18)
    max_w = W - 120
    lines = _wrap(text, f_txt, max_w, draw)
    th = len(lines) * 30
    ty = y + (PH - th) // 2
    for ln in lines:
        bb = draw.textbbox((0, 0), ln, font=f_txt)
        tw = bb[2] - bb[0]
        draw.text(((W - tw) // 2, ty), ln, fill=(220, 220, 220), font=f_txt)
        ty += 30

    return y + PH


def _panel_close(img: Image.Image, draw: ImageDraw.Draw, y: int,
                 text: str, illustration: Image.Image | None,
                 account_name: str) -> int:
    """收尾 panel：插图 + 文字 + END + 来源"""
    PH = 600

    if illustration:
        ill = illustration.resize((W, PH), Image.LANCZOS)
        img.paste(ill, (0, y))
    else:
        _gradient_rect(draw, 0, y, W, PH, G_MID, G_DARK)

    # 底部渐变
    overlay = Image.new("RGBA", (W, 450), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    for i in range(450):
        alpha = int(160 * i / 450)
        od.line([(0, i), (W, i)], fill=(0, 0, 0, alpha))
    img.paste(overlay, (0, y + PH - 450), overlay)

    # 文字
    f_txt = _font(F_R, 18)
    max_w = W - 100
    lines = _wrap(text, f_txt, max_w, draw)
    ty = y + PH - 260
    for ln in lines:
        draw.text((50, ty), ln, fill=WHITE, font=f_txt)
        ty += 32

    # 分割线
    ty += 30
    draw.line([(W // 2 - 30, ty), (W // 2 + 30, ty)], fill=(180, 180, 180), width=1)

    # END
    ty += 24
    f_end = _font(F_L, 14)
    draw.text((W // 2, ty), "\u2014 END \u2014", fill=(180, 180, 180),
              font=f_end, anchor="ma")

    # 来源
    ty += 36
    f_info = _font(F_L, 13)
    draw.text((W // 2, ty), f"\u672c\u6587\u6765\u81ea {account_name}",
              fill=(160, 160, 160), font=f_info, anchor="ma")

    return y + PH


# panel type → render function
_PANEL_RENDERERS = {
    "scene": _panel_scene,
    "explain": _panel_explain,
    "data": _panel_data,
    "insight": _panel_insight,
    "transition": _panel_transition,
    "close": _panel_close,
}


def _rd(text: str) -> int:
    return max(1, round(len(re.sub(r'[#*>\-\[\]`\(\)\n\r\t\s]', '', text)) / 400))


def _count_panel_chars(panels: list) -> int:
    return sum(len(p.get("text", "")) for p in panels)


def generate_comic_long_image(
    panels: list,
    illustration_paths: list | None,
    output_path: str,
    account_name: str = "\u8d62\u5c0f\u516d",
    title: str = "",
    description: str = "",
) -> str:
    """
    生成画册式插图长图。

    Args:
        panels: [{"type": "scene|explain|data|insight|transition|close",
                   "text": "...", "visual": "..."}, ...]
        illustration_paths: 插图文件路径列表（与 panels 一一对应，None 表示缺失）
        output_path: 输出 PNG 路径
        account_name: 公众号名称
        title: 文章标题
        description: 文章简介

    Returns:
        生成的 PNG 文件路径
    """
    if illustration_paths is None:
        illustration_paths = [None] * len(panels)

    # 加载插图
    illustrations = []
    for i, p in enumerate(illustration_paths):
        if p and Path(p).exists():
            try:
                illustrations.append(Image.open(p).convert("RGB"))
            except Exception:
                log.warning("无法加载插图: %s", p)
                illustrations.append(None)
        else:
            illustrations.append(None)

    # ── 计算总高度 ──
    tmp = Image.new("RGB", (W, 100), WHITE)
    d = ImageDraw.Draw(tmp)

    panel_heights = {
        "cover": 900,
        "scene": 650,
        "explain": 420 + _text_height(panels[0].get("text", ""), _font(F_R, 17), W - 100, d) + 60 if panels else 500,
        "data": 550,
        "insight": 500,
        "transition": 400,
        "close": 600,
    }

    total_h = 0
    # cover
    total_h += panel_heights["cover"]
    # body panels
    for p in panels:
        ptype = p.get("type", "explain")
        if ptype == "explain":
            th = _text_height(p.get("text", ""), _font(F_R, 17), W - 100, d) + 60
            total_h += 420 + max(th, 80)
        else:
            total_h += panel_heights.get(ptype, 500)

    total_h += 40  # bottom padding

    # ── 绘制 ──
    img = Image.new("RGB", (W, total_h), WHITE)
    draw = ImageDraw.Draw(img)

    minutes = _rd("".join(p.get("text", "") for p in panels))

    # 封面
    y = _panel_cover(img, draw, 0, title, description, minutes, illustrations[0] if illustrations else None)

    # 正文 panels（跳过第一张图，已用于封面）
    for i, panel in enumerate(panels):
        ptype = panel.get("type", "explain")
        text = panel.get("text", "")
        ill = illustrations[i + 1] if i + 1 < len(illustrations) else None

        renderer = _PANEL_RENDERERS.get(ptype)
        if ptype == "close":
            y = renderer(img, draw, y, text, ill, account_name)
        elif renderer:
            y = renderer(img, draw, y, text, ill)
        else:
            y = _panel_explain(img, draw, y, text, ill)

    # 裁剪
    img = img.crop((0, 0, W, y + 20))

    # 保存
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(str(out), "PNG", optimize=True)
    log.info("\u2705 \u753b\u518c\u957f\u56fe\u5df2\u751f\u6210: %s (%dx%d)", output_path, img.width, img.height)
    return str(out)


# ═══════════════════════════ 兼容旧接口 ═══════════════════════════

def render_long_image_html(md_text: str, account_name: str = "\u8d62\u5c0f\u516d") -> str:
    return "<!-- \u957f\u56fe\u6587\u5df2\u8f6c\u4e3a PNG\uff0c\u8bf7\u4f7f\u7528 generate_long_image() -->"


def generate_long_image(md_text: str, output_path: str,
                        account_name: str = "\u8d62\u5c0f\u516d") -> str:
    """
    传统文字排版长图（兼容旧格式）。
    """
    from .long_image_legacy import generate_long_image as _legacy
    return _legacy(md_text, output_path, account_name)
