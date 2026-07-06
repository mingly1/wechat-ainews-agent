import markdown
import re

def md_to_wechat_html(md_text: str) -> str:
    html = markdown.markdown(md_text, extensions=['extra', 'sane_lists'])
    html = re.sub(r'<img', '<img style="max-width:100%;border-radius:8px;margin:16px 0;"', html)
    html = re.sub(r'<p>', '<p style="line-height:1.75;font-size:16px;color:#333;margin-bottom:20px;">', html)
    html = re.sub(r'<h2>', '<h2 style="font-size:20px;font-weight:bold;color:#1a1a1a;margin:30px 0 15px;border-left:4px solid #07C160;padding-left:10px;">', html)
    html = re.sub(r'<blockquote>', '<blockquote style="background:#f7f7f7;border-left:4px solid #ccc;padding:10px 15px;color:#666;margin:20px 0;">', html)
    return f'<div style="font-family:-apple-system,BlinkMacSystemFont,sans-serif;">{html}</div>'

def render_markdown(briefing: dict) -> str:
    from datetime import datetime
    today = datetime.now().strftime("%Y-%m-%d")
    md = f"# 📰 AI 资讯早报 · {today}\n\n"
    md += f"## 🎯 今日头条\n{briefing.get('headline','')}\n\n"
    md += f"## 📝 整体概述\n{briefing.get('briefing','')}\n\n"
    md += "## 🔥 重点新闻\n"
    for i, art in enumerate(briefing.get("articles", []), 1):
        emoji = {"正面":"🟢","负面":"🔴","中性":"⚪"}.get(art.get("sentiment",""), "⚪")
        md += f"{i}. {emoji} **{art.get('title','')}**\n   > {art.get('summary','')}\n\n"
    kws = briefing.get("hot_keywords", [])
    if kws:
        md += f"## 🏷️ 热点关键词\n{' · '.join(kws)}\n"
    return md


def render_article_markdown(article: dict, source_name: str = "", source_url: str = "") -> str:
    """渲染单篇深度产业分析文章的 Markdown"""
    from datetime import datetime
    today = datetime.now().strftime("%Y-%m-%d")

    md = f"# {article.get('title')}\n\n"
    md += f"> 📅 {today}"
    if source_name:
        md += f" | 🔗 来源：[{source_name}]({source_url})" if source_url else f" | 📰 {source_name}"
    md += "\n\n"
    md += article.get("content", "")
    if source_url:
        md += f"\n\n---\n*原文链接：[{source_name or '查看原文'}]({source_url})*"
    return md