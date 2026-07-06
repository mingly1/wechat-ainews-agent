import pytest
from ai_news_agent.models import ArticleItem

@pytest.fixture
def sample_items():
    return [
        ArticleItem(title="OpenAI 发布 GPT-5", url="https://example.com/1", source="HN", summary="AI重大更新"),
        ArticleItem(title="普通社会新闻", url="https://example.com/2", source="知乎", summary="无关内容"),
    ]
