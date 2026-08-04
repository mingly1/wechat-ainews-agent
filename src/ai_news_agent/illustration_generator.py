"""
AI 插图生成器

为画册式文章的每个 panel 生成真实插图。
支持多种后端，按优先级自动切换：
1. Pollinations.ai（免费、无认证、Python 可用）
2. ZhipuAI CogView-3（已配置的 API key）
3. ImageGen 占位（手动补充）
"""

import os
import time
import logging
import requests
import urllib.parse
from pathlib import Path

log = logging.getLogger(__name__)

# ── 后端配置 ──
POLLINATIONS_BASE = "https://image.pollinations.ai/prompt"
# 画册面板为横向 (宽高比约 1.5:1 ~ 2:1)，使用宽幅生图减少裁剪损失
POLLINATIONS_WIDTH = 1280
POLLINATIONS_HEIGHT = 768


# ── prompt 增强 ──

def _enhance_prompt(visual: str, panel_type: str, chinese_text: str = "") -> str:
    """根据 panel 类型和中文原文增强 prompt，确保图文一致。

    核心策略：
    1. 从中文文案中提取关键视觉元素补充到英文 prompt
    2. 按 panel 类型追加风格指令
    3. 过滤已有修饰词避免重复
    """
    # 类型专用风格后缀
    style_suffixes = {
        "scene":      ", cinematic composition, rich atmospheric lighting, strong sense of place and mood, highly detailed, 4K quality",
        "explain":    ", clean educational illustration, clear visual metaphor, modern editorial style, subtle gradients, easy to understand at a glance",
        "data":       ", bold infographic style, striking data visualization, high contrast, impactful graphic design, dramatic presentation",
        "insight":    ", minimalist poster design, elegant typography, dramatic negative space, dark sophisticated background, gallery quality",
        "transition": ", abstract atmospheric, soft focus, ethereal mood, gentle color transitions, cinematic",
        "close":      ", poetic and contemplative, soft emotional lighting, fine art photography quality, warm nostalgic tones, story ending feel",
    }

    # 从中文文本提取关键意象词，注入到英文 prompt 中增强上下文
    chinese_hints = _extract_visual_hints(chinese_text)

    prompt = visual.strip()

    # 如果已经有风格关键词，不要重复追加
    style_keywords = ["cinematic", "illustration", "infographic", "comic style",
                      "editorial photography", "surreal", "cyberpunk", "minimalist",
                      "hand-drawn", "4k", "quality", "detailed"]
    has_style = any(kw in prompt.lower() for kw in style_keywords)

    suffix = style_suffixes.get(panel_type, "")
    if not has_style:
        prompt = prompt + suffix

    # 注入中文文案的视觉提示（帮助 AI 理解中文语境）
    if chinese_hints:
        prompt = f"[Context: {chinese_hints}] {prompt}"

    return prompt


def _extract_visual_hints(text: str) -> str:
    """从中文文案中提取关键的视觉提示词，用于增强英文 prompt 的语境理解。

    提取规则：
    - 中国地名 → 保留拼音
    - 文化意象 → 翻译为核心名词
    - 动作/情绪 → 转为简短英文关键词
    - 数字/对比 → 保留
    """
    if not text or not text.strip():
        return ""

    import re
    hints = []

    # 中国地名提取
    places = {
        "黄浦江": "Huangpu River", "北京": "Beijing", "上海": "Shanghai",
        "深圳": "Shenzhen", "杭州": "Hangzhou", "旧金山": "San Francisco",
        "硅谷": "Silicon Valley", "纳斯达克": "NASDAQ",
        "三环": "Beijing 3rd Ring Road", "陆家嘴": "Lujiazui",
    }
    for cn, en in places.items():
        if cn in text:
            hints.append(en)

    # 文化意象
    culture = {
        "风火轮": "mythical Wind Fire Wheels (flaming)",
        "相亲": "Chinese matchmaking scene",
        "敲钟": "bell ringing ceremony",
        "红包": "red envelope",
        "烧钱": "burning money",
        "背书": "memorizing by rote",
        "全班第一": "top student in class",
        "素颜": "bare face without makeup",
        "砸锅卖铁": "selling everything to invest",
    }
    for cn, en in culture.items():
        if cn in text:
            hints.append(en)

    # 数字冲击
    nums = re.findall(r'(\d+[万亿千百]*[美元块张])', text)
    if nums:
        hints.append(f"visualizing: {', '.join(nums[:2])}")

    # 核心动作/情绪词
    emotions = {
        "焦虑": "anxiety", "恐惧": "fear", "兴奋": "excitement",
        "无奈": "helplessness", "期待": "anticipation", "震撼": "shock",
        "孤独": "loneliness", "愤怒": "anger",
        "狂奔": "running wildly", "猛踩": "stomping hard",
        "自言自语": "talking to itself", "消失": "vanishing",
    }
    for cn, en in emotions.items():
        if cn in text:
            hints.append(en)

    return ", ".join(hints) if hints else ""


# ── Pollinations.ai ──

def _pollinations_url(prompt: str, seed: int = 0) -> str:
    """构建 Pollinations.ai 图片 URL。"""
    encoded = urllib.parse.quote(prompt)
    return (
        f"{POLLINATIONS_BASE}/{encoded}?"
        f"width={POLLINATIONS_WIDTH}&height={POLLINATIONS_HEIGHT}"
        f"&nologo=true&seed={seed}&enhance=true"
    )


