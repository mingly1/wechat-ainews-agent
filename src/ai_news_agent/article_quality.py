"""
文章质量检测与优化机制

对每篇生成的文章进行多维度质量评分，帮助在发布前自动检测问题：
1. 结构完整性检查 — 是否包含所有必需章节
2. 标题吸引力评分 — 是否包含关键词、是否够短够有力
3. 阅读体验检查 — 段落长度、金句数量、互动元素
4. 生成改进建议 — 针对低分项给出具体优化方向
"""

import re
import logging
from dataclasses import dataclass, field

log = logging.getLogger(__name__)


# 文章必须包含的章节标记
REQUIRED_SECTIONS = [
    ("核心速览", "## 核心速览"),
    ("引言", None),  # 引言作为第一个非标题段落，不检查标题
    ("背景科普", None),  # 有画面感的标题，用 pattern 检测
    ("深度解析", None),
    ("产业影响", None),
    ("未来展望", None),
    ("编辑结语", None),
    ("互动话题", "🤔"),
]

# 章节标题特征词（用于识别章节）
SECTION_PATTERNS = [
    (re.compile(r'##\s*核心速览'), "核心速览"),
    (re.compile(r'##\s*.*(?:引言|开篇|切入|起点|序幕|事件|发生了什么)'), "引言"),
    (re.compile(r'##\s*.*(?:科普|背景|是什么|前世|史|溯源|原理|概念|基础|本质|底层|前世今生|来龙去脉|简史)'), "背景科普"),
    (re.compile(r'##\s*.*(?:解析|拆解|深度|引擎|逻辑|博弈|较量|密码|真相|内幕|背后|揭秘)'), "深度解析"),
    (re.compile(r'##\s*.*(?:影响|产业|行业|格局|变局|重塑|冲击|蝴蝶|连锁|改变)'), "产业影响"),
    (re.compile(r'##\s*.*(?:未来|展望|明日|趋势|方向|终点|终局|黎明|曙光|蓝图|三年|五年|202[5-9])'), "未来展望"),
    (re.compile(r'##\s*.*(?:结语|尾声|写在最后|编辑|总结|回望)'), "编辑结语"),
]


@dataclass
class QualityReport:
    """文章质量检测报告"""
    title: str = ""
    total_score: int = 0  # 满分 100
    passed: bool = False  # 是否通过（>= 60 分通过）
    details: dict = field(default_factory=dict)
    suggestions: list = field(default_factory=list)
    reading_time_min: int = 0
    word_count: int = 0
    golden_quotes_count: int = 0


def check_article_quality(title: str, content: str, panels: list = None) -> QualityReport:
    """检测文章质量，返回评分报告

    Args:
        title: 文章标题
        content: 文章正文（Markdown 格式）
        panels: 画册格式的 panel 列表（可选）。提供时使用画册专用评分。

    Returns:
        QualityReport: 包含评分、详情、建议的完整报告
    """
    # 画册格式走专用评分
    if panels is not None:
        return _check_panel_quality(title, content, panels)

    report = QualityReport(title=title)
    details = {}
    suggestions = []
    total_score = 0
    max_score = 100

    # ── 1. 字数检测（15 分）──
    word_count = len(re.sub(r'[#*>\-\[\]`\(\)\n\r\t\s]', '', content))
    report.word_count = word_count
    if word_count >= 2000:
        word_score = 15
    elif word_count >= 1500:
        word_score = 10
        suggestions.append("⚠️ 字数偏少（建议 ≥2000 字），内容深度可能不足")
    elif word_count >= 1000:
        word_score = 5
        suggestions.append("⚠️ 字数不足 1500 字，文章偏短，建议补充更多深度分析")
    else:
        word_score = 0
        suggestions.append("❌ 字数严重不足（<1000 字），建议重新生成")
    details["字数"] = f"{word_count} 字 ({word_score}/15)"
    total_score += word_score

    # ── 2. 结构完整性检测（30 分）──
    section_results = _check_sections(content)
    found_sections = sum(1 for _, found in section_results if found)
    section_score = min(30, found_sections * 5)
    details["结构完整性"] = f"发现 {found_sections}/8 个必要章节 ({section_score}/30)"
    for name, found in section_results:
        if not found:
            suggestions.append(f"⚠️ 缺少「{name}」章节")
    total_score += section_score

    # ── 3. 标题质量检测（20 分）──
    title_score, title_issues = _check_title(title)
    details["标题质量"] = f"{title_score}/20"
    suggestions.extend(title_issues)
    total_score += title_score

    # ── 4. 金句检测（15 分）──
    golden_count = len(re.findall(r'>\s*💡', content))
    report.golden_quotes_count = golden_count
    if golden_count >= 3:
        golden_score = 15
    elif golden_count >= 2:
        golden_score = 10
        suggestions.append("⚠️ 金句数量不足（建议 3 个），影响可传播性")
    elif golden_count >= 1:
        golden_score = 5
        suggestions.append("⚠️ 只有 1 个金句，建议增加到 3 个以提升可截图分享率")
    else:
        golden_score = 0
        suggestions.append("❌ 没有金句！这是致命的——读者无法截图分享，传播力大打折扣")
    details["金句"] = f"{golden_count} 个 ({golden_score}/15)"
    total_score += golden_score

    # ── 5. 互动元素检测（10 分）──
    has_engagement = "🤔" in content
    if has_engagement:
        engage_score = 10
    else:
        engage_score = 0
        suggestions.append("⚠️ 缺少互动话题，建议添加以促进评论区活跃")
    details["互动元素"] = f"{'有' if has_engagement else '无'} ({engage_score}/10)"
    total_score += engage_score

    # ── 6. 段落可读性检测（10 分）──
    paragraph_score, para_issues = _check_paragraphs(content)
    details["段落可读性"] = f"{paragraph_score}/10"
    suggestions.extend(para_issues)
    total_score += paragraph_score

    # ── 汇总 ──
    report.total_score = total_score
    report.passed = total_score >= 60
    report.details = details
    report.suggestions = suggestions
    report.reading_time_min = max(1, round(word_count / 400))

    return report


