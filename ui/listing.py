"""What search engines and link previews show for Askbase.

Streamlit serves the same empty page for every app, titled "Streamlit", and fills it in with JavaScript. The image build runs this
file once to put Askbase's title, description and portfolio link into that page. It fails the build if an upgrade changes the page."""
import html
from pathlib import Path

URL = "https://askbase.hamzacodes.dev/"
PORTFOLIO = "https://hamzacodes.dev"
TITLE = "Askbase: ask a Postgres database in plain English"
DESCRIPTION = ("Ask questions about a sample online shop in plain English. Askbase writes the SQL, checks that it can only read data, "
               "and shows it with every answer.")

HEAD = f"""<title>{TITLE}</title>
    <meta name="description" content="{html.escape(DESCRIPTION)}" />
    <link rel="canonical" href="{URL}" />
    <meta property="og:type" content="website" />
    <meta property="og:url" content="{URL}" />
    <meta property="og:title" content="{TITLE}" />
    <meta property="og:description" content="{html.escape(DESCRIPTION)}" />"""
BODY = f"""<noscript>
      <h1>Askbase</h1>
      <p>{html.escape(DESCRIPTION)}</p>
      <p>Built by <a href="{PORTFOLIO}">Hamza Hameed</a>, a Python backend and AI engineer in Lahore.
        <a href="{PORTFOLIO}/projects/askbase">Read how Askbase works</a>.</p>"""


def describe(page: str) -> str:
    for old, new in (("<title>Streamlit</title>", HEAD), ("<noscript>", BODY)):
        if page.count(old) != 1:
            raise ValueError(f"Streamlit's index.html changed: expected exactly one {old}")
        page = page.replace(old, new)
    return page


if __name__ == "__main__":
    import streamlit

    index = Path(streamlit.__file__).parent / "static" / "index.html"
    index.write_text(describe(index.read_text(encoding="utf-8")), encoding="utf-8")
