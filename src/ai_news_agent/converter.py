"""
Markdown → 微信公众号 HTML 转换器（升级版）

专为深度科普长文设计的移动端排版引擎：
- 纯白底 + 大留白，极简清爽
- 核心速览卡片（渐变背景 + 圆角）
- 金句独立渲染（大字号 + 居中 + 装饰引号）
- 互动话题区域（分隔 + CTA）
- 阅读时长徽章
- 品牌色（#07C160）贯穿全文
- 二级标题左侧色条
- 引用块浅绿底 + 圆角
- 加粗文字绿色高亮
- 底部关注引导
"""

import re
import markdown
from datetime import datetime


def _estimate_reading_time(text: str) -> int:
    """估算阅读时长（分钟），基于中文阅读速度约 400 字/分钟"""
    # 去除 markdown 标记，只统计纯文本字数
    clean = re.sub(r'[#*>\-\[\]`\(\)\n\r\t]', '', text)
    char_count = len(clean)
    minutes = max(1, round(char_count / 400))
    return minutes


def md_to_wechat_html(md_text: str, account_name: str = "嬴小六") -> str:
    """将 Markdown 转换为微信公众号兼容的内联样式 HTML

    Args:
        md_text: Markdown 文本（首行 # 标题会被移除，不重复显示）
        account_name: 公众号名称，显示在底部关注引导
    """

    # ── 估算阅读时长 ──
    reading_minutes = _estimate_reading_time(md_text)

    # ── 预处理：提取并移除标题行（# 开头的一级标题）──
    title = ""
    lines = md_text.strip().split("\n")
    processed_lines = []
    for line in lines:
        if line.startswith("# ") and not title:
            title = line[2:].strip()
        elif line.startswith("# ") and title:
            processed_lines.append(line)
        else:
            processed_lines.append(line)

    body_md = "\n".join(processed_lines)

    # ── 预处理：标记特殊块 ──
    # 1. 金句：> 💡 xxx → 用占位符保护
    golden_quotes = []

    def store_golden(match):
        golden_quotes.append(match.group(1).strip())
        return f"<!--GOLDEN_QUOTE_{len(golden_quotes) - 1}-->"

    body_md = re.sub(r'> 💡\s*(.*?)(?=\n\n|\n> |\n##|\Z)', store_golden, body_md, flags=re.DOTALL)

    # 2. 互动话题：> 🤔 xxx → 占位符
    engagement_questions = []

    def store_engagement(match):
        engagement_questions.append(match.group(1).strip())
        return f"<!--ENGAGEMENT_{len(engagement_questions) - 1}-->"

    body_md = re.sub(r'> 🤔\s*(.*?)(?=\n\n|\n> |\n##|\Z)', store_engagement, body_md, flags=re.DOTALL)

    # 3. 核心速览：## 核心速览 ... 直到下一个 ## 或空行后的 ##
    tl_dr_content = ""
    tl_dr_match = re.search(r'## 核心速览\s*\n(.*?)(?=\n##|\Z)', body_md, re.DOTALL)
    if tl_dr_match:
        tl_dr_content = tl_dr_match.group(1).strip()
        body_md = body_md.replace(tl_dr_match.group(0), "<!--TLSECTION-->")

    # ── Markdown → HTML ──
    html = markdown.markdown(
        body_md,
        extensions=['extra', 'sane_lists', 'nl2br'],
    )

    # ── 恢复核心速览区域 ──
    if "<!--TLSECTION-->" in html and tl_dr_content:
        tl_dr_html = _render_tldr_card(tl_dr_content)
        html = html.replace("<!--TLSECTION-->", tl_dr_html)

    # ── 恢复金句 ──
    for i, quote in enumerate(golden_quotes):
        quote_html = _render_golden_quote(quote)
        html = html.replace(f"<!--GOLDEN_QUOTE_{i}-->", quote_html)

    # ── 恢复互动话题 ──
    for i, question in enumerate(engagement_questions):
        q_html = _render_engagement_section(question)
        html = html.replace(f"<!--ENGAGEMENT_{i}-->", q_html)

    # ── 二级标题：左侧品牌色条 ──
    html = re.sub(
        r'<h2>(.*?)</h2>',
        r'<h2 style="font-size:18px;font-weight:bold;color:#1a1a1a;'
        r'margin:50px 0 20px;padding-left:12px;'
        r'border-left:4px solid #07C160;line-height:1.5;'
        r'letter-spacing:0.5px;">\1</h2>',
        html,
    )

    # ── 三级标题 ──
    html = re.sub(
        r'<h3>(.*?)</h3>',
        r'<h3 style="font-size:16px;font-weight:bold;color:#333;'
        r'margin:32px 0 14px;line-height:1.5;letter-spacing:0.5px;">\1</h3>',
        html,
    )

    # ── 段落：大行高 + 大段间距 ──
    html = re.sub(
        r'<p>',
        '<p style="line-height:2.0;font-size:15px;color:#3f3f3f;'
        'margin:0 0 28px;letter-spacing:0.5px;">',
        html,
    )

    # ── 普通引用块（非金句/互动）：浅绿底 + 圆角 + 左色条 ──
    html = re.sub(
        r'<blockquote>',
        '<blockquote style="background:#f0f9f4;border-left:4px solid #07C160;'
        r'padding:16px 20px;margin:28px 0;color:#555;font-size:14px;'
        r'line-height:1.8;border-radius:0 8px 8px 0;">',
        html,
    )
    # 引用块内段落去掉默认样式
    html = html.replace(
        '<blockquote style="background:#f0f9f4;border-left:4px solid #07C160;'
        'padding:16px 20px;margin:28px 0;color:#555;font-size:14px;'
        'line-height:1.8;border-radius:0 8px 8px 0;"><p style="line-height:2.0;font-size:15px;color:#3f3f3f;'
        'margin:0 0 28px;letter-spacing:0.5px;">',
        '<blockquote style="background:#f0f9f4;border-left:4px solid #07C160;'
        'padding:16px 20px;margin:28px 0;color:#555;font-size:14px;'
        'line-height:1.8;border-radius:0 8px 8px 0;"><p style="margin:0 0 8px;line-height:1.8;font-size:14px;color:#555;">',
    )
    # 引用块最后一个段落去底间距
    html = html.replace(
        '<blockquote style="background:#f0f9f4;border-left:4px solid #07C160;'
        'padding:16px 20px;margin:28px 0;color:#555;font-size:14px;'
        'line-height:1.8;border-radius:0 8px 8px 0;"><p style="margin:0 0 28px;line-height:1.8;font-size:14px;color:#555;">',
        '<blockquote style="background:#f0f9f4;border-left:4px solid #07C160;'
        'padding:16px 20px;margin:28px 0;color:#555;font-size:14px;'
        'line-height:1.8;border-radius:0 8px 8px 0;"><p style="margin:0;line-height:1.8;font-size:14px;color:#555;">',
    )

    # ── 加粗文字：品牌色高亮 ──
    html = re.sub(
        r'<strong>(.*?)</strong>',
        r'<strong style="color:#07C160;font-weight:bold;">\1</strong>',
        html,
    )

    # ── 图片：圆角 + 居中 ──
    html = re.sub(
        r'<img',
        '<img style="max-width:100%;border-radius:8px;margin:20px 0;display:block;"',
        html,
    )

    # ── 链接 ──
    html = re.sub(
        r'<a (.*?)>(.*?)</a>',
        r'<a \1 style="color:#07C160;text-decoration:none;'
        r'border-bottom:1px solid #07C160;">\2</a>',
        html,
    )

    # ── 列表 ──
    html = re.sub(
        r'<ul>',
        '<ul style="line-height:2.0;font-size:15px;color:#3f3f3f;'
        'margin:0 0 28px;padding-left:12px;">',
        html,
    )
    html = re.sub(
        r'<ol>',
        '<ol style="line-height:2.0;font-size:15px;color:#3f3f3f;'
        'margin:0 0 28px;padding-left:12px;">',
        html,
    )
    html = re.sub(
        r'<li>',
        '<li style="margin-bottom:10px;">',
        html,
    )

    # ── 分割线 ──
    html = re.sub(
        r'<hr\s*/?>',
        '<hr style="border:none;height:1px;'
        r'background:linear-gradient(to right,transparent,#ccc,transparent);'
        r'margin:35px 0;" />',
        html,
    )

    # ── 内联代码 ──
    html = re.sub(
        r'<code>(.*?)</code>',
        r'<code style="background:#f5f5f5;color:#c7254e;padding:2px 6px;'
        r'border-radius:3px;font-size:13px;font-family:monospace;">\1</code>',
        html,
    )

    # ── 组装最终 HTML ──

    # 顶部：阅读时长徽章
    reading_badge = (
        f'<div style="text-align:center;margin:0 0 15px;">'
        f'<span style="display:inline-block;background:#f0f9f4;color:#07C160;'
        f'font-size:12px;padding:4px 14px;border-radius:20px;'
        f'letter-spacing:1px;">📖 阅读约 {reading_minutes} 分钟</span>'
        f'</div>'
    )

    # 品牌色短分隔线
    header_divider = (
        f'<div style="width:40px;height:3px;background:#07C160;'
        f'margin:0 auto 35px;border-radius:2px;"></div>'
    )

    # 底部：分割线 + END + 公众号信息
    footer_html = (
        '<div style="width:40px;height:1px;background:#ddd;'
        'margin:40px auto 20px;"></div>'
        '<p style="text-align:center;font-size:12px;color:#bbb;'
        'letter-spacing:3px;margin:0 0 20px;">— END —</p>'
        # 公众号信息 —— 一句话，不啰嗦
        f'<p style="text-align:center;font-size:13px;color:#aaa;'
        f'line-height:1.8;margin:0;">'
        f'本文来自 <strong style="color:#333;">{account_name}</strong>'
        f'</p>'
    )

    full_html = (
        f'<section style="font-family:-apple-system,BlinkMacSystemFont,'
        f"'PingFang SC','Helvetica Neue',sans-serif;"
        f'max-width:677px;margin:0 auto;padding:20px 16px;'
        f'background:#ffffff;">'
        f'{reading_badge}'
        f'{header_divider}'
        f'{html}'
        f'{footer_html}'
        f'</section>'
    )

    return full_html


