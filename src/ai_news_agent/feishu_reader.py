"""
飞书多维表格读取模块

从飞书比特表格中读取"最终入选"的新闻条目，
替代 RSS 抓取作为主数据源。
"""
import time
import logging
from datetime import datetime, timedelta, timezone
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
    FEISHU_FIELD_DATE,
    FEISHU_MAX_DAYS,
)

log = logging.getLogger(__name__)

TOKEN_URL = "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal"
LIST_URL = (
    "https://open.feishu.cn/open-apis/bitable/v1/apps/{app_token}/tables/{table_id}/records"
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

    def fetch_selected_news(self, max_records: int = 2000, max_days: int = FEISHU_MAX_DAYS) -> list[ArticleItem]:
        """
        从飞书表格拉取所有记录，本地过滤出「最终入选」且日期在最近 N 天内的新闻。
        （使用 List API，分页稳定可靠）

        Args:
            max_records: 拉取上限
            max_days: 只看最近 N 天（含今天）的新闻；设为 0 或负数则不过滤日期
        """
        token = self._get_tenant_token()
        url = LIST_URL.format(app_token=FEISHU_APP_TOKEN, table_id=FEISHU_TABLE_ID)

        headers = {
            "Authorization": f"Bearer {token}",
        }

        # 拉取全部记录（List API 分页），最多 max_records 条
        all_records: list[dict] = []
        page_size = min(max_records, 500)
        page_token: Optional[str] = None

        while True:
            params: dict = {"page_size": page_size}
            if page_token:
                params["page_token"] = page_token

            resp = requests.get(url, headers=headers, params=params, timeout=30)
            data = resp.json()
            if data.get("code") != 0:
                raise RuntimeError(
                    f"飞书表格查询失败: code={data.get('code')}, msg={data.get('msg')}"
                )

            body = data.get("data", {})
            items = body.get("items", [])
            all_records.extend(items)
            total = body.get("total", "?")
            log.info("📄 飞书分页: %s/%s 条", len(all_records), total)

            if not body.get("has_more"):
                break
            page_token = body.get("page_token")
            if not page_token or len(all_records) >= max_records:
                break

        # ── 计算时间范围 ──────────────────────────────────
        cut_off = None
        if max_days > 0 and FEISHU_FIELD_DATE:
            tz_cst = timezone(timedelta(hours=8))
            cut_off = datetime.now(tz_cst).replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=max_days - 1)
            log.info("📅 日期筛选：%s ～ 今天（最近 %s 天，字段: %s）",
                     cut_off.strftime("%Y-%m-%d"), max_days, FEISHU_FIELD_DATE)
        elif max_days > 0 and not FEISHU_FIELD_DATE:
            log.info("📅 FEISHU_FIELD_DATE 未配置，跳过日期过滤")

        # ── 本地过滤（状态 + 日期）────────────────────────
        selected = []
        status_total = 0
        date_fail_parse = 0
        date_fail_old = 0

        for rec in all_records:
            fields = rec.get("fields", {})

            # 状态过滤：「最终入选」
            status_val = self._get_field(fields, FEISHU_FIELD_STATUS)
            if not status_val or FEISHU_FILTER_VALUE not in status_val:
                continue
            status_total += 1

            # 日期过滤：只保留 cut_off 之后的记录
            if cut_off:
                item_date = self._parse_date_field(fields)
                if item_date is None:
                    date_fail_parse += 1
                    continue
                if item_date < cut_off:
                    date_fail_old += 1
                    continue

            item = self._record_to_item(fields)
            if item:
                selected.append(item)

        log.info("📊 「最终入选」共 %s 条: 解析失败 %s, 早于 %s %s 条, 符合日期 %s 条",
                 status_total, date_fail_parse,
                 cut_off.date() if cut_off else "N/A", date_fail_old,
                 len(selected))
        log.info("✅ 飞书共 %s 条，其中「%s」且符合日期范围 %s 条",
                 len(all_records), FEISHU_FILTER_VALUE, len(selected))
        return selected

    # ── 字段映射 ──────────────────────────────────────────

    def _parse_date_field(self, fields: dict) -> Optional[datetime]:
        """从字段中解析日期，返回 datetime（北京时间）或无。

        Feishu 日期字段可能是: Unix 时间戳(int)、ISO 字符串、Feishu 富文本数组。
        """
        raw = fields.get(FEISHU_FIELD_DATE)
        if raw is None:
            return None

        tz_cst = timezone(timedelta(hours=8))

        # Feishu 日期字段: 整数时间戳（秒）
        if isinstance(raw, (int, float)):
            return datetime.fromtimestamp(raw, tz=tz_cst)

        # 字符串
        if isinstance(raw, str):
            raw = raw.strip().replace("T", " ").rstrip("Z")
            # ISO / 常见日期格式
            date_formats = [
                "%Y-%m-%d %H:%M:%S",     # 2026-07-15 21:00:00
                "%Y-%m-%d %H:%M:%S%z",   # 2026-07-15 21:00:00+0800
                "%Y-%m-%d %H:%M",        # 2026-07-14 10:00  ← 你的格式
                "%Y-%m-%d",              # 2026-07-15
                "%Y/%m/%d",              # 2026/07/15
                "%Y年%m月%d日",           # 2026年07月15日
                "%Y.%m.%d",              # 2026.07.15
            ]
            for fmt in date_formats:
                try:
                    dt = datetime.strptime(raw.strip(), fmt)
                    return dt.replace(tzinfo=tz_cst)
                except ValueError:
                    continue

        # Feishu 富文本数组 [{"text": "2026-07-14", "type": "text"}]
        if isinstance(raw, list):
            texts = []
            for item in raw:
                if isinstance(item, dict):
                    texts.append(item.get("text", ""))
            combined = " ".join(texts).strip()
            if combined:
                return self._parse_date_field({FEISHU_FIELD_DATE: combined})

        return None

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

        # 提取日期
        item_date = self._parse_date_field(fields)
        published = item_date.strftime("%Y-%m-%d") if item_date else ""

        return ArticleItem(
            title=str(title).strip(),
            url=str(url).strip(),
            source=str(source).strip(),
            summary=str(summary).strip()[:500],
            published=published,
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
