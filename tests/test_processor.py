from ai_news_agent.processor import deduplicate, clean_html, filter_by_keyword

def test_clean_html():
    assert clean_html("<p>hello</p>") == "hello"

def test_deduplicate(sample_items):
    dup = sample_items + sample_items
    assert len(deduplicate(dup)) == 2