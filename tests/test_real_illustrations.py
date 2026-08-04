"""
测试画册式长图生成（含真实 AI 插图）
"""

import sys
sys.path.insert(0, "src")

from pathlib import Path
from ai_news_agent.illustration_generator import generate_illustrations
from ai_news_agent.long_image import generate_comic_long_image

panels = [
    {
        "type": "scene",
        "text": "凌晨三点，旧金山南区的某个服务器机房，蓝光比月光更亮。一台机器正在自言自语。",
        "visual": "A server room at 3am, blue LED lights reflecting on polished floor, lone engineer silhouette against racks of blinking servers, cinematic wide shot, cool blue tones with amber accent lights, atmospheric and mysterious"
    },
    {
        "type": "explain",
        "text": "大模型训练的本质，就是让AI把全网的海量文字看一遍，然后学会了自己编。你以为它在思考，其实它在回忆。",
        "visual": "Split illustration: left side showing a vast library of books with a human reading, right side showing a neural network brain made of glowing nodes and connections, comic educational style, warm yellow and cool blue contrast, flat design"
    },
    {
        "type": "data",
        "text": "它一天的训练成本，够在北京三环买一平米。而这样的日子，已经持续了三百天。",
        "visual": "Bold infographic style: a giant fuel gauge next to a speedometer showing high speed but low fuel, skyscraper silhouette in background, dramatic red and orange colors, data visualization aesthetic with geometric shapes"
    },
    {
        "type": "insight",
        "text": "烧钱是一种能力，但赚钱才是一种本事。资本市场永远更相信后者。",
        "visual": "Minimalist poster design, single striking sentence in white text on deep black background with subtle golden light rays, elegant and bold, letterpress texture, dramatic negative space"
    },
    {
        "type": "transition",
        "text": "但故事到这里，才刚刚开始变复杂。",
        "visual": "Abstract atmospheric scene: storm clouds parting to reveal golden light, soft focus, ethereal mood, cinematic color grading, dreamlike quality"
    },
    {
        "type": "explain",
        "text": "另一边，Anthropic的工程师们正用一种更慢、更稳的方式训练模型。他们相信安全比速度更重要。",
        "visual": "Modern office interior at dusk, engineers working at clean desks with warm lamp light, plants on windowsill, calm and focused atmosphere, editorial photography style, muted green and warm amber tones"
    },
    {
        "type": "scene",
        "text": "「用更少的钱，做出差不多的事」——这句被嘲笑了两年的口号，现在成了所有人的共识。",
        "visual": "A winding mountain road at sunset, a small efficient car overtaking a gas-guzzling sports car on a curve, golden hour lighting, dramatic landscape, editorial photography"
    },
    {
        "type": "data",
        "text": "过去一年，AI公司的估值翻倍只要一个惊艳的Demo。现在，投资者开始翻看财报了。",
        "visual": "Split screen infographic: left side a glowing AI brain floating with money symbols, right side a realistic financial spreadsheet and calculator, sharp contrast between fantasy and reality, bold graphic design"
    },
    {
        "type": "insight",
        "text": "AI不会取代你，但会用便宜的AI的人，会取代不会用的人。",
        "visual": "Minimalist typography poster with impactful statement, white bold text on dark gradient background, subtle circuit pattern texture, modern and clean, dramatic lighting"
    },
    {
        "type": "close",
        "text": "雨还在下。但这一次，有人在造伞。",
        "visual": "A person holding a beautifully crafted umbrella standing in gentle rain, city lights blurred in background, warm bokeh, poetic and contemplative, fine art photography, soft warm tones"
    },
]

article_dir = "data/test_real_illustrations"
output_path = "data/article_with_illustrations.png"

print(f"开始为 {len(panels)} 个 panel 生成插图...")
print(f"插图保存目录: {article_dir}")
print(f"输出长图: {output_path}")
print()

# 1. 生成插图
illustration_paths = generate_illustrations(panels, article_dir, rate_limit_sec=1.0)

# 2. 生成画册长图
print(f"\n正在合成画册长图...")
path = generate_comic_long_image(
    panels=panels,
    illustration_paths=illustration_paths,
    output_path=output_path,
    account_name="赢小六",
    title="AI王座更迭：当烧钱超越增长",
    description="从OpenAI推迟上市说起，聊聊AI赛道正在经历的价值重估。",
)

from PIL import Image
img = Image.open(path)
print(f"\n✅ 画册长图生成成功!")
print(f"   路径: {path}")
print(f"   尺寸: {img.width}x{img.height}")
print(f"   插图: {sum(1 for p in illustration_paths if p)}/{len(panels)} 张")
