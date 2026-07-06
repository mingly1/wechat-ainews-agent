import re
import jieba
from collections import Counter
from .models import ArticleItem
from .config import KEYWORDS

STOPWORDS = set("的 了 在 是 我 有 和 就 不 人 都 一 上 也 很 到 说 要 去".split())

def deduplicate(items: list[ArticleItem]) -> list[ArticleItem]:
    seen, uniq = set(), []
    for it in items:
        if it.id not in seen and it.title:
            seen.add(it.id)
            uniq.append(it)
    return uniq

def clean_html(text: str) -> str:
    text = re.sub(r"<[^>]+>", "", text or "")
    return re.sub(r"\s+", " ", text).strip()

def filter_by_keyword(items: list[ArticleItem]) -> list[ArticleItem]:
    kept = []
    for it in items:
        hay = (it.title + it.summary).lower()
        if any(k.lower() in hay for k in KEYWORDS):
            kept.append(it)
    return kept

def extract_keywords(items: list[ArticleItem], top_k: int = 15) -> list[tuple]:
    words = []
    for it in items:
        for w in jieba.cut(it.title + " " + it.summary):
            if w not in STOPWORDS and len(w) > 1:
                words.append(w)
    return Counter(words).most_common(top_k)

def run_pipeline(items: list[ArticleItem]) -> list[ArticleItem]:
    items = [it for it in items if it.title]
    items = deduplicate(items)
    items = filter_by_keyword(items)
    for it in items:
        it.title = clean_html(it.title)
        it.summary = clean_html(it.summary)
    print(f"[处理] 保留 {len(items)} 条相关新闻")
    return items