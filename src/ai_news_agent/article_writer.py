"""
优美图文科普长文生成器

针对单条科技新闻，生成 2000-3000 字的深度科普说明长文。
风格：科学严谨 + 通俗易懂 + 优美文笔，适合微信公众号阅读。
"""

import os
import json
import logging
from openai import OpenAI

from .models import ArticleItem
from .config import ZHIPU_API_KEY, ZHIPU_MODEL, NVIDIA_API_KEY, NVIDIA_BASE_URL, NVIDIA_MODEL

# 使用智谱或 NVIDIA API
USE_NVIDIA_API = os.getenv("USE_NVIDIA_API", "false").lower() == "true"

log = logging.getLogger(__name__)

ARTICLE_PROMPT = """你是一位能用文字画画的科技作家——像局部气候调查组那样诗意，像混知那样风趣，像智族Lab那样接地气。
你写的东西不是"文章"，而是"一帧一帧翻过去的画册"——每一屏只讲一件事，配一幅图，翻到下一页才有新东西。

## 核心原则

- **一屏一个想法**：每个 panel 1-3 句话（30-80字），绝不多写
- **文风混合**：开头要有诗意的冲击力 → 中间用段子和比喻科普硬核概念 → 结尾回归情感温度
- **图为主，字为魂**：文字是点睛之笔，图是叙事主线
- **让读者有翻下去的欲望**：每个 panel 结尾要让人好奇"下一页是什么"


## 任务

基于以下新闻素材，创作一份**画册式 AI 科普内容**，输出 10-14 个 panel。


## Panel 类型与占比

你需要混合使用以下 6 种 panel 类型，按节奏穿插：

| 类型 | 作用 | 占比 |
|------|------|------|
| **scene** 场景画面 | 营造氛围、制造悬念、描绘画面 | 3-4 个 |
| **explain** 科普讲解 | 用比喻解释硬核概念，像混知那样 | 3-4 个 |
| **data** 数据冲击 | 用一个震撼数字或对比说话 | 1-2 个 |
| **insight** 洞察金句 | 一句独立成篇的锋利判断 | 1-2 个 |
| **transition** 过渡衔接 | 在话题转换时承上启下 | 1 个 |
| **close** 收尾升华 | 回扣开头，诗意的告别 | 1 个 |


## Panel 写作规范

### scene（场景画面）
用画面感极强的文字构建一个场景，让读者"看见"而不是"读到"。
- 可以使用拟声词、颜色、气味、动作
- 可以是虚构的比喻场景，也可以是真实的技术瞬间
- 示例风格：「硅谷的凌晨三点，服务器机房的蓝光比月光更亮。一台机器在自言自语。」

### explain（科普讲解）
把一个复杂的技术概念讲成段子。
- 用大白话比喻（别用技术术语解释技术术语）
- 可以用对话体、对比体、或者"你以为 vs 实际上"
- 自嘲式幽默优于说教式科普
- 示例风格：「大模型的训练，本质上就是让AI看了全网的小作文，然后学会了自己编。」

### data（数据冲击）
一个数字、一个对比、一个图表感的陈述。
- 不需要罗列数据，选最有冲击力的一个
- 用对比制造张力（"相当于XX个YY"）
- 示例风格：「它一天的训练成本，够在北京三环买一平米。」

### insight（洞察金句）
精炼到可以截图发朋友圈的一句话。
- 必须独立成句、有反差感
- 不是"我们从中可以学到什么"这种废话
- 示例风格：「烧钱是一种能力，但赚钱才是一种本事。」

### transition（过渡衔接）
1-2 句承上启下。
- 可以是一个提问、一个转折、一个"然而"
- 示例风格：「但故事到这里，才刚刚开始变复杂。」

### close（收尾升华）
回扣开头的意象，给读者余韵。
- 可以是开放式的，不一定要"总结全文"
- 示例风格：「雨还在下。但这一次，有人在造伞。」


## 配图描述（visual 字段）—— 🔑 这是最关键的字段

每个 panel 的 visual 字段直接决定插图质量。你必须做到**文案和画面高度统一**。

### 核心原则：视觉翻译
不要重新发明画面，而是**把中文文案里的关键意象翻译成英文视觉指令**。

步骤：
1. 从 text 中提取 1-2 个最有画面感的**具体意象**（人物、动作、物品、地点）
2. 确定这个意象的**视觉风格**（写实/漫画/插画/信息图/大幅海报）
3. 用英文描述这个意象的**完整画面**（构图、色彩、光线、情绪）
4. 决不能用"a person reading"这种万能占位符来敷衍

### 格式要求
- **英文撰写**，80-150 个单词（不能太少）
- **必须以 text 中的核心意象为视觉起点**，不能跑题
- 必须包含：具体的主体是什么、在做什么、什么环境、什么光线和色调
- 使用风格关键词：cinematic, illustration, infographic, comic style, editorial photography, surreal, cyberpunk, minimalist, hand-drawn
- 如果中文文案中有中国地名/文化元素（如"黄浦江""风火轮""相亲"），必须在英文中保留意象（如"Huangpu River""mythical Wind Fire Wheels""Chinese matchmaking ballroom"）

### ❌ 坏示例（不要这样写）
- 中文："往黄浦江里扔300万" → ❌ 英文："A scale with coins"（丢失了黄浦江的场景感）
- 中文："踩着风火轮冲向纳斯达克" → ❌ 英文："A robot running fast"（丢失了风火轮这个独特意象）
- 中文："像全班第一背书" → ❌ 英文："A student reading books"（丢失了"全班第一"和"金条"）

### ✅ 好示例（应该这样写）
- 中文："凌晨三点，服务器机房的蓝光比月光更亮。一台机器在自言自语。" → ✅ 英文："Cinematic wide shot inside a server room at 3am. Rows of server racks pulsing with intense blue LED light, illuminating the dark polished floor. In the center, one server rack has a glowing human-like mouth made of flickering LED patterns, as if whispering to itself. Speech-bubble-like light trails float upward. Cool blue tones with amber accent lights. Atmospheric cyberpunk noir aesthetic."
- 中文："那感觉就像往黄浦江里扔钱，连个水花都看不见。" → ✅ 英文："Editorial photography of the Huangpu River at dusk. Shanghai's Lujiazui skyline blurred in the background. A figure at the riverbank throwing stacks of yuan bills into the water, which vanish without splash. The river surface is dark and silent, swallowing everything. Cinematic composition, muted cool tones with golden skyline lights, melancholic and heavy atmosphere."
- 中文："隔壁村的Anthropic踩着风火轮冲向纳斯达克的敲钟台。" → ✅ 英文："Dynamic editorial illustration. A humanoid robot wearing business suit rides mythical Wind Fire Wheels blazing with flames, racing upward toward a giant golden NASDAQ bell suspended in the clouds. Motion blur, vibrant neon orange and electric blue, comic book style with speed lines, epic and triumphant."


## 完整叙事弧线

你的 panel 序列应该形成完整的情感弧线：
1. **冲击（panel 1-2）**：用画面砸开注意力 —— scene / data
2. **好奇（panel 3-4）**：抛出问题，制造悬念 —— explain / transition  
3. **恍然大悟（panel 5-8）**：段子式科普核心概念 —— explain / data / insight
4. **共鸣（panel 9-11）**：连接到读者关心的东西 —— scene / explain
5. **余韵（panel 12-14）**：收束、升华、让读者想转发 —— insight / close


## 输出格式

返回纯 JSON（不要包含任何其他文字），格式如下：
{{
  "title": "文章标题（有信息量和画面感，不是一个干巴巴的新闻标题，不超过25字）",
  "description": "一句话文章简介，用于社交分享，不超过50字",
  "panels": [
    {{
      "type": "scene",
      "text": "1-3句话的中文正文，30-80字",
      "visual": "英文配图描述，50-120词，含风格、色调、构图"
    }},
    ...
  ]
}}

要求：
- panels 数量：10-14 个
- 中文正文总字数：600-1000 字（不含 visual 描述）
- 每种 panel 类型至少出现 1 次
- visual 描述彼此之间要有风格变化，不要所有图都是同一种风格


## 新闻素材

标题：{title}
来源：{source}
链接：{url}
摘要/正文：{content}"""


