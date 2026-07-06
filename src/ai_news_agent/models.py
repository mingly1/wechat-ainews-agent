from dataclasses import dataclass, asdict
import hashlib
from datetime import datetime

@dataclass
class ArticleItem:
    """原始新闻条目"""
    title: str
    url: str
    source: str
    summary: str = ""
    published: str = ""
    content: str = ""
    crawled_at: str = ""

    @property
    def id(self) -> str:
        return hashlib.md5(self.url.encode()).hexdigest()[:10]

    def to_dict(self):
        return asdict(self)