def _check_panel_quality(title: str, content: str, panels: list) -> QualityReport:
    """画册格式文章专用质量评分

    评分维度（满分 100）：
    - Panel 数量与结构多样性（25 分）
    - 总字数（15 分）
    - 标题质量（20 分）
    - 金句（insight panel）数量（15 分）
    - 收尾 panel 完整性（15 分）
    - 段落可读性（10 分）
    """
    report = QualityReport(title=title)
    details = {}
    suggestions = []
    total_score = 0

    # ── 1. Panel 数量与结构多样性（25 分）──
    panel_count = len(panels)
    panel_types = set(p.get("type", "explain") for p in panels)
    expected_types = {"scene", "explain", "data", "insight", "transition", "close"}

    if 10 <= panel_count <= 14:
        count_score = 10
    elif 8 <= panel_count <= 16:
        count_score = 7
    elif panel_count >= 6:
        count_score = 4
        suggestions.append(f"⚠️ Panel 数量偏少（{panel_count} 个，建议 10-14 个）")
    else:
        count_score = 0
        suggestions.append(f"❌ Panel 数量严重不足（{panel_count} 个）")

    type_diversity = len(panel_types & expected_types)
    diversity_score = min(15, type_diversity * 3)
    missing_types = expected_types - panel_types
    if missing_types:
        suggestions.append(f"⚠️ 缺少 panel 类型: {', '.join(missing_types)}")

    details["Panel结构"] = f"{panel_count} 个 panel, {type_diversity}/6 种类型 ({count_score + diversity_score}/25)"
    total_score += count_score + diversity_score

    # ── 2. 总字数（15 分）── 画册格式字数门槛更低
    all_text = "".join(p.get("text", "") for p in panels)
    word_count = len(re.sub(r'[#*>\-\[\]`\(\)\n\r\t\s]', '', all_text))
    report.word_count = word_count
    if word_count >= 1200:
        word_score = 15
    elif word_count >= 800:
        word_score = 10
        suggestions.append("⚠️ 总字数偏少（建议 ≥1200 字）")
    elif word_count >= 500:
        word_score = 5
        suggestions.append("⚠️ 总字数不足 800 字，内容深度可能不够")
    else:
        word_score = 0
        suggestions.append("❌ 总字数严重不足（<500 字）")
    details["字数"] = f"{word_count} 字 ({word_score}/15)"
    total_score += word_score

    # ── 3. 标题质量（20 分）──
    title_score, title_issues = _check_title(title)
    details["标题质量"] = f"{title_score}/20"
    suggestions.extend(title_issues)
    total_score += title_score

    # ── 4. 金句（insight panel）数量（15 分）──
    insight_count = sum(1 for p in panels if p.get("type") == "insight")
    report.golden_quotes_count = insight_count
    if insight_count >= 3:
        golden_score = 15
    elif insight_count >= 2:
        golden_score = 10
        suggestions.append("⚠️ 金句 panel 不足（建议 3 个）")
    elif insight_count >= 1:
        golden_score = 5
        suggestions.append("⚠️ 只有 1 个金句 panel")
    else:
        golden_score = 0
        suggestions.append("❌ 没有 insight panel（金句），传播力大打折扣")
    details["金句"] = f"{insight_count} 个 insight ({golden_score}/15)"
    total_score += golden_score

    # ── 5. 收尾 panel 完整性（15 分）──
    has_close = any(p.get("type") == "close" for p in panels)
    has_scene = any(p.get("type") == "scene" for p in panels)
    close_score = 0
    if has_close:
        close_score += 10
    else:
        suggestions.append("⚠️ 缺少 close panel（收尾）")
    if has_scene:
        close_score += 5
    else:
        suggestions.append("⚠️ 缺少 scene panel（场景开场）")
    details["首尾完整性"] = f"{'有' if has_scene else '无'} scene + {'有' if has_close else '无'} close ({close_score}/15)"
    total_score += close_score

    # ── 6. 段落可读性（10 分）──
    paragraph_score, para_issues = _check_paragraphs(content)
    details["段落可读性"] = f"{paragraph_score}/10"
    suggestions.extend(para_issues)
    total_score += paragraph_score

    # ── 汇总 ──
    report.total_score = total_score
    report.passed = total_score >= 60
    report.details = details
    report.suggestions = suggestions
    report.reading_time_min = max(1, round(word_count / 400))

    return report