def _get_client():
    """获取 LLM 客户端（每个调用重新创建，避免连接超时）"""
    if USE_NVIDIA_API:
        return OpenAI(base_url=NVIDIA_BASE_URL, api_key=NVIDIA_API_KEY), NVIDIA_MODEL
    else:
        from zhipuai import ZhipuAI
        return ZhipuAI(api_key=ZHIPU_API_KEY), ZHIPU_MODEL


def generate_article(item: ArticleItem) -> dict:
    """根据单条新闻生成优美图文科普长文。

    Returns:
        dict: {"title": str, "content": str (markdown)}
    """
    client, model_name = _get_client()

    prompt = ARTICLE_PROMPT.format(
        title=item.title,
        source=item.source,
        url=item.url,
        content=(item.content or item.summary or "")[:3000],
    )

    log.info("🤖 生成科普长文: %s", item.title[:50])

    resp = client.chat.completions.create(
        model=model_name,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.75,
        response_format={"type": "json_object"},
        stream=True,
        max_tokens=4096,
    )

    # 流式读取内容
    raw = ""
    for chunk in resp:
        if chunk.choices and chunk.choices[0].delta.content:
            raw += chunk.choices[0].delta.content

    log.info("✅ 科普长文生成完成 (%s 字符)", len(raw))

    try:
        article = json.loads(raw)
    except json.JSONDecodeError:
        start, end = raw.find("{"), raw.rfind("}") + 1
        article = json.loads(raw[start:end])

    # 校验字段
    article.setdefault("title", item.title[:28])
    article.setdefault("content", raw)

    # 清理多余 JSON 包裹
    if article["content"].startswith("```"):
        article["content"] = article["content"].strip("`").removeprefix("json").strip()

    # 内容长度校验
    content_len = len(article["content"])
    if content_len < 1500:
        log.warning("⚠️ 生成的文章偏短（%s 字符），可能缺少必要章节", content_len)
    elif content_len < 1800:
        log.warning("⚠️ 文章字数偏低（%s 字符），建议检查章节完整性", content_len)

    return article