def _generate_with_pollinations(prompt: str, seed: int = 0, retries: int = 2) -> bytes | None:
    """用 Pollinations.ai 生成单张图片，返回二进制数据。支持重试。"""
    url = _pollinations_url(prompt, seed)
    for attempt in range(retries + 1):
        try:
            resp = requests.get(url, timeout=90)
            resp.raise_for_status()
            ctype = resp.headers.get("content-type", "")
            if "image" in ctype and len(resp.content) > 1000:
                return resp.content
            log.warning("Pollinations 返回非图片: %s, %d bytes", ctype, len(resp.content))
        except Exception as e:
            if attempt < retries:
                log.debug("Pollinations 第 %d 次失败，%d秒后重试: %s", attempt + 1, 3, e)
                time.sleep(3)
            else:
                log.error("Pollinations 请求失败（%d次重试后）: %s", retries, e)
    return None


# ── ZhipuAI CogView-3 ──

def _generate_with_cogview(prompt: str) -> bytes | None:
    """用 ZhipuAI CogView-3 生成单张图片，返回二进制数据。"""
    try:
        from .config import ZHIPU_API_KEY
        from zhipuai import ZhipuAI
        client = ZhipuAI(api_key=ZHIPU_API_KEY)
        resp = client.images.generations(
            model="cogview-3",
            prompt=prompt,
            size="1024x1024",
        )
        if not (resp and resp.data and resp.data[0].url):
            return None
        url = resp.data[0].url
        r = requests.get(url, timeout=60)
        r.raise_for_status()
        return r.content
    except Exception as e:
        log.warning("CogView 失败，回退到 Pollinations: %s", e)
        return None


# ── 核心生成函数 ──

def _generate_image(prompt: str, seed: int = 0) -> bytes | None:
    """生成单张图片，优先用 Pollinations，失败回退。"""
    # 先试 Pollinations（免费、快、可靠）
    data = _generate_with_pollinations(prompt, seed)
    if data:
        return data

    # 回退 CogView
    data = _generate_with_cogview(prompt)
    if data:
        return data

    return None


# ── 公开接口 ──

def generate_illustrations(
    panels: list,
    article_dir: str,
    skip_existing: bool = True,
    rate_limit_sec: float = 1.0,
    max_workers: int = 4,
) -> list:
    """为所有 panel 生成插图（并行）。

    Args:
        panels: [{"type": str, "text": str, "visual": str}, ...]
        article_dir: 图片保存目录
        skip_existing: 已存在的图片是否跳过
        rate_limit_sec: 保留参数，并行模式下不使用全局延迟
        max_workers: 并行生成线程数（默认 4）

    Returns:
        插图文件路径列表（与 panels 一一对应，失败的为 None）
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed

    os.makedirs(article_dir, exist_ok=True)
    total = len(panels)
    paths: list[str | None] = [None] * total

    # 第一轮：跳过已存在 + 筛出需要生成的 panel
    to_generate = []  # [(index, panel), ...]
    for i, panel in enumerate(panels):
        visual = panel.get("visual", "")
        img_path = os.path.join(article_dir, f"panel_{i:02d}.png")

        if skip_existing and os.path.exists(img_path) and os.path.getsize(img_path) > 1000:
            log.info("✅ Panel %d/%d 已存在，跳过", i + 1, total)
            paths[i] = img_path
            continue

        if not visual or not visual.strip():
            log.warning("⚠️ Panel %d 缺少 visual 描述，使用占位", i)
            continue

        to_generate.append((i, panel))

    if not to_generate:
        log.info("📊 插图生成完成: %d/%d 成功（全部跳过）", sum(1 for p in paths if p), total)
        return paths

    log.info("🎨 开始并行生成 %d/%d 张插图（%d 线程）...",
             len(to_generate), total, min(max_workers, len(to_generate)))

    def _gen_one(idx: int, panel: dict) -> tuple[int, str | None]:
        """单个 panel 的生成任务（线程内执行）"""
        visual = panel.get("visual", "")
        ptype = panel.get("type", "explain")
        enhanced = _enhance_prompt(visual, ptype, panel.get("text", ""))
        log.info("🎨 生成插图 %d/%d [%s]: %s...",
                 idx + 1, total, ptype, enhanced[:80])

        data = _generate_image(enhanced, seed=idx * 42)
        if data:
            img_path = os.path.join(article_dir, f"panel_{idx:02d}.png")
            with open(img_path, "wb") as f:
                f.write(data)
            log.info("✅ Panel %d 插图完成", idx)
            return (idx, img_path)
        else:
            log.warning("❌ Panel %d 插图失败，将使用占位色块", idx)
            return (idx, None)

    # 并行生成
    workers = min(max_workers, len(to_generate))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(_gen_one, idx, panel): idx for idx, panel in to_generate}
        for fut in as_completed(futures):
            idx, result = fut.result()
            paths[idx] = result

    success = sum(1 for p in paths if p)
    log.info("📊 插图生成完成: %d/%d 成功", success, total)
    return paths


def collect_illustration_paths(article_dir: str, panel_count: int) -> list:
    """收集已生成的插图路径列表。

    Args:
        article_dir: 图片目录
        panel_count: panel 数量

    Returns:
        路径列表，缺失的为 None
    """
    paths = []
    for i in range(panel_count):
        img_path = os.path.join(article_dir, f"panel_{i:02d}.png")
        if os.path.exists(img_path) and os.path.getsize(img_path) > 1000:
            paths.append(img_path)
        else:
            paths.append(None)
    return paths
