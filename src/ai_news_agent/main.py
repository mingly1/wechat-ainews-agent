import json
import logging
import os
import re
from datetime import datetime
from apscheduler.schedulers.blocking import BlockingScheduler
import requests

from .config import DATA_DIR, FEISHU_ENABLED, FEISHU_MAX_DAYS
from .fetcher import fetch_all_sources, enrich_content
from .processor import run_pipeline, extract_keywords
from .summarizer import generate_briefing
from .converter import render_markdown, render_article_markdown
from .article_writer import generate_article, generate_visual_article, panels_to_markdown
from .article_quality import check_article_quality, print_quality_report
from .cover_generator import generate_cover
from .long_image import generate_long_image, generate_comic_long_image
from .illustration_generator import generate_illustrations
from .wechat_publisher import WeChatPublisher
from .published_tracker import PublishedTracker
if FEISHU_ENABLED:
    from .feishu_reader import FeishuReader

# 是否启用画册式视觉文章（AI 插图 + 画册排版）
VISUAL_ARTICLE_MODE = os.getenv("VISUAL_ARTICLE_MODE", "true").lower() == "true"
# 是否自动为每篇文章生成 AI 插图（可关闭以节省生成时间）
GENERATE_ILLUSTRATIONS = os.getenv("GENERATE_ILLUSTRATIONS", "true").lower() == "true"

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)

