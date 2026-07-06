import time
import random
import feedparser
from newspaper import Article
from datetime import datetime
from .models import ArticleItem
from .config import RSS_SOURCES

UA_POOL = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) NewsBot/1.0",
]

def get_rss_feed(url: str) -> list[ArticleItem]:
    feed = feedparser.parse(url)
    items = []
    for entry in feed.entries[:20]:
        items.append(ArticleItem(
            title=entry.get("title", "").strip(),
            url=entry.get("link", ""),
            source=feed.feed.get("title", url),
            summary=entry.get("summary", "")[:300],
            published=entry.get("published", ""),
            crawled_at=datetime.now().isoformat(),
        ))
    return items

def fetch_full_text(url: str) -> str:
    try:
        art = Article(url, language="zh")
        art.download()
        art.parse()
        return art.text[:3000]
    except Exception as e:
        print(f"[正文抽取失败] {url}: {e}")
        return ""

def fetch_all_sources() -> list[ArticleItem]:
    all_items = []
    for src in RSS_SOURCES:
        print(f"[RSS] 加载源: {src}")
        all_items.extend(get_rss_feed(src))
        time.sleep(random.uniform(1, 2))   # 礼貌延时
    print(f"[RSS] 共抓取 {len(all_items)} 条元数据")
    return all_items

def enrich_content(items: list[ArticleItem], top_n: int = 10) -> list[ArticleItem]:
    for it in items[:top_n]:
        if not it.content:
            it.content = fetch_full_text(it.url)
            time.sleep(0.5)
    return items