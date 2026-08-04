"""
测试画册式视觉文章生成流程
用 3 条不同主题的 AI 新闻模拟完整 pipeline：
  LLM 生成 panel 文章 → 渲染画册长图（占位排版）

用法: python -m tests.test_visual_articles
"""

import sys
import os
import json
import logging
from pathlib import Path

# 确保项目根目录在 path 中
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)

from ai_news_agent.models import ArticleItem
from ai_news_agent.article_writer import generate_visual_article, panels_to_markdown
from ai_news_agent.long_image import generate_comic_long_image

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DATA_DIR.mkdir(exist_ok=True)

# 3 条模拟新闻
MOCK_NEWS = [
    ArticleItem(
        title="OpenAI 推迟 IPO 至明年，烧钱速度引发投资者焦虑",
        url="https://example.com/openai-ipo-delay",
        source="The Information",
        summary=(
            "据知情人士透露，OpenAI 已将其 IPO 计划推迟至明年，原因是相对于收入增长，"
            "公司的现金消耗速度过快。与此同时，竞争对手 Anthropic 正加速推进上市计划。"
            "OpenAI 预计今年营收将达 50 亿美元，但运营成本可能超过 80 亿美元。"
            "微软作为最大投资者正在评估其投资回报周期。"
        ),
        content="",
    ),
    ArticleItem(
        title="DeepSeek-V3 开源发布：千亿参数模型训练成本仅 557 万美元",
        url="https://example.com/deepseek-v3-release",
        source="机器之心",
        summary=(
            "中国 AI 公司 DeepSeek 发布了 DeepSeek-V3 开源大模型，拥有 671B 参数，"
            "采用 MoE 架构，每次推理仅激活 37B 参数。最引人注目的是其训练成本仅 557 万美元，"
            "使用 2048 张 H800 GPU 训练约 2 个月。相比 GPT-4 数十亿美元的训练成本，"
            "这一数字震动了整个 AI 行业。模型在多项基准测试中达到或接近 GPT-4o 水平，"
            "已开源权重并允许商用。"
        ),
        content="",
    ),
    ArticleItem(
        title="Figure 02 人形机器人正式进厂打工，时薪不到 3 美元",
        url="https://example.com/figure-02-factory",
        source="TechCrunch",
        summary=(
            "人形机器人公司 Figure AI 发布了第二代产品 Figure 02，并已在宝马工厂投入实际生产。"
            "该机器人配备 6 个摄像头、灵巧手、以及内置的 OpenAI 语音模型，可以理解自然语言指令并执行。"
            "Figure AI 声称，按 24 小时工作计算，Figure 02 的等效时薪不到 3 美元，"
            "远低于人类工人的平均成本。公司已获得 6.75 亿美元融资，估值达 26 亿美元。"
        ),
        content="",
    ),
]


def run():
    results = []

    for i, item in enumerate(MOCK_NEWS, 1):
        log.info("=" * 60)
        log.info("📋 第 %d/3 篇：%s", i, item.title[:40])
        log.info("=" * 60)

        # 1. LLM 生成画册式文章
        try:
            article = generate_visual_article(item)
        except Exception as e:
            log.error("❌ 生成失败: %s", e)
            continue

        panel_count = len(article.get("panels", []))
        total_chars = sum(len(p.get("text", "")) for p in article.get("panels", []))
        log.info("✅ 生成完成: %d panels, %d 字", panel_count, total_chars)

        # 2. 转 Markdown（用于微信草稿兼容）
        article_md = panels_to_markdown(article)

        # 3. 保存 JSON + MD
        safe_id = item.id
        base = f"test_visual_{i}_{safe_id}"
        (DATA_DIR / f"{base}.json").write_text(
            json.dumps(article, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (DATA_DIR / f"{base}.md").write_text(article_md, encoding="utf-8")
        log.info("💾 已保存: %s.json / %s.md", base, base)

        # 4. 生成画册长图（占位排版，无插图）
        png_path = str(DATA_DIR / f"{base}_long.png")
        try:
            generate_comic_long_image(
                panels=article["panels"],
                illustration_paths=None,  # 占位模式
                output_path=png_path,
                account_name="赢小六",
                title=article.get("title", item.title),
                description=article.get("description", ""),
            )
            log.info("📸 画册长图: %s", png_path)
            results.append((article.get("title", item.title), png_path, panel_count, total_chars))
        except Exception as e:
            log.error("❌ 长图生成失败: %s", e)

    # 汇总
    log.info("")
    log.info("=" * 60)
    log.info("📊 测试汇总")
    log.info("=" * 60)
    for title, path, panels, chars in results:
        log.info("  📄 %s", title[:30])
        log.info("     %d panels | %d 字 | %s", panels, chars, Path(path).name)
    log.info("=" * 60)
    return results


if __name__ == "__main__":
    run()
