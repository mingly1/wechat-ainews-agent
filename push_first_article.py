"""只推送今天第一篇公众号稿子（完整流程：飞书采集 → LLM 画册文章 → AI 插图 → 长图 → 微信草稿）"""
import json
import logging
import os
import re
import sys
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)

from ai_news_agent.config import DATA_DIR
from ai_news_agent.feishu_reader import FeishuReader
from ai_news_agent.article_writer import generate_visual_article, panels_to_markdown
from ai_news_agent.article_quality import check_article_quality, print_quality_report
from ai_news_agent.cover_generator import generate_cover
from ai_news_agent.long_image import generate_comic_long_image
from ai_news_agent.illustration_generator import generate_illustrations
from ai_news_agent.wechat_publisher import WeChatPublisher
from ai_news_agent.published_tracker import PublishedTracker

def main():
    log.info("🚀 启动：推送今天第一篇公众号稿子")

    # 1. 从飞书采集新闻
    log.info("📡 从飞书多维表格采集新闻...")
    reader = FeishuReader()
    items = reader.fetch_selected_news(max_records=2000, max_days=2)
    for it in items:
        it.title = re.sub(r"<[^>]+>", "", it.title or "")
        it.summary = re.sub(r"<[^>]+>", "", it.summary or "")

    if not items:
        log.warning("❌ 飞书中没有待处理的新闻")
        return

    log.info("📋 共获取 %d 条新闻", len(items))

    # 2. 过滤已发布的
    tracker = PublishedTracker()
    tracker.cleanup()
    new_items = []
    for item in items:
        if tracker.is_published(item.url):
            log.info("⏭️ 跳过（已发布）: %s", item.title[:40])
        else:
            new_items.append(item)

    if not new_items:
        log.info("✅ 所有新闻均已发布过")
        return

    # 3. 只取第一条
    item = new_items[0]
    log.info("✍️ 准备撰写: %s", item.title[:60])
    log.info("   来源: %s | URL: %s", item.source, item.url[:80])

    # 4. 生成画册式文章
    log.info("🤖 调用 LLM 生成画册式文章...")
    article = generate_visual_article(item)
    article_md = panels_to_markdown(article)
    log.info("📝 文章生成完成: %s", article.get("title", "")[:40])
    log.info("   Panels: %d 个", len(article.get("panels", [])))

    # 5. 质量检测
    quality_report = check_article_quality(
        title=article.get("title", item.title),
        content=article_md,
    )
    print_quality_report(quality_report)
    if quality_report.total_score < 40:
        log.error("❌ 文章质量严重不达标（%s 分），跳过发布", quality_report.total_score)
        return

    # 6. 保存文章
    today = datetime.now().strftime("%Y%m%d")
    safe_id = re.sub(r'[\\/:*?"<>|]', "", item.id)[:12]
    file_stem = f"article_{today}_{safe_id}"
    article_dir = DATA_DIR / file_stem
    article_dir.mkdir(exist_ok=True)

    (DATA_DIR / f"{file_stem}.md").write_text(article_md, encoding="utf-8")
    (DATA_DIR / f"{file_stem}.json").write_text(
        json.dumps(article, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    log.info("💾 文章已保存: %s.json", file_stem)

    # 7. 生成 AI 插图
    log.info("🎨 开始为 %d 个 panel 生成 AI 插图（Pollinations.ai）...", len(article["panels"]))
    ill_paths = generate_illustrations(
        panels=article["panels"],
        article_dir=str(article_dir),
        rate_limit_sec=1.0,
    )
    success_count = sum(1 for p in ill_paths if p)
    log.info("🎨 插图生成完成: %d/%d 张成功", success_count, len(article["panels"]))

    # 8. 生成画册长图
    long_img_path = str(DATA_DIR / f"{file_stem}_long.png")
    try:
        generate_comic_long_image(
            panels=article["panels"],
            illustration_paths=ill_paths,
            output_path=long_img_path,
            account_name="嬴小六",
            title=article.get("title", ""),
            description=article.get("description", ""),
        )
        log.info("📸 画册长图已生成: %s", long_img_path)
    except Exception as e:
        log.warning("⚠️ 画册长图生成失败（不影响发布）: %s", e)

    # 9. 生成封面 + 发布到微信草稿箱
    log.info("📤 开始推送到微信公众号草稿箱...")
    publisher = WeChatPublisher()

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
        digest=article.get("description", "")[:120],
        cover_path=cover_path,
        long_image_path=long_img_path,
    )

    # 10. 标记已发布
    tracker.mark_published(item.url, article.get("title", item.title), draft_media_id)

    log.info("🎉 发布成功！")
    log.info("   标题: %s", article.get("title", "")[:50])
    log.info("   草稿 media_id: %s", draft_media_id)
    log.info("   文章文件: data/%s.json", file_stem)
    log.info("   长图文件: data/%s_long.png", file_stem)

if __name__ == "__main__":
    main()