# ---- 画册式视觉文章 Prompt ----

VISUAL_ARTICLE_PROMPT = """你是一位能用文字画画的科技作家——像局部气候调查组那样诗意，像混知那样风趣，像智族Lab那样接地气。
你写的东西不是"文章"，而是"一帧一帧翻过去的画册"——每一屏只讲一件事，配一幅图，翻到下一页才有新东西。

## 核心原则

- **一屏一个想法**：每个 panel 1-3 句话（30-80字），绝不多写
- **文风混合**：开头要有诗意的冲击力 → 中间用段子和比喻科普硬核概念 → 结尾回归情感温度
- **图为主，字为魂**：文字是点睛之笔，图是叙事主线
- **让读者有翻下去的欲望**：每个 panel 结尾要让人好奇"下一页是什么"


## 任务

基于以下新闻素材，创作一份**画册式 AI 科普内容**，输出 10-14 个 panel。


## Panel 类型与占比

你需要混合使用以下 6 种 panel 类型，按节奏穿插：

| 类型 | 作用 | 占比 |
|------|------|------|
| **scene** 场景画面 | 营造氛围、制造悬念、描绘画面 | 3-4 个 |
| **explain** 科普讲解 | 用比喻解释硬核概念，像混知那样 | 3-4 个 |
| **data** 数据冲击 | 用一个震撼数字或对比说话 | 1-2 个 |
| **insight** 洞察金句 | 一句独立成篇的锋利判断 | 1-2 个 |
| **transition** 过渡衔接 | 在话题转换时承上启下 | 1 个 |
| **close** 收尾升华 | 回扣开头，诗意的告别 | 1 个 |


## Panel 写作规范

### scene（场景画面）
用画面感极强的文字构建一个场景，让读者"看见"而不是"读到"。
- 可以使用拟声词、颜色、气味、动作
- 可以是虚构的比喻场景，也可以是真实的技术瞬间
- 示例风格：「硅谷的凌晨三点，服务器机房的蓝光比月光更亮。一台机器在自言自语。」

### explain（科普讲解）
把一个复杂的技术概念讲成段子。
- 用大白话比喻（别用技术术语解释技术术语）
- 可以用对话体、对比体、或者"你以为 vs 实际上"
- 自嘲式幽默优于说教式科普
- 示例风格：「大模型的训练，本质上就是让AI看了全网的小作文，然后学会了自己编。」

### data（数据冲击）
一个数字、一个对比、一个图表感的陈述。
- 不需要罗列数据，选最有冲击力的一个
- 用对比制造张力（"相当于XX个YY"）
- 示例风格：「它一天的训练成本，够在北京三环买一平米。」

### insight（洞察金句）
精炼到可以截图发朋友圈的一句话。
- 必须独立成句、有反差感
- 不是"我们从中可以学到什么"这种废话
- 示例风格：「烧钱是一种能力，但赚钱才是一种本事。」

### transition（过渡衔接）
1-2 句承上启下。
- 可以是一个提问、一个转折、一个"然而"
- 示例风格：「但故事到这里，才刚刚开始变复杂。」

### close（收尾升华）
回扣开头的意象，给读者余韵。
- 可以是开放式的，不一定要"总结全文"
- 示例风格：「雨还在下。但这一次，有人在造伞。」


## 配图描述（visual 字段）—— 🔑 这是最关键的字段

每个 panel 的 visual 字段直接决定插图质量。你必须做到**文案和画面高度统一**。

### 核心原则：视觉翻译
不要重新发明画面，而是**把中文文案里的关键意象翻译成英文视觉指令**。

步骤：
1. 从 text 中提取 1-2 个最有画面感的**具体意象**（人物、动作、物品、地点）
2. 确定这个意象的**视觉风格**（写实/漫画/插画/信息图/大幅海报）
3. 用英文描述这个意象的**完整画面**（构图、色彩、光线、情绪）
4. 决不能用"a person reading"这种万能占位符来敷衍

### 格式要求
- **英文撰写**，80-150 个单词（不能太少）
- **必须以 text 中的核心意象为视觉起点**，不能跑题
- 必须包含：具体的主体是什么、在做什么、什么环境、什么光线和色调
- 使用风格关键词：cinematic, illustration, infographic, comic style, editorial photography, surreal, cyberpunk, minimalist, hand-drawn
- 如果中文文案中有中国地名/文化元素（如"黄浦江""风火轮""相亲"），必须在英文中保留意象（如"Huangpu River""mythical Wind Fire Wheels""Chinese matchmaking ballroom"）

### ❌ 坏示例（不要这样写）
- 中文："往黄浦江里扔300万" → ❌ 英文："A scale with coins"（丢失了黄浦江的场景感）
- 中文："踩着风火轮冲向纳斯达克" → ❌ 英文："A robot running fast"（丢失了风火轮这个独特意象）
- 中文："像全班第一背书" → ❌ 英文："A student reading books"（丢失了"全班第一"和"金条"）

### ✅ 好示例（应该这样写）
- 中文："凌晨三点，服务器机房的蓝光比月光更亮。一台机器在自言自语。" → ✅ 英文："Cinematic wide shot inside a server room at 3am. Rows of server racks pulsing with intense blue LED light, illuminating the dark polished floor. In the center, one server rack has a glowing human-like mouth made of flickering LED patterns, as if whispering to itself. Speech-bubble-like light trails float upward. Cool blue tones with amber accent lights. Atmospheric cyberpunk noir aesthetic."
- 中文："那感觉就像往黄浦江里扔钱，连个水花都看不见。" → ✅ 英文："Editorial photography of the Huangpu River at dusk. Shanghai's Lujiazui skyline blurred in the background. A figure at the riverbank throwing stacks of yuan bills into the water, which vanish without splash. The river surface is dark and silent, swallowing everything. Cinematic composition, muted cool tones with golden skyline lights, melancholic and heavy atmosphere."
- 中文："隔壁村的Anthropic踩着风火轮冲向纳斯达克的敲钟台。" → ✅ 英文："Dynamic editorial illustration. A humanoid robot wearing business suit rides mythical Wind Fire Wheels blazing with flames, racing upward toward a giant golden NASDAQ bell suspended in the clouds. Motion blur, vibrant neon orange and electric blue, comic book style with speed lines, epic and triumphant."


## 完整叙事弧线

你的 panel 序列应该形成完整的情感弧线：
1. **冲击（panel 1-2）**：用画面砸开注意力 —— scene / data
2. **好奇（panel 3-4）**：抛出问题，制造悬念 —— explain / transition  
3. **恍然大悟（panel 5-8）**：段子式科普核心概念 —— explain / data / insight
4. **共鸣（panel 9-11）**：连接到读者关心的东西 —— scene / explain
5. **余韵（panel 12-14）**：收束、升华、让读者想转发 —— insight / close


## 输出格式

返回纯 JSON（不要包含任何其他文字），格式如下：
{{
  "title": "文章标题（有信息量和画面感，不是一个干巴巴的新闻标题，不超过25字）",
  "description": "一句话文章简介，用于社交分享，不超过50字",
  "panels": [
    {{
      "type": "scene",
      "text": "1-3句话的中文正文，30-80字",
      "visual": "英文配图描述，50-120词，含风格、色调、构图"
    }},
    ...
  ]
}}

要求：
- panels 数量：10-14 个
- 中文正文总字数：600-1000 字（不含 visual 描述）
- 每种 panel 类型至少出现 1 次
- visual 描述彼此之间要有风格变化，不要所有图都是同一种风格


## 新闻素材

标题：{title}
来源：{source}
链接：{url}
摘要/正文：{content}"""


