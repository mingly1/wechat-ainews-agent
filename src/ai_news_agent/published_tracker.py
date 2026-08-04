"""
发布去重追踪器

维护已发布文章的索引（按 URL MD5 哈希），避免同一条新闻
重复写入微信公众号草稿箱。

索引文件保存在 data/published_tracker.json。
"""
import json
import hashlib
import logging
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional

from .config import DATA_DIR

log = logging.getLogger(__name__)

TRACKER_FILE = DATA_DIR / "published_tracker.json"
# 保留最近 60 天的记录
KEEP_DAYS = 60


class PublishedTracker:
    """已发布文章追踪器，基于本地 JSON 文件。"""

    def __init__(self, tracker_path: Path = TRACKER_FILE):
        self._path = tracker_path
        self._data: dict[str, dict] = self._load()

    # ── 公开方法 ──────────────────────────────────────────

    def is_published(self, url: str) -> bool:
        """根据 URL 判断是否已发布过。"""
        key = self._url_hash(url)
        return key in self._data

    def mark_published(self, url: str, title: str, draft_media_id: str = "") -> None:
        """记录一条新闻为已发布。"""
        key = self._url_hash(url)
        self._data[key] = {
            "url": url,
            "title": title,
            "draft_media_id": draft_media_id,
            "published_at": datetime.now(timezone(timedelta(hours=8))).isoformat(),
        }
        self._save()

    def list_published(self) -> list[dict]:
        """返回所有已发布记录。"""
        return list(self._data.values())

    def count(self) -> int:
        return len(self._data)

    def cleanup(self, keep_days: int = KEEP_DAYS) -> int:
        """清理超过 keep_days 的旧记录，返回清理数量。"""
        cutoff = datetime.now(timezone(timedelta(hours=8))).isoformat()
        # 使用日期比较
        cutoff_dt = datetime.now(timezone(timedelta(hours=8))) - timedelta(days=keep_days)
        before = len(self._data)
        self._data = {
            k: v
            for k, v in self._data.items()
            if _parse_iso(v.get("published_at", "")) >= cutoff_dt
        }
        removed = before - len(self._data)
        if removed:
            self._save()
            log.info("🧹 清理了 %s 条过期发布记录", removed)
        return removed

    # ── 内部 ──────────────────────────────────────────────

    @staticmethod
    def _url_hash(url: str) -> str:
        return hashlib.md5(url.encode()).hexdigest()[:16]

    def _load(self) -> dict:
        if self._path.exists():
            try:
                data = json.loads(self._path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
            except (json.JSONDecodeError, OSError) as e:
                log.warning("⚠️ 发布追踪文件损坏，重置: %s", e)
        return {}

    def _save(self) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self._path.write_text(
            json.dumps(self._data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )


def _parse_iso(iso_str: str) -> datetime:
    """解析 ISO 时间字符串，解析失败返回远早时间。"""
    try:
        return datetime.fromisoformat(iso_str)
    except (ValueError, TypeError):
        return datetime.min.replace(tzinfo=timezone.utc)
