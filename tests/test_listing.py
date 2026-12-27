"""What search engines get: the HTML the server sends before any JavaScript, and the portfolio link on the page."""
import sys
from html.parser import HTMLParser
from pathlib import Path

import pytest

streamlit = pytest.importorskip("streamlit")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ui"))

import listing  # noqa: E402

SHELL = (Path(streamlit.__file__).parent / "static" / "index.html").read_text(encoding="utf-8")


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.titles, self.meta, self.links, self.canonical, self._in_title = [], {}, [], [], False
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "title":
            self._in_title = True
        elif tag == "meta" and "content" in a:
            self.meta[a.get("name") or a.get("property")] = a["content"]
        elif tag == "a":
            self.links.append(a.get("href"))
        elif tag == "link" and a.get("rel") == "canonical":
            self.canonical.append(a["href"])

    def handle_endtag(self, tag):
        self._in_title = self._in_title and tag != "title"

    def handle_data(self, data):
        if self._in_title:
            self.titles.append(data)


def test_served_html_says_what_askbase_is_and_links_to_the_portfolio():
    page = Page(listing.describe(SHELL))
    assert len(page.titles) == 1 and page.titles[0].startswith("Askbase") and "Postgres" in page.titles[0]
    assert len(page.titles[0]) <= 60
    assert "plain English" in page.meta["description"] and len(page.meta["description"]) <= 160
    assert page.meta["og:title"] == page.titles[0] and page.meta["og:description"] == page.meta["description"]
    assert page.canonical == ["https://askbase.hamzacodes.dev/"]
    assert "https://hamzacodes.dev" in page.links


def test_the_places_nginx_and_streamlit_hook_into_are_kept():
    out = listing.describe(SHELL)
    assert out.count("</title>") == 1 and out.count('<div id="root"></div>') == 1  # homelab's streamlit-boot.inc looks for both
    assert "./static/js/index." in out


def test_a_changed_streamlit_page_fails_the_build():
    with pytest.raises(ValueError, match="Streamlit"):
        listing.describe(SHELL.replace("<title>Streamlit</title>", "<title>Other</title>"))


def test_the_image_build_applies_it():
    assert "python ui/listing.py" in (ROOT / "Dockerfile").read_text()


def test_the_open_page_keeps_the_title_and_shows_the_portfolio_link(monkeypatch):
    from streamlit.testing.v1 import AppTest
    seen = {}
    monkeypatch.setattr(streamlit, "set_page_config", lambda **kw: seen.update(kw))
    monkeypatch.setenv("ASKBASE_API_URL", "http://127.0.0.1:9")
    page = AppTest.from_file(str(ROOT / "ui" / "app.py"), default_timeout=30).run()
    assert not page.exception
    assert seen["page_title"] == listing.TITLE
    mast = next(m.value for m in page.markdown if "ab-mast" in m.value and "<header" in m.value)
    assert 'href="https://hamzacodes.dev"' in mast and "Hamza Hameed" in mast
