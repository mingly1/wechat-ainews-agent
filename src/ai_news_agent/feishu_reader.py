"""
飞书多维表格读取模块

从飞书比特表格中读取"最终入选"的新闻条目，
替代 RSS 抓取作为主数据源。
"""
import time
import logging
from datetime import datetime
from typing import Optional

import requests

from .models import ArticleItem
from .config import (
    FEISHU_APP_ID,
    FEISHU_APP_SECRET,
    FEISHU_APP_TOKEN,
    FEISHU_TABLE_ID,
    FEISHU_FIELD_TITLE,
    FEISHU_FIELD_URL,
    FEISHU_FIELD_SOURCE,
    FEISHU_FIELD_SUMMARY,
    FEISHU_FIELD_STATUS,
    FEISHU_FILTER_VALUE,
)

log = logging.getLogger(__name__)

TOKEN_URL = "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal"
SEARCH_URL = (
    "https://open.feishu.cn/open-apis/bitable/v1/apps/{app_token}/tables/{table_id}/records/search"
)


class FeishuReader:
    """飞书多维表格读取器"""

    def __init__(self):
        self._token: Optional[str] = None
        self._token_expires_at: float = 0

    # ── 鉴权 ──────────────────────────────────────────────

    def _get_tenant_token(self) -> str:
        """获取 tenant_access_token（带缓存）"""
        if self._token and time.time() < self._token_expires_at - 60:
            return self._token

        if not FEISHU_APP_ID or not FEISHU_APP_SECRET:
            raise ValueError(
                "FEISHU_APP_ID / FEISHU_APP_SECRET 未配置，请检查 .env"
            )

        resp = requests.post(
            TOKEN_URL,
            json={"app_id": FEISHU_APP_ID, "app_secret": FEISHU_APP_SECRET},
            timeout=10,
        )
        data = resp.json()
        if data.get("code") != 0:
            raise RuntimeError(f"飞书鉴权失败: {data}")

        self._token = data["tenant_access_token"]
        self._token_expires_at = time.time() + data.get("expire", 7200)
        log.info("✅ 飞书 tenant_access_token 获取成功")
        return self._token

    # ── 查询 ──────────────────────────────────────────────

    def fetch_selected_news(self, max_records: int = 50) -> list[ArticleItem]:
        """
        从飞书表格拉取所有记录，本地过滤出「最终入选」的新闻。
        （飞书 search API 的 filter 对多值文本字段支持不稳定，故采用本地过滤）
        """
        token = self._get_tenant_token()
        url = SEARCH_URL.format(app_token=FEISHU_APP_TOKEN, table_id=FEISHU_TABLE_ID)

        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }

        # 拉取全部记录（不分页，max_records 作为上限）
        all_records: list[dict] = []
        page_token: Optional[str] = None
        while True:
            payload: dict = {"page_size": min(max_records, 50)}
            if page_token:
                payload["page_token"] = page_token

            resp = requests.post(url, headers=headers, json=payload, timeout=30)
            data = resp.json()
            if data.get("code") != 0:
                raise RuntimeError(
                    f"飞书表格查询失败: code={data.get('code')}, msg={data.get('msg')}"
                )

            items = data.get("data", {}).get("items", [])
            all_records.extend(items)
            log.info("📄 飞书分页: 已获取 %s 条", len(all_records))

            if not data.get("data", {}).get("has_more"):
                break
            page_token = data["data"].get("page_token")
            if len(all_records) >= max_records:
                break

        # ── 本地过滤 ──────────────────────────────────────
        selected = []
        for rec in all_records:
            fields = rec.get("fields", {})
            status_val = self._get_field(fields, FEISHU_FIELD_STATUS)
            if status_val and FEISHU_FILTER_VALUE in status_val:
                item = self._record_to_item(fields)
                if item:
                    selected.append(item)

        log.info(
            "✅ 飞书共 %s 条，其中「%s」%s 条",
            len(all_records),
            FEISHU_FILTER_VALUE,
            len(selected),
        )
        return selected

    # ── 字段映射 ──────────────────────────────────────────

    def _record_to_item(self, fields: dict) -> Optional[ArticleItem]:
        """将飞书记录 fields 映射为 ArticleItem"""
        title = self._get_field(fields, FEISHU_FIELD_TITLE)
        url = self._get_field(fields, FEISHU_FIELD_URL)
        if not title or not url:
            return None  # 标题或链接为空时跳过

        source = self._get_field(fields, FEISHU_FIELD_SOURCE) or url.split("/")[2]
        summary = self._get_field(fields, FEISHU_FIELD_SUMMARY) or ""

        # 摘要可能是多值文本，取第一段
        if isinstance(summary, list):
            summary = " ".join(str(s) for s in summary)

        return ArticleItem(
            title=str(title).strip(),
            url=str(url).strip(),
            source=str(source).strip(),
            summary=str(summary).strip()[:500],
            crawled_at=datetime.now().isoformat(),
        )

    @staticmethod
    def _get_field(fields: dict, key: Optional[str]) -> Optional[str]:
        """安全获取字段值，兼容 Feishu 的各种返回值格式"""
        if not key:
            return None
        val = fields.get(key)
        if val is None:
            return None

        # Feishu 文本字段格式: [{"text": "实际内容", "type": "text"}]
        if isinstance(val, list):
            texts = []
            for item in val:
                if isinstance(item, dict):
                    texts.append(item.get("text", "") or str(item))
                else:
                    texts.append(str(item))
            return " ".join(texts).strip() or None

        if isinstance(val, dict):
            return val.get("text") or val.get("link") or str(val)

        return str(val)