def _render_tldr_card(content: str) -> str:
    """渲染核心速览卡片"""
    # 将 markdown 内容转为 HTML
    # 先提取要点（- 开头或数字. 开头）
    items = []
    for line in content.strip().split('\n'):
        line = line.strip()
        if line.startswith('- ') or line.startswith('* '):
            items.append(line[2:])
        elif re.match(r'^\d+[\.\、] ', line):
            items.append(re.sub(r'^\d+[\.\、]\s*', '', line))
        elif line and not line.startswith('#'):
            # 非列表行作为描述文本
            items.append(line)

    items_html = ""
    for item in items:
        items_html += (
            f'<div style="display:flex;align-items:flex-start;margin-bottom:10px;">'
            f'<span style="flex-shrink:0;width:6px;height:6px;background:#07C160;'
            f'border-radius:50%;margin:8px 10px 0 0;"></span>'
            f'<span style="font-size:14px;color:#2d2d2d;line-height:1.7;">{item}</span>'
            f'</div>'
        )

    return (
        f'<div style="background:linear-gradient(135deg,#f0f9f4 0%,#e8f5e9 100%);'
        f'border-radius:12px;padding:20px 18px;margin:20px 0 35px;'
        f'border:1px solid rgba(7,193,96,0.15);">'
        f'<div style="font-size:13px;color:#07C160;font-weight:bold;'
        f'letter-spacing:1px;margin-bottom:12px;">📌 核心速览</div>'
        f'{items_html}'
        f'</div>'
    )


