"""
微信云托管中转服务客户端

通过部署在微信云托管上的中转服务调用微信API，
彻底解决本地IP动态变化导致IP白名单拦截的问题。

依赖环境变量：
    WX_RELAY_URL    - 中转服务地址
    WX_RELAY_KEY    - 中转服务密钥
"""

from __future__ import annotations

import os
import base64
import requests
from typing import Optional, Dict, Any, List


def _truncate_by_bytes(s: str, max_bytes: int) -> str:
    """按 UTF-8 字节长度截断字符串

    微信草稿 author 字段实际限制为 8 字节（云调用环境），
    而非官方文档标注的 16 字节。中文字符 UTF-8 占 3 字节，
    因此 8 字节最多容纳 2 个汉字。
    """
    encoded = s.encode("utf-8")
    if len(encoded) <= max_bytes:
        return s
    # 逐字节回退，确保不截断到半个字符
    truncated = encoded[:max_bytes]
    while truncated:
        try:
            return truncated.decode("utf-8")
        except UnicodeDecodeError:
            truncated = truncated[:-1]
    return ""


class WxRelayClient:
    """微信云托管中转服务客户端"""

    def __init__(self, base_url: Optional[str] = None, relay_key: Optional[str] = None,
                 timeout: int = 30):
        """
        :param base_url: 中转服务地址，默认从环境变量 WX_RELAY_URL 读取
        :param relay_key: 密钥，默认从环境变量 WX_RELAY_KEY 读取
        :param timeout: 请求超时时间（秒）
        """
        self.base_url = (base_url or os.environ.get("WX_RELAY_URL", "")).rstrip("/")
        self.relay_key = relay_key or os.environ.get("WX_RELAY_KEY", "")
        self.timeout = timeout
        self.headers = {
            "X-Relay-Key": self.relay_key,
            "Content-Type": "application/json"
        }

    def is_configured(self) -> bool:
        """检查是否已配置"""
        return bool(self.base_url and self.relay_key)

    # ── 通用中转 ──────────────────────────────────────

    def call(self, path: str, method: str = "GET",
             params: Optional[Dict] = None,
             body: Optional[Dict] = None) -> Dict[str, Any]:
        """
        通用中转接口 —— 转发任意微信 API 请求

        :param path: 微信API路径，如 /cgi-bin/material/batchget_material
        :param method: HTTP方法 GET 或 POST
        :param params: URL查询参数
        :param body: POST请求体
        :return: {"ok": bool, "status": int, "data": ..., "seqid": str}
        """
        if not self.is_configured():
            return {"ok": False, "error": "未配置 WX_RELAY_URL 或 WX_RELAY_KEY"}

        url = f"{self.base_url}/relay"
        payload = {"path": path, "method": method, "params": params or {}, "body": body or {}}

        try:
            resp = requests.post(url, json=payload, headers=self.headers, timeout=self.timeout)
            return resp.json()
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ── 素材管理 ──────────────────────────────────────

    def upload_media(self, image_path: str, media_type: str = "image",
                     timeout: int = 120) -> Dict[str, Any]:
        """
        上传永久图片素材（返回 media_id + url，url 可用于文章内 <img>）

        :param image_path: 本地图片路径
        :param media_type: 素材类型，默认 image
        :param timeout: 超时秒数（大图需要更长）
        :return: {"ok": bool, "data": {"media_id": "...", "url": "..."}, ...}
        """
        if not self.is_configured():
            return {"ok": False, "error": "未配置"}

        if not os.path.exists(image_path):
            return {"ok": False, "error": f"图片不存在: {image_path}"}

        # 读取图片并 base64 编码
        with open(image_path, "rb") as f:
            media_b64 = base64.b64encode(f.read()).decode("utf-8")

        filename = os.path.basename(image_path)

        url = f"{self.base_url}/upload_media"
        try:
            resp = requests.post(url, json={
                "type": media_type,
                "filename": filename,
                "media_b64": media_b64,
            }, headers=self.headers, timeout=timeout)
            return resp.json()
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def upload_content_image(self, image_path: str, max_size_mb: float = 2.0) -> Dict[str, Any]:
        """
        上传大图用于文章内容（自动压缩到限制以内）

        :param image_path: 本地图片路径（PNG/JPG）
        :param max_size_mb: 最大文件大小（MB），微信限制约 2MB
        :return: {"ok": bool, "url": "...", "media_id": "..."}
        """
        if not os.path.exists(image_path):
            return {"ok": False, "error": f"图片不存在: {image_path}"}

        from PIL import Image as _PILImage
        import io as _io

        max_bytes = int(max_size_mb * 1024 * 1024 * 0.95)  # 留 5% 余量

        # 检查原始大小
        orig_size = os.path.getsize(image_path)
        if orig_size <= max_bytes:
            upload_path = image_path
        else:
            # 压缩为 JPEG
            img = _PILImage.open(image_path).convert("RGB")
            buf = _io.BytesIO()
            for q in [90, 85, 80, 75, 70, 65, 60]:
                buf.seek(0)
                buf.truncate()
                img.save(buf, format="JPEG", quality=q, optimize=True)
                if buf.tell() <= max_bytes:
                    break
            # 保存压缩后的临时文件
            import tempfile
            tmp = tempfile.NamedTemporaryFile(suffix=".jpg", delete=False)
            tmp.write(buf.getvalue())
            tmp.close()
            upload_path = tmp.name

        result = self.upload_media(upload_path, "image", timeout=180)

        # 清理临时文件
        if upload_path != image_path:
            try:
                os.unlink(upload_path)
            except OSError:
                pass

        if result.get("ok"):
            url = result.get("data", {}).get("url", "")
            media_id = result.get("data", {}).get("media_id", "")
            return {"ok": True, "url": url, "media_id": media_id}
        return result

    def get_materials(self, material_type: str = "news",
                      offset: int = 0, count: int = 20) -> Dict[str, Any]:
        """
        获取素材列表

        :param material_type: news=图文 image=图片 video=视频 voice=语音
        :param offset: 起始位置
        :param count: 每次获取数量（1-20）
        """
        if not self.is_configured():
            return {"ok": False, "error": "未配置"}

        url = f"{self.base_url}/batchget_material"
        try:
            resp = requests.post(url, json={
                "type": material_type, "offset": offset, "count": count
            }, headers=self.headers, timeout=self.timeout)
            return resp.json()
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def get_material_count(self) -> Dict[str, Any]:
        """获取素材总数"""
        return self.call("/cgi-bin/material/get_materialcount", method="GET")

    # ── 草稿管理 ──────────────────────────────────────

    def create_draft(self, title: str, content_html: str, thumb_media_id: str,
                     author: str = "", digest: str = "",
                     show_cover_pic: int = 1,
                     content_source_url: str = "",
                     need_open_comment: int = 1,
                     only_fans_can_comment: int = 0) -> Dict[str, Any]:
        """
        创建草稿

        :param title: 文章标题（不超过32字）
        :param content_html: 文章正文HTML
        :param thumb_media_id: 封面图的 media_id
        :param author: 作者名
        :param digest: 摘要（不超过120字）
        :param show_cover_pic: 是否在正文中显示封面图
        :param content_source_url: 原文链接
        :param need_open_comment: 是否开启评论
        :param only_fans_can_comment: 是否仅粉丝可评论
        :return: {"ok": bool, "data": {"media_id": "..."}, ...}
        """
        if not self.is_configured():
            return {"ok": False, "error": "未配置"}

        # 检查文章长度
        content_len = len(content_html)
        if content_len > 50000:
            content_html = content_html[:50000]

        payload = {
            "articles": [{
                "title": title[:32],
                "thumb_media_id": thumb_media_id,
                "author": author or "",
                "digest": (digest[:120] if digest else content_html[:54].replace("\n", "").replace("<", "").replace(">", "")),
                "show_cover_pic": show_cover_pic,
                "content": content_html,
                "content_source_url": content_source_url,
                "need_open_comment": need_open_comment,
                "only_fans_can_comment": only_fans_can_comment
            }]
        }

        url = f"{self.base_url}/draft_add"
        try:
            resp = requests.post(url, json=payload, headers=self.headers, timeout=self.timeout)
            return resp.json()
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ── 已发布文章 ────────────────────────────────────

    def get_published_articles(self, offset: int = 0, count: int = 20,
                               no_content: int = 1) -> Dict[str, Any]:
        """
        获取已发布文章列表（需服务号权限，订阅号返回48001）
        """
        if not self.is_configured():
            return {"ok": False, "error": "未配置"}

        url = f"{self.base_url}/freepublish/batchget"
        try:
            resp = requests.post(url, json={
                "offset": offset, "count": count, "no_content": no_content
            }, headers=self.headers, timeout=self.timeout)
            return resp.json()
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ── 高级方法 ──────────────────────────────────────

    def get_article_list(self, offset: int = 0, count: int = 20) -> List[Dict[str, Any]]:
        """
        获取图文素材列表并提取文章信息

        :return: 文章列表，每篇包含 title, url, digest, update_time, author
        """
        result = self.get_materials("news", offset, count)
        if not result.get("ok"):
            return []

        articles = []
        for item in result.get("data", {}).get("item", []):
            news_items = item.get("content", {}).get("news_item", [])
            for news in news_items:
                articles.append({
                    "title": news.get("title", ""),
                    "url": news.get("url", ""),
                    "digest": news.get("digest", ""),
                    "author": news.get("author", ""),
                    "thumb_url": news.get("thumb_url", ""),
                    "content": news.get("content", ""),
                    "update_time": item.get("update_time", 0),
                    "media_id": item.get("media_id", "")
                })
        return articles

    # ── 健康检查 ──────────────────────────────────────

    def health_check(self, max_retries: int = 3, timeout: int = 30) -> bool:
        """健康检查（带重试，应对云托管冷启动）

        腾讯云 CloudBase Run 空闲时会缩到 0 实例，
        首次请求可能需要 10-20 秒冷启动，因此需要重试。
        """
        if not self.is_configured():
            return False
        import time as _time
        for attempt in range(max_retries):
            try:
                resp = requests.get(f"{self.base_url}/health", timeout=timeout)
                if resp.status_code == 200:
                    return True
            except Exception:
                pass
            if attempt < max_retries - 1:
                _time.sleep(5)
        return False
