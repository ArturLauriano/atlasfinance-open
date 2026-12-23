from __future__ import annotations

import app.services.news_calendar_service as ncs


class _DummyResponse:
    def __init__(self, xml_text: str) -> None:
        self.content = xml_text.encode("utf-8")
        self.text = xml_text
        self.status_code = 200

    def raise_for_status(self) -> None:
        return None


def test_get_news_headlines_wsj_parsing_and_order(monkeypatch):
    markets_xml = """<?xml version="1.0" encoding="UTF-8"?>
<rss><channel>
  <item>
    <title>Markets headline A</title>
    <link>https://example.com/markets-a</link>
    <pubDate>Fri, 20 Feb 2026 10:00:00 +0000</pubDate>
    <description><![CDATA[<p>Markets summary A</p>]]></description>
  </item>
</channel></rss>
"""
    world_xml = """<?xml version="1.0" encoding="UTF-8"?>
<rss><channel>
  <item>
    <title>World headline B</title>
    <link>https://example.com/world-b</link>
    <pubDate>Fri, 20 Feb 2026 11:00:00 +0000</pubDate>
    <description><![CDATA[<p>World summary B</p>]]></description>
  </item>
</channel></rss>
"""
    empty_xml = """<?xml version="1.0" encoding="UTF-8"?><rss><channel></channel></rss>"""

    def fake_get(url: str, timeout: int = 8, headers: dict[str, str] | None = None):
        del timeout, headers
        if "RSSMarketsMain" in url:
            return _DummyResponse(markets_xml)
        if "RSSWorldNews" in url:
            return _DummyResponse(world_xml)
        if "socialeconomyfeed" in url or "socialpoliticsfeed" in url:
            return _DummyResponse(empty_xml)
        raise RuntimeError(f"Unexpected URL: {url}")

    monkeypatch.setattr(ncs.requests, "get", fake_get)
    ncs._cached_wsj_news.cache_clear()

    rows = ncs.get_news_headlines(limit=20)
    assert len(rows) == 2
    assert rows[0].headline == "World headline B"
    assert rows[0].category == "world"
    assert rows[1].category == "markets"
    assert rows[0].summary == "World summary B"
    assert "wsj" in rows[0].tags


def test_get_news_headlines_wsj_fetch_error(monkeypatch):
    def fake_get(url: str, timeout: int = 8, headers: dict[str, str] | None = None):
        del url, timeout, headers
        raise RuntimeError("network error")

    monkeypatch.setattr(ncs.requests, "get", fake_get)
    ncs._cached_wsj_news.cache_clear()

    rows = ncs.get_news_headlines(limit=10)
    assert rows == []


def test_get_news_lead_paragraph_from_html(monkeypatch):
    html = """
<html><body>
  <main><article><section>
    <p>Short</p>
    <p>KYIV, Ukraine-Russian drone teams had turned the road supplying troops into a terrifying gantlet.</p>
  </section></article></main>
</body></html>
"""

    def fake_get(url: str, timeout: int = 12, headers: dict[str, str] | None = None, allow_redirects: bool = True):
        del url, timeout, headers, allow_redirects
        return _DummyResponse(html)

    monkeypatch.setattr(ncs.requests, "get", fake_get)
    ncs._cached_news_lead_paragraph.cache_clear()

    paragraph = ncs.get_news_lead_paragraph("https://www.wsj.com/world/example")
    assert paragraph is not None
    assert paragraph.startswith("KYIV, Ukraine")


def test_get_news_lead_paragraph_rejects_non_wsj():
    ncs._cached_news_lead_paragraph.cache_clear()
    paragraph = ncs.get_news_lead_paragraph("https://example.com/article")
    assert paragraph is None