def _render_golden_quote(quote_text: str) -> str:
    """渲染金句（大字号 + 居中 + 装饰引号）"""
    return (
        f'<div style="text-align:center;margin:35px 0;padding:0 20px;">'
        f'<div style="font-size:40px;color:#07C160;opacity:0.3;line-height:1;'
        f'margin-bottom:-15px;font-family:Georgia,serif;">&ldquo;</div>'
        f'<p style="font-size:17px;color:#1a1a1a;font-weight:bold;'
        f'line-height:1.8;letter-spacing:1px;margin:0;">'
        f'{quote_text}</p>'
        f'<div style="font-size:40px;color:#07C160;opacity:0.3;line-height:1;'
        f'margin-top:-10px;font-family:Georgia,serif;">&rdquo;</div>'
        f'</div>'
    )


def _render_engagement_section(question: str) -> str:
    """渲染互动话题区域 —— 极简，像一个真人博主随口一问"""
    # 清理 question 中可能残留的 "今日话题：" 等前缀
    clean_q = re.sub(r'^今日话题[：:]\s*', '', question)
    return (
        f'<div style="margin:35px 0 15px;text-align:center;">'
        f'<p style="font-size:15px;color:#555;'
        f'line-height:1.8;margin:0;">{clean_q}</p>'
        f'</div>'
    )


def render_markdown(briefing: dict) -> str:
    """渲染多条汇总简报的 Markdown（RSS 降级模式）"""
    today = datetime.now().strftime("%Y-%m-%d")
    md = f"# AI 资讯早报 · {today}\n\n"
    md += f"## 今日头条\n{briefing.get('headline','')}\n\n"
    md += f"## 整体概述\n{briefing.get('briefing','')}\n\n"
    md += "## 重点新闻\n"
    for i, art in enumerate(briefing.get("articles", []), 1):
        md += f"{i}. **{art.get('title','')}**\n   > {art.get('summary','')}\n\n"
    kws = briefing.get("hot_keywords", [])
    if kws:
        md += f"## 热点关键词\n{' · '.join(kws)}\n"
    return md


def render_article_markdown(article: dict, source_name: str = "",
                            source_url: str = "") -> str:
    """渲染单篇科普长文的 Markdown"""
    today = datetime.now().strftime("%Y-%m-%d")
    md = f"# {article.get('title')}\n\n"
    md += article.get("content", "")
    return md
