"""
深度产业分析文章生成器

针对单条新闻，生成 800-1000 字的深度产业观点文章。
以新闻为切入点，重点分析未来趋势和产业发展方向。
"""
import json
import logging
from zhipuai import ZhipuAI

from .models import ArticleItem
from .config import ZHIPU_API_KEY, ZHIPU_MODEL

log = logging.getLogger(__name__)

ARTICLE_PROMPT = """你是资深科技产业分析师，擅长从新闻事件切入撰写深度产业观察。

## 任务
基于以下新闻，撰写一篇 **深度产业观点文章**。

- **字数**：严格 800-1000 字（建议 900 字左右，低于 800 字需重写）
- **风格**：专业但不晦涩，适合微信公众号阅读
- **定位**：以新闻为引子，**重点在产业趋势和未来方向**
- **内容**：要有干货，有数据支撑或逻辑推演，避免空泛表达

## 文章结构要求

1. **开篇**（~150 字）：从新闻事件切入，点明产业背景和意义
2. **产业纵深**（~300 字）：分析事件折射的产业趋势、行业格局变化
3. **未来展望**（~300 字）：预判技术/商业演变方向，指出机会与挑战
4. **结语**（~80 字）：总结核心观点，给出前瞻性判断

## 输出格式

返回纯 JSON（不要包含其他文字），格式如下：
{{
  "title": "文章标题（有信息量，含核心关键词，不超过 30 字）",
  "content": "文章正文，Markdown 格式，含 ## 二级标题分段。全文必须严格在 800-1000 字之间。"
}}

## 新闻素材

标题：{title}
来源：{source}
链接：{url}
摘要/正文：{content}"""


def generate_article(item: ArticleItem) -> dict:
    """根据单条新闻生成深度产业分析文章。

    Returns:
        dict: {"title": str, "content": str (markdown)}
    """
    client = ZhipuAI(api_key=ZHIPU_API_KEY)

    prompt = ARTICLE_PROMPT.format(
        title=item.title,
        source=item.source,
        url=item.url,
        content=(item.content or item.summary or "")[:2000],
    )

    log.info("🤖 生成深度文章: %s", item.title[:40])
    resp = client.chat.completions.create(
        model=ZHIPU_MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.7,
        response_format={"type": "json_object"},
    )

    raw = resp.choices[0].message.content
    log.info("✅ 文章生成完成 (%s 字符)", len(raw))

    try:
        article = json.loads(raw)
    except json.JSONDecodeError:
        start, end = raw.find("{"), raw.rfind("}") + 1
        article = json.loads(raw[start:end])

    # 校验字段
    article.setdefault("title", item.title[:30])
    article.setdefault("content", raw)
    # 清理多余 JSON 包裹
    if article["content"].startswith("```"):
        article["content"] = article["content"].strip("`").removeprefix("json").strip()
    return article
