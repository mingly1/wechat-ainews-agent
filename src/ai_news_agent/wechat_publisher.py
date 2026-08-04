"""
微信公众号发布器

优先使用微信云托管中转服务（无需 access_token / IP白名单），
中转不可用时降级为直接 access_token 调用。
"""

import os
import json
import time
import logging
import requests

from .config import (
    WECHAT_APPID, WECHAT_APPSECRET, WECHAT_AUTHOR, COVER_IMAGE_PATH,
    WX_RELAY_URL, WX_RELAY_KEY, WX_RELAY_ENABLED,
)
from .converter import md_to_wechat_html
from .wx_relay_client import WxRelayClient, _truncate_by_bytes

log = logging.getLogger(__name__)


class WeChatPublisher:
    def __init__(self):
        self.appid = WECHAT_APPID
        self.secret = WECHAT_APPSECRET

        # 优先使用中转服务
        self.relay: WxRelayClient | None = None
        if WX_RELAY_ENABLED:
            self.relay = WxRelayClient(WX_RELAY_URL, WX_RELAY_KEY)
            if self.relay.health_check():
                log.info("✅ 微信中转服务已就绪")
            else:
                # 健康检查失败仍保留 relay（可能只是冷启动延迟），
                # 实际 API 调用时再判断；GitHub Actions 直连必失败（IP 不在白名单）
                log.warning("⚠️ 微信中转服务健康检查未通过，仍将尝试使用中转（可能冷启动中）")

        # 直连 access_token（仅当中转完全未配置时才需要）
        self.token = None
        if self.relay is None:
            self.token = self._get_access_token()

    # ── 降级用：直连获取 access_token ──────────────────

    def _get_access_token(self):
        url = f"https://api.weixin.qq.com/cgi-bin/token?grant_type=client_credential&appid={self.appid}&secret={self.secret}"
        res = requests.get(url, timeout=15).json()
        if "access_token" in res:
            log.info("✅ 获取 access_token 成功（直连模式）")
            return res["access_token"]
        raise Exception(f"获取 access_token 失败: {res}")

    def _upload_permanent_media_direct(self, image_path: str) -> str:
        """直连上传封面图（降级用）"""
        if not os.path.exists(image_path):
            raise Exception(f"封面图不存在: {image_path}")
        url = f"https://api.weixin.qq.com/cgi-bin/material/add_material?access_token={self.token}&type=image"
        with open(image_path, "rb") as f:
            res = requests.post(url, files={"media": f}, timeout=30).json()
        if "media_id" in res:
            log.info("✅ 封面图上传成功 (直连), media_id: %s", res["media_id"])
            return res["media_id"]
        raise Exception(f"上传封面图失败: {res}")

    def _create_draft_direct(self, payload: dict) -> str:
        """直连创建草稿（降级用）"""
        url = f"https://api.weixin.qq.com/cgi-bin/draft/add?access_token={self.token}"
        headers = {"Content-Type": "application/json"}
        res = requests.post(
            url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers=headers,
            timeout=30,
        ).json()
        if "media_id" in res:
            log.info("🎉 草稿创建成功 (直连)! media_id: %s", res["media_id"])
            return res["media_id"]
        raise Exception(f"创建草稿失败: {res}")

    # ── 对外接口 ──────────────────────────────────────

    def _upload_cover(self, image_path: str) -> str:
        """上传封面图，返回 media_id"""
        if self.relay:
            result = self.relay.upload_media(image_path, "image")
            if result.get("ok"):
                media_id = result.get("data", {}).get("media_id", "")
                if media_id:
                    log.info("✅ 封面图上传成功 (中转), media_id: %s", media_id)
                    return media_id
                log.error("中转上传返回无 media_id: %s", result)
            else:
                log.warning("⚠️ 中转上传失败: %s，降级为直连", result.get("error"))

        # 直连降级
        return self._upload_permanent_media_direct(image_path)

    def create_draft(self, title: str, md_content: str, digest: str = "",
                     cover_path: str = "", long_image_path: str = "") -> str:
        """创建草稿（支持嵌入画册长图）

        Args:
            cover_path: 封面图路径，为空则使用配置中的 COVER_IMAGE_PATH
            long_image_path: 画册长图路径，提供时会上传并嵌入到正文顶部。
                             注意：长图已包含所有 panel 文字，因此草稿正文**只放长图**，
                             **不附加 md_content 的文字版**，避免与长图内容重复。
        Returns:
            media_id (草稿ID)
        """
        # 长图已包含全部内容 → 正文只放长图 + 简短结尾
        if long_image_path and os.path.exists(long_image_path):
            if self.relay:
                log.info("📤 上传画册长图: %s", long_image_path)
                img_result = self.relay.upload_content_image(long_image_path)
                if img_result.get("ok") and img_result.get("url"):
                    img_url = img_result["url"]
                    log.info("✅ 长图上传成功, url: %s...", img_url[:60])
                    # 不再拼接 md_content，避免与长图内容重复
                    content_html = (
                        f'<section style="font-family:-apple-system,BlinkMacSystemFont,'
                        f"'PingFang SC','Helvetica Neue',sans-serif;"
                        f'max-width:677px;margin:0 auto;padding:0;background:#ffffff;">'
                        f'<img src="{img_url}" style="width:100%;display:block;" />'
                        f'<div style="padding:24px 16px 8px;text-align:center;'
                        f'color:#888;font-size:14px;line-height:1.8;">'
                        f'<p style="margin:0 0 6px 0;">— 本期完 —</p>'
                        f'<p style="margin:0;font-size:12px;color:#bbb;">'
                        f'本文来自 嬴小六 · AI 每日观察</p>'
                        f'</div>'
                        f'</section>'
                    )
                else:
                    log.warning("⚠️ 长图上传失败: %s，回退为纯文字版", img_result.get("error"))
                    content_html = md_to_wechat_html(md_content)
            else:
                log.warning("⚠️ 中转服务不可用，跳过长图嵌入，使用纯文字版")
                content_html = md_to_wechat_html(md_content)
        else:
            # 没传长图 → 用文字版
            content_html = md_to_wechat_html(md_content)

        # 检查文章长度
        content_len = len(content_html)
        if content_len > 50000:
            log.warning("⚠️ 文章内容过长（%s 字符），截断至 50000", content_len)
            content_html = content_html[:50000]

        # 上传封面图
        image_path = cover_path or COVER_IMAGE_PATH
        thumb_media_id = self._upload_cover(image_path)

        digest_text = (digest[:120] if digest
                       else md_content[:54].replace("\n", "").replace("#", "").replace(">", ""))

        # ── 中转模式 ──
        if self.relay:
            for attempt in range(3):
                result = self.relay.create_draft(
                    title=title,
                    content_html=content_html,
                    thumb_media_id=thumb_media_id,
                    author=WECHAT_AUTHOR,
                    digest=digest_text,
                    show_cover_pic=1,
                    need_open_comment=1,
                    only_fans_can_comment=0,
                )

                if result.get("ok"):
                    media_id = result.get("data", {}).get("media_id", "")
                    if media_id:
                        log.info("🎉 草稿创建成功 (中转)! media_id: %s", media_id)
                        return media_id

                errcode = result.get("data", {}).get("errcode")
                errmsg = result.get("data", {}).get("errmsg", result.get("error", ""))

                if errcode == 53402 and attempt < 2:
                    log.warning("⚠️ 草稿篇剪失败（尝试 %s/3），5 秒后重试...", attempt + 1)
                    time.sleep(5)
                    continue

                log.error("❌ 中转创建草稿失败: errcode=%s, errmsg=%s", errcode, errmsg)

                # 尝试降级
                if self.token:
                    log.info("⬇️ 降级为直连模式创建草稿...")
                    break
                raise Exception(f"中转创建草稿失败: errcode={errcode}, errmsg={errmsg}")

        # ── 直连模式 ──
        payload = {
            "articles": [{
                "title": title[:32],
                "thumb_media_id": thumb_media_id,
                "author": WECHAT_AUTHOR,
                "digest": digest_text,
                "show_cover_pic": 1,
                "content": content_html,
                "content_source_url": "",
                "need_open_comment": 1,
                "only_fans_can_comment": 0
            }]
        }

        for attempt in range(3):
            try:
                media_id = self._create_draft_direct(payload)
                return media_id
            except Exception as e:
                if attempt == 2:
                    raise
                log.warning("⚠️ 创建草稿异常（尝试 %s/3），5 秒后重试: %s", attempt + 1, e)
                time.sleep(5)

        raise Exception("创建草稿重试失败")
