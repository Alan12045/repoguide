"""BM25 keyword service and hybrid retrieval tests."""
from app.services.keyword_service import BM25, tokenize


def test_tokenize_splits_snake_camel_and_digits():
    assert tokenize("add_url_rule") == ["add", "url", "rule"]
    assert tokenize("addUrlRule") == ["add", "url", "rule"]
    assert tokenize("WSGIProxyMiddleware") == ["wsgi", "proxy", "middleware"]
    assert tokenize("http2 server") == ["http", "2", "server"]


def test_bm25_ranks_matching_document_first():
    docs = [
        tokenize("def route(url): map a url to a view function"),
        tokenize("completely unrelated content about potato soup"),
    ]
    scores = BM25(docs).scores(tokenize("url route"))
    assert scores[0] > 0
    assert scores[0] > scores[1]


def test_bm25_zero_for_absent_terms():
    scores = BM25([tokenize("alpha beta gamma")]).scores(tokenize("zzz qqq"))
    assert scores == [0.0]
