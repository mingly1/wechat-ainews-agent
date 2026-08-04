"""续跑：补全剩余插图 → 合成长图 → 发布到微信草稿箱"""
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
from ai_news_agent.article_writer import panels_to_markdown
from ai_news_agent.cover_generator import generate_cover
from ai_news_agent.long_image import generate_comic_long_image
from ai_news_agent.illustration_generator import generate_illustrations, collect_illustration_paths
from ai_news_agent.wechat_publisher import WeChatPublisher
from ai_news_agent.published_tracker import PublishedTracker

def main():
    # 找到今天的文章
    import glob
    jsons = sorted(glob.glob(str(DATA_DIR / "article_20260804_*.json")))
    if not jsons:
        log.error("❌ 找不到今天的文章 JSON")
        return

    json_path = jsons[0]
    article_dir = json_path.replace(".json", "")
    file_stem = os.path.basename(json_path).replace(".json", "")

    log.info("📄 加载文章: %s", json_path)
    with open(json_path, encoding="utf-8") as f:
        article = json.load(f)

    panels = article["panels"]
    log.info("   标题: %s", article.get("title", "")[:50])
    log.info("   Panels: %d 个", len(panels))

    # 1. 补全缺失插图（skip_existing=True，只生成缺失的）
    existing = collect_illustration_paths(article_dir, len(panels))
    existing_count = sum(1 for p in existing if p)
    log.info("🎨 已有插图: %d/%d，补全剩余 %d 张...", existing_count, len(panels), len(panels) - existing_count)

    if existing_count < len(panels):
        ill_paths = generate_illustrations(
            panels=panels,
            article_dir=article_dir,
            rate_limit_sec=1.0,
        )
        success = sum(1 for p in ill_paths if p)
        log.info("🎨 插图完成: %d/%d 张", success, len(panels))
    else:
        ill_paths = existing
        log.info("🎨 全部插图已就绪")

    # 2. 生成画册长图
    long_img_path = str(DATA_DIR / f"{file_stem}_long.png")
    log.info("📸 合成画册长图...")
    generate_comic_long_image(
        panels=panels,
        illustration_paths=ill_paths,
        output_path=long_img_path,
        account_name="嬴小六",
        title=article.get("title", ""),
        description=article.get("description", ""),
    )
    log.info("📸 长图已生成: %s", long_img_path)

    # 3. 发布到微信草稿箱
    article_md = panels_to_markdown(article)
    log.info("📤 推送到微信公众号草稿箱...")

    publisher = WeChatPublisher()
    first_visual = ""
    if article.get("panels"):
        first_visual = article["panels"][0].get("visual", "")

    cover_path = generate_cover(
        title=article.get("title", ""),
        source=article.get("source", "财联社AI"),
        visual=first_visual,
    )

    draft_media_id = publisher.create_draft(
        title=article.get("title", "")[:32],
        md_content=article_md,
        digest=article.get("description", "")[:120],
        cover_path=cover_path,
        long_image_path=long_img_path,
    )

    # 4. 标记已发布
    tracker = PublishedTracker()
    item_url = article.get("source_url", article.get("url", ""))
    tracker.mark_published(item_url, article.get("title", ""), draft_media_id)

    log.info("🎉 发布成功！")
    log.info("   标题: %s", article.get("title", "")[:50])
    log.info("   草稿 media_id: %s", draft_media_id)
    log.info("   长图: data/%s_long.png", file_stem)

if __name__ == "__main__":
    main()
