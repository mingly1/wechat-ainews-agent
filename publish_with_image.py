"""
重新发布：将画册长图嵌入微信草稿（图文格式）

策略：长图已经包含全部内容，草稿里只放长图本身 + 简短结尾。
不要附加 panels_to_markdown() 的文字版，否则会与长图内容重复。
"""
import sys, os, json, base64, io, time, requests
from PIL import Image
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

from dotenv import load_dotenv
load_dotenv()

from ai_news_agent.config import (
    WX_RELAY_URL, WX_RELAY_KEY, WECHAT_APPID, WECHAT_APPSECRET,
    WECHAT_AUTHOR, DATA_DIR
)
from ai_news_agent.cover_generator import generate_cover

LONG_IMG = "data/article_20260804_72caac9b4d_long.png"
ARTICLE_JSON = "data/article_20260804_72caac9b4d.json"

headers = {"X-Relay-Key": WX_RELAY_KEY, "Content-Type": "application/json"}

# ── Step 1: 压缩长图 ──
print("=" * 60)
print("Step 1: 压缩画册长图")
print("=" * 60)

img = Image.open(LONG_IMG).convert("RGB")
print(f"  原始: {img.width}x{img.height}, {os.path.getsize(LONG_IMG)/1024:.0f} KB")

compressed_path = "data/long_compressed.jpg"
for quality in [90, 85, 80, 75, 70]:
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality, optimize=True)
    size_kb = buf.tell() / 1024
    if size_kb < 1900:
        with open(compressed_path, "wb") as f:
            f.write(buf.getvalue())
        print(f"  压缩: JPEG quality={quality}, {size_kb:.0f} KB -> {compressed_path}")
        break
else:
    ratio = 1900 * 1024 / os.path.getsize(LONG_IMG)
    new_w = int(img.width * (ratio ** 0.5))
    new_h = int(img.height * (ratio ** 0.5))
    img_resized = img.resize((new_w, new_h), Image.LANCZOS)
    buf = io.BytesIO()
    img_resized.save(buf, format="JPEG", quality=80, optimize=True)
    with open(compressed_path, "wb") as f:
        f.write(buf.getvalue())
    print(f"  压缩+缩放: {new_w}x{new_h}, JPEG q=80, {buf.tell()/1024:.0f} KB")

# ── Step 2: 上传长图到微信（永久素材，返回URL）──
print()
print("=" * 60)
print("Step 2: 上传画册长图到微信")
print("=" * 60)

with open(compressed_path, "rb") as f:
    img_b64 = base64.b64encode(f.read()).decode()

upload_resp = requests.post(
    f"{WX_RELAY_URL}/upload_media",
    json={"type": "image", "filename": "long_article.jpg", "media_b64": img_b64},
    headers=headers,
    timeout=120
)
upload_data = upload_resp.json()
print(f"  上传结果: ok={upload_data.get('ok')}")

if not upload_data.get("ok"):
    print(f"  错误: {upload_data}")
    sys.exit(1)

long_img_url = upload_data.get("data", {}).get("url", "")
print(f"  url: {long_img_url[:60]}..." if long_img_url else "  url: (空)")

# ── Step 3: 生成封面图 ──
print()
print("=" * 60)
print("Step 3: 生成并上传封面图")
print("=" * 60)

with open(ARTICLE_JSON, encoding="utf-8") as f:
    article = json.load(f)

title = article.get("title", "")[:32]
first_visual = ""
if article.get("panels"):
    first_visual = article["panels"][0].get("visual", "")
cover_path = generate_cover(
    title=title,
    source=article.get("source", "财联社AI"),
    visual=first_visual,
)
print(f"  封面: {cover_path}")

with open(cover_path, "rb") as f:
    cover_b64 = base64.b64encode(f.read()).decode()
cover_resp = requests.post(
    f"{WX_RELAY_URL}/upload_media",
    json={"type": "image", "filename": "cover.jpg", "media_b64": cover_b64},
    headers=headers,
    timeout=60
)
cover_data = cover_resp.json()
thumb_media_id = cover_data.get("data", {}).get("media_id", "")
print(f"  封面 media_id: {thumb_media_id[:40]}...")

# ── Step 4: 构建图文内容 HTML（仅长图 + 简短结尾）──
print()
print("=" * 60)
print("Step 4: 构建图文内容 HTML（只含长图 + 简短结尾）")
print("=" * 60)

# 长图已包含全部 panel 文字，不再附加 panels_to_markdown() 的文字版
if long_img_url:
    content_html = f'''<section style="font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Helvetica Neue',sans-serif;max-width:677px;margin:0 auto;padding:0;background:#ffffff;">
<img src="{long_img_url}" style="width:100%;display:block;" />
<div style="padding:24px 16px 8px;text-align:center;color:#888;font-size:14px;line-height:1.8;">
<p style="margin:0 0 6px 0;">— 本期完 —</p>
<p style="margin:0;font-size:12px;color:#bbb;">本文来自 嬴小六 · AI 每日观察</p>
</div>
</section>'''
else:
    # 如果没拿到URL，兜底只用文字
    from ai_news_agent.article_writer import panels_to_markdown
    from ai_news_agent.converter import md_to_wechat_html
    article_md = panels_to_markdown(article)
    content_html = md_to_wechat_html(article_md)
    print("  ⚠️ 未拿到长图URL，回退为纯文字版")

print(f"  HTML 长度: {len(content_html)} 字符")
print(f"  包含内容: 画册长图 + 简短结尾（不重复正文）")

# ── Step 5: 创建草稿 ──
print()
print("=" * 60)
print("Step 5: 创建图文草稿")
print("=" * 60)

digest = article.get("description", "")[:120]

draft_payload = {
    "articles": [{
        "title": title,
        "thumb_media_id": thumb_media_id,
        "author": WECHAT_AUTHOR,
        "digest": digest,
        "show_cover_pic": 0,
        "content": content_html,
        "content_source_url": "",
        "need_open_comment": 1,
        "only_fans_can_comment": 0
    }]
}

print(f"  标题: {title}")
print(f"  作者: {WECHAT_AUTHOR}")
print(f"  摘要: {digest[:50]}...")
print()

draft_resp = requests.post(
    f"{WX_RELAY_URL}/draft_add",
    json=draft_payload,
    headers=headers,
    timeout=60
)
draft_data = draft_resp.json()

print(f"  创建结果: ok={draft_data.get('ok')}")

if draft_data.get("ok"):
    media_id = draft_data.get("data", {}).get("media_id", "")
    print(f"  草稿 media_id: {media_id}")
    print()
    print("✅ 图文草稿创建成功！")
    print("   请登录微信公众平台 → 草稿箱查看")
    print("   草稿内容：仅含完整画册长图 + 简短结尾，正文不再重复")
else:
    print(f"  失败: {draft_data}")
    errcode = draft_data.get("data", {}).get("errcode")
    errmsg = draft_data.get("data", {}).get("errmsg")
    print(f"  errcode={errcode}, errmsg={errmsg}")
