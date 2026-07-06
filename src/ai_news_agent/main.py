import json
import logging
import re
from datetime import datetime
from apscheduler.schedulers.blocking import BlockingScheduler

from .config import DATA_DIR, FEISHU_ENABLED
from .fetcher import fetch_all_sources, enrich_content
from .processor import run_pipeline, extract_keywords
from .summarizer import generate_briefing
from .converter import render_markdown, render_article_markdown
from .article_writer import generate_article
from .cover_generator import generate_cover
from .wechat_publisher import WeChatPublisher
if FEISHU_ENABLED:
    from .feishu_reader import FeishuReader

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)

def job():
    log.info("🚀 启动 AI 资讯早报任务")
    try:
        # ── 1. 采集 ──────────────────────────────────────
        if FEISHU_ENABLED:
            log.info("📡 使用飞书数据源")
            reader = FeishuReader()
            items = reader.fetch_selected_news()
            for it in items:
                it.title = re.sub(r"<[^>]+>", "", it.title or "")
                it.summary = re.sub(r"<[^>]+>", "", it.summary or "")
        else:
            log.info("📡 使用 RSS 数据源（降级）")
            items = fetch_all_sources()
            items = enrich_content(items, top_n=10)
            if not items:
                log.warning("未抓取到数据，请检查 RSS 源")
                return
            items = run_pipeline(items)
            if not items:
                log.warning("关键词过滤后为空")
                return

        if not items:
            log.warning("没有待处理的新闻")
            return

        today = datetime.now().strftime("%Y%m%d")
        publisher = WeChatPublisher()

        # ── 2. 深度文章模式（飞书数据，每条新闻独立成篇） ──
        if FEISHU_ENABLED:
            log.info("✍️ 深度文章模式：为 %s 条新闻分别撰写产业分析", len(items))
            for item in items:
                article = generate_article(item)
                article_md = render_article_markdown(
                    article,
                    source_name=item.source,
                    source_url=item.url,
                )
                # 保存
                safe_id = re.sub(r"[\\/:*?\"<>|]", "", item.id)[:12]
                file_stem = f"article_{today}_{safe_id}"
                (DATA_DIR / f"{file_stem}.md").write_text(article_md, encoding="utf-8")
                (DATA_DIR / f"{file_stem}.json").write_text(
                    json.dumps(article, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                # 发布到微信（使用动态生成的封面图）
                cover_path = generate_cover(
                    title=article.get("title", item.title),
                    source=item.source,
                )
                publisher.create_draft(
                    title=article.get("title", item.title)[:32],
                    md_content=article_md,
                    digest=article.get("content", "")[:120],
                    cover_path=cover_path,
                )
                log.info("✅ 已发布: %s", article.get("title", "")[:40])
            log.info("✅ 全部深度文章发布完成（%s 篇）", len(items))

        # ── 3. 汇总简报模式（RSS 降级，多条汇总一篇） ──
        else:
            kws = extract_keywords(items, top_k=15)
            briefing = generate_briefing(items, top_n=8)
            briefing["hot_keywords"] = [w for w, _ in kws[:10]]
            article_md = render_markdown(briefing)
            (DATA_DIR / f"article_{today}.md").write_text(article_md, encoding="utf-8")
            (DATA_DIR / f"briefing_{today}.json").write_text(
                json.dumps(briefing, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            publisher.create_draft(
                title=briefing.get("headline", f"AI 资讯早报 {today}")[:32],
                md_content=article_md,
                digest=briefing.get("briefing", ""),
            )
            log.info("✅ 简报发布完成")
    except Exception as e:
        log.exception(f"❌ 任务失败: {e}")

def main():
    job()  # 启动立即执行一次
    scheduler = BlockingScheduler(timezone="Asia/Shanghai")
    scheduler.add_job(job, "cron", hour=8, minute=0)
    log.info("📅 已注册定时任务：每日 08:00 自动执行")
    scheduler.start()

if __name__ == "__main__":
    main()