def job():
    log.info("🚀 启动 AI 资讯早报任务")

    # 检测公网 IPv4（方便核对微信公众号 IP 白名单）
    for ip_service in ("https://checkip.amazonaws.com", "https://api.ipify.org", "https://ipv4.icanhazip.com"):
        try:
            ip = requests.get(ip_service, timeout=5).text.strip()
            if ip:
                log.info("🌐 本机公网 IP: %s（如微信提示 IP 不在白名单，请将此 IP 添加到公众号后台）", ip)
                break
        except Exception:
            continue
    else:
        log.warning("⚠️ 无法检测本机公网 IP，请在命令行执行: curl -s checkip.amazonaws.com")

    tracker = PublishedTracker()
    tracker.cleanup()  # 每月清理一次过期记录

    try:
        # ── 1. 采集 ──────────────────────────────────────
        if FEISHU_ENABLED:
            log.info("📡 使用飞书数据源（仅最近 %s 天）", FEISHU_MAX_DAYS)
            reader = FeishuReader()
            items = reader.fetch_selected_news(max_records=2000, max_days=FEISHU_MAX_DAYS)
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
            # 过滤已发布的新闻
            new_items = []
            for item in items:
                if tracker.is_published(item.url):
                    log.info("⏭️ 跳过（已发布）: %s", item.title[:40])
                else:
                    new_items.append(item)

            if not new_items:
                log.info("✅ 所有新闻均已发布过，无需重复发布")
                return

            log.info("✍️ 深度文章模式：为 %s 条新新闻分别撰写产业分析（已跳过 %s 条已发布）",
                     len(new_items), len(items) - len(new_items))
            for item in new_items:
                if VISUAL_ARTICLE_MODE:
                    # ── 画册式视觉文章（新版） ──
                    article = generate_visual_article(item)
                    article_md = panels_to_markdown(article)

                    # 质量检测（画册格式专用评分）
                    quality_report = check_article_quality(
                        title=article.get("title", item.title),
                        content=article_md,
                        panels=article.get("panels", []),
                    )
                    print_quality_report(quality_report)
                    if not quality_report.passed:
                        log.warning("⚠️ 文章质量低于 60 分，建议人工检查后再发布")
                    if quality_report.total_score < 40:
                        log.error("❌ 文章质量严重不达标（%s 分），跳过发布", quality_report.total_score)
                        continue

                    # 保存
                    safe_id = re.sub(r'[\\/:*?"<>|]', "", item.id)[:12]
                    file_stem = f"article_{today}_{safe_id}"
                    article_dir = DATA_DIR / f"{file_stem}"
                    article_dir.mkdir(exist_ok=True)

                    (DATA_DIR / f"{file_stem}.md").write_text(article_md, encoding="utf-8")
                    (DATA_DIR / f"{file_stem}.json").write_text(
                        json.dumps(article, ensure_ascii=False, indent=2), encoding="utf-8"
                    )

                    # 生成长图文（画册式）
                    long_img_path = str(DATA_DIR / f"{file_stem}_long.png")
                    try:
                        # 自动生成 AI 插图（Pollinations.ai 免费）
                        if GENERATE_ILLUSTRATIONS:
                            log.info("🎨 开始为 %d 个 panel 生成 AI 插图...", len(article["panels"]))
                            ill_paths = generate_illustrations(
                                panels=article["panels"],
                                article_dir=str(article_dir),
                                rate_limit_sec=1.0,
                            )
                        else:
                            ill_paths = None

                        generate_comic_long_image(
                            panels=article["panels"],
                            illustration_paths=ill_paths,
                            output_path=long_img_path,
                            account_name="嬴小六",
                            title=article.get("title", ""),
                            description=article.get("description", ""),
                        )
                        log.info("📸 画册长图已生成: %s", file_stem)
                    except Exception as e:
                        log.warning("⚠️ 画册长图生成失败（不影响发布）: %s", e)

                else:
                    # ── 传统文章（旧版） ──
                    article = generate_article(item)

                    # ── 质量检测 ──
                    quality_report = check_article_quality(
                        title=article.get("title", item.title),
                        content=article.get("content", ""),
                    )
                    print_quality_report(quality_report)
                    if not quality_report.passed:
                        log.warning("⚠️ 文章质量低于 60 分，建议人工检查后再发布")
                    if quality_report.total_score < 40:
                        log.error("❌ 文章质量严重不达标（%s 分），跳过发布", quality_report.total_score)
                        continue

                    article_md = render_article_markdown(
                        article,
                        source_name=item.source,
                        source_url=item.url,
                    )
                    # 保存
                    safe_id = re.sub(r'[\\/:*?"<>|]', "", item.id)[:12]
                    file_stem = f"article_{today}_{safe_id}"
                    (DATA_DIR / f"{file_stem}.md").write_text(article_md, encoding="utf-8")
                    (DATA_DIR / f"{file_stem}.json").write_text(
                        json.dumps(article, ensure_ascii=False, indent=2), encoding="utf-8"
                    )
                    # 生成长图文
                    long_img_path = str(DATA_DIR / f"{file_stem}_long.png")
                    try:
                        generate_long_image(article_md, long_img_path, account_name="嬴小六")
                        log.info("📸 长图文已生成: %s", file_stem)
                    except Exception as e:
                        log.warning("⚠️ 长图文生成失败（不影响发布）: %s", e)

                # 发布到微信（共用）
                first_visual = ""
                if article.get("panels"):
                    first_visual = article["panels"][0].get("visual", "")

                cover_path = generate_cover(
                    title=article.get("title", item.title),
                    source=item.source,
                    visual=first_visual,
                )
                draft_media_id = publisher.create_draft(
                    title=article.get("title", item.title)[:32],
                    md_content=article_md,
                    digest=(article.get("content", "")[:120] if not VISUAL_ARTICLE_MODE
                            else article.get("description", "")[:120]),
                    cover_path=cover_path,
                    long_image_path=long_img_path if VISUAL_ARTICLE_MODE else "",
                )
                # 标记已发布
                tracker.mark_published(item.url, article.get("title", item.title), draft_media_id)
                log.info("✅ 已发布: %s", article.get("title", "")[:40])
            log.info("✅ 全部深度文章发布完成（%s 篇）", len(new_items))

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

    # CI / GitHub Actions 模式：只跑一次就退出，不启动阻塞调度器
    if os.getenv("RUN_ONCE", "").lower() in ("1", "true", "yes"):
        log.info("🏁 RUN_ONCE 模式，执行完毕，退出")
        return

    scheduler = BlockingScheduler(timezone="Asia/Shanghai")
    scheduler.add_job(job, "cron", hour=8, minute=0)
    log.info("📅 已注册定时任务：每日 08:00 自动执行")
    scheduler.start()

if __name__ == "__main__":
    main()