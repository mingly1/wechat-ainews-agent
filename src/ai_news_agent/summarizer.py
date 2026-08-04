import os
import json
from openai import OpenAI

from .models import ArticleItem
from .config import ZHIPU_API_KEY, ZHIPU_MODEL, NVIDIA_API_KEY, NVIDIA_BASE_URL, NVIDIA_MODEL

# 使用智谱或 NVIDIA API，可通过 .env 中的 USE_NVIDIA_API 开关切换
USE_NVIDIA_API = os.getenv("USE_NVIDIA_API", "false").lower() == "true"

if USE_NVIDIA_API:
    client = OpenAI(base_url=NVIDIA_BASE_URL, api_key=NVIDIA_API_KEY)
    MODEL_NAME = NVIDIA_MODEL
else:
    from zhipuai import ZhipuAI
    client = ZhipuAI(api_key=ZHIPU_API_KEY)
    MODEL_NAME = ZHIPU_MODEL

SUMMARY_PROMPT = """你是资深科技编辑。请基于以下新闻列表，生成结构化简报，严格输出 JSON：
{{
  "headline": "今日一句话头条（≤20字）",
  "briefing": "<200字整体概述>",
  "articles": [
    {{"title": "...", "summary": "<80字摘要>", "sentiment": "正面/负面/中性"}}
  ],
  "hot_keywords": ["关键词1", "关键词2"]
}}

新闻列表：
{news_text}
"""

def build_news_text(items: list[ArticleItem], top_n: int = 8) -> str:
    lines = []
    for i, it in enumerate(items[:top_n], 1):
        body = (it.content or it.summary)[:500]
        lines.append(f"{i}. 【{it.source}】{it.title}\n   摘要：{it.summary[:100]}\n   正文：{body}\n")
    return "\n".join(lines)

def generate_briefing(items: list[ArticleItem], top_n: int = 8) -> dict:
    news_text = build_news_text(items, top_n)
    prompt = SUMMARY_PROMPT.format(news_text=news_text)
    resp = client.chat.completions.create(
        model=MODEL_NAME,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.4,
        response_format={"type": "json_object"},
    )
    content = resp.choices[0].message.content
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        start, end = content.find("{"), content.rfind("}") + 1
        return json.loads(content[start:end])