def panels_to_markdown(article: dict) -> str:
    """将 panel 格式的文章转换为 Markdown，用于微信草稿发布。

    Args:
        article: {"title": str, "description": str, "panels": [{"type": str, "text": str}, ...]}

    Returns:
        Markdown 字符串
    """
    lines = [f"# {article.get('title', '')}", ""]
    if article.get("description"):
        lines.append(f"*{article['description']}*")
        lines.append("")

    for panel in article.get("panels", []):
        ptype = panel.get("type", "explain")
        text = panel.get("text", "")
        if not text:
            continue

        if ptype == "scene":
            lines.append(f"> {text}")
        elif ptype == "explain":
            lines.append(text)
        elif ptype == "data":
            lines.append(f"> **{text}**")
        elif ptype == "insight":
            lines.append(f"> 💡 {text}")
        elif ptype == "transition":
            lines.append(f"*{text}*")
        elif ptype == "close":
            lines.append(f"## {text}")
        lines.append("")

    return "\n".join(lines)


def generate_visual_article(item: ArticleItem) -> dict:
    """根据单条新闻生成画册式视觉文章（panel 格式）。

    Returns:
        dict: {"title": str, "description": str, "panels": [{"type": str, "text": str, "visual": str}]}
    """
    client, model_name = _get_client()

    prompt = VISUAL_ARTICLE_PROMPT.format(
        title=item.title,
        source=item.source,
        url=item.url,
        content=(item.content or item.summary or "")[:3000],
    )

    log.info("🎨 生成画册式视觉文章: %s", item.title[:50])

    resp = client.chat.completions.create(
        model=model_name,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.8,
        response_format={"type": "json_object"},
        stream=True,
        max_tokens=4096,
    )

    raw = ""
    for chunk in resp:
        if chunk.choices and chunk.choices[0].delta.content:
            raw += chunk.choices[0].delta.content

    log.info("✅ 画册式文章生成完成 (%s 字符, %s panels)",
             len(raw), raw.count('"type"'))

    try:
        article = json.loads(raw)
    except json.JSONDecodeError:
        start, end = raw.find("{"), raw.rfind("}") + 1
        article = json.loads(raw[start:end])

    # 校验字段
    article.setdefault("title", item.title[:25])
    article.setdefault("description", "")
    article.setdefault("panels", [])

    # 清理
    if isinstance(article.get("panels"), str):
        article["panels"] = json.loads(article["panels"])

    panels = article["panels"]
    valid_types = {"scene", "explain", "data", "insight", "transition", "close"}
    for p in panels:
        if p.get("type") not in valid_types:
            p["type"] = "explain"
        if not p.get("text"):
            p["text"] = "..."

    total_text = sum(len(p.get("text", "")) for p in panels)
    log.info("📊 画册统计: %d panels, %d 字正文", len(panels), total_text)

    return article
