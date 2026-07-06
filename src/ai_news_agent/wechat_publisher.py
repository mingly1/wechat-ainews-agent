import os
import json
import requests
from .config import WECHAT_APPID, WECHAT_APPSECRET, WECHAT_AUTHOR, COVER_IMAGE_PATH
from .converter import md_to_wechat_html

class WeChatPublisher:
    def __init__(self):
        self.appid = WECHAT_APPID
        self.secret = WECHAT_APPSECRET
        self.token = self._get_access_token()

    def _get_access_token(self):
        url = f"https://api.weixin.qq.com/cgi-bin/token?grant_type=client_credential&appid={self.appid}&secret={self.secret}"
        res = requests.get(url).json()
        if "access_token" in res:
            print("✅ 获取 access_token 成功")
            return res["access_token"]
        raise Exception(f"获取 access_token 失败: {res}")

    def _upload_permanent_media(self, image_path: str) -> str:
        if not os.path.exists(image_path):
            raise Exception(f"封面图不存在: {image_path}")
        url = f"https://api.weixin.qq.com/cgi-bin/material/add_material?access_token={self.token}&type=image"
        with open(image_path, "rb") as f:
            res = requests.post(url, files={"media": f}).json()
        if "media_id" in res:
            print(f"✅ 封面图上传成功, media_id: {res['media_id']}")
            return res["media_id"]
        raise Exception(f"上传封面图失败: {res}")

    def create_draft(self, title: str, md_content: str, digest: str = "",
                     cover_path: str = "") -> str:
        """创建草稿

        Args:
            cover_path: 封面图路径，为空则使用配置中的 COVER_IMAGE_PATH
        """
        content_html = md_to_wechat_html(md_content)
        image_path = cover_path or COVER_IMAGE_PATH
        thumb_media_id = self._upload_permanent_media(image_path)
        url = f"https://api.weixin.qq.com/cgi-bin/draft/add?access_token={self.token}"
        payload = {
            "articles": [{
                "title": title[:32],
                "thumb_media_id": thumb_media_id,
                "author": WECHAT_AUTHOR[:16],
                "digest": digest[:120] if digest else md_content[:54].replace("\n", ""),
                "show_cover_pic": 1,
                "content": content_html,
                "content_source_url": "",
                "need_open_comment": 1,
                "only_fans_can_comment": 0
            }]
        }
        headers = {"Content-Type": "application/json"}
        res = requests.post(
            url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers=headers
        ).json()
        if "media_id" in res:
            print(f"🎉 草稿创建成功! media_id: {res['media_id']}")
            return res["media_id"]
        raise Exception(f"创建草稿失败: {res}")