def _check_sections(content: str) -> list:
    """检测各个章节是否存在"""
    results = []
    for pattern, name in SECTION_PATTERNS:
        found = bool(pattern.search(content))
        results.append((name, found))
    return results


def _check_title(title: str) -> tuple:
    """检测标题质量，返回 (得分, 问题列表)"""
    score = 20
    issues = []

    # 长度检查
    if len(title) > 28:
        score -= 5
        issues.append("⚠️ 标题超过 28 字，在公众号列表中会被截断")
    elif len(title) < 10:
        score -= 3
        issues.append("⚠️ 标题太短（<10 字），信息量可能不足")

    # 禁用词检查
    banned_starts = ["近日", "据报道", "最新消息", "突发", "刚刚"]
    for word in banned_starts:
        if title.startswith(word):
            score -= 5
            issues.append(f"⚠️ 标题以「{word}」开头，缺乏吸引力，建议改为反问句或结论句")
            break

    # 冒号开头的标题在微信中不好看
    if title.startswith("："):
        score -= 3
        issues.append("⚠️ 标题以冒号开头")

    # 含有关键词的加分（已默认满分，此处只扣分）
    return max(0, score), issues


def _check_paragraphs(content: str) -> tuple:
    """检测段落可读性"""
    score = 10
    issues = []

    # 提取正文段落（排除标题和引用）
    paragraphs = re.findall(r'(?<!\n)(?<!#)(?<!>)[^\n]+(?:\n[^\n#>-][^\n]*)*', content)
    long_paragraphs = [p for p in paragraphs if len(p) > 200]

    if len(long_paragraphs) > 3:
        score -= 5
        issues.append(f"⚠️ 有 {len(long_paragraphs)} 个超过 200 字的长段落，手机端阅读体验差，建议拆短")

    return score, issues


def print_quality_report(report: QualityReport):
    """在日志中输出质量报告"""
    status = "✅ 通过" if report.passed else "❌ 未通过"
    log.info("=" * 50)
    log.info("📊 文章质量检测报告")
    log.info(f"   标题: {report.title}")
    log.info(f"   总字数: {report.word_count} 字")
    log.info(f"   预计阅读: {report.reading_time_min} 分钟")
    log.info(f"   总分: {report.total_score}/100  {status}")
    log.info("-" * 30)
    for key, value in report.details.items():
        log.info(f"   {key}: {value}")
    if report.suggestions:
        log.info("-" * 30)
        for s in report.suggestions:
            log.info(f"   {s}")
    log.info("=" * 50)

    return report
