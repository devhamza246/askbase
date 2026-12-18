"""The guided tour: first-visit auto start, spotlight/popup, keyboard, focus trap, remembered dismissal, phone docking.

Runs in a real browser against a stand-in page that has Streamlit's test ids; skipped when playwright is not installed."""
import html
import json
import os
import sys
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
sync_api = pytest.importorskip("playwright.sync_api")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ui"))

import tour  # noqa: E402

STEPS = [
    {"title": "Welcome", "body": "Intro, no target."},
    {"sel": '[data-testid="stSidebar"] h3', "text": "Try a question", "wait": True, "title": "One", "body": "In the sidebar."},
    {"sel": '[data-testid="stChatInput"]', "wait": True, "title": "Two", "body": "The input."},
    {"sel": '[data-testid="stSidebar"] button', "text": "Take the tour", "title": "Three", "body": "Replay."},
]


def page_html(extra_body="", nonce=0, guard='[data-testid="stChatMessage"]', delay=50, collapsed="false"):
    script = tour.build_script("demo", STEPS, nonce=nonce, delay_ms=delay, guard=guard)
    return f"""<!doctype html><html><body style="margin:0;font-family:sans-serif">
<aside data-testid="stSidebar" data-collapsed="__COLLAPSED__" style="position:fixed;left:0;top:0;bottom:0;width:260px;padding:16px;box-sizing:border-box;background:#eee;transition:none">
  <button data-testid="stSidebarCollapseButton" onclick="sb.dataset.collapsed='true'">collapse</button>
  <button>Take the tour</button><h3>Try a question</h3></aside>
<button data-testid="stExpandSidebarButton" onclick="sb.dataset.collapsed='false'" style="position:fixed;left:0;top:0">open</button>
<style>[data-collapsed=true]{{display:none}}</style><script>var sb=document.querySelector('[data-testid=stSidebar]')</script>
<main style="margin-left:280px;height:1200px"><div data-testid="stChatInput" style="position:fixed;bottom:20px;left:300px;right:20px;height:48px;background:#ddd"><textarea></textarea></div>{extra_body}</main>
<iframe style="display:none" srcdoc="{html.escape(script, quote=True)}"></iframe></body></html>""".replace("__COLLAPSED__", collapsed)


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH") or None)
        yield b
        b.close()


def new_page(browser, content, width=1280, height=800, reduced=False):
    ctx = browser.new_context(viewport={"width": width, "height": height}, reduced_motion="reduce" if reduced else "no-preference")
    page = ctx.new_page()
    load(page, content)
    return page


def load(page, content):
    """Serve the page from a real origin (about:blank has no localStorage)."""
    page.route("http://demo.test/**", lambda r: r.fulfill(body=content, content_type="text/html"))
    page.goto("http://demo.test/")


def title(page):
    return page.locator("#tour-title").inner_text()


def test_starts_by_itself_on_first_visit_and_walks_through(browser):
    page = new_page(browser, page_html())
    page.wait_for_selector("#tour-card")
    assert title(page) == "Welcome" and page.locator("#tour-card .n").inner_text() == "Step 1 of 4"
    assert page.locator("#tour-hole").evaluate("e => getComputedStyle(e).display") == "none"
    page.keyboard.press("ArrowRight")
    assert title(page) == "One"
    hole, target = page.locator("#tour-hole").bounding_box(), page.locator("h3").bounding_box()
    assert hole["x"] <= target["x"] and hole["y"] <= target["y"] and hole["x"] + hole["width"] >= target["x"] + target["width"]
    page.keyboard.press("ArrowRight")
    assert title(page) == "Two"
    page.keyboard.press("ArrowLeft")
    assert title(page) == "One"
    live = page.locator("#tour-live")
    assert live.get_attribute("aria-live") == "polite" and "Step 2 of 4" in live.inner_text()
    dlg = page.locator("#tour-card")
    assert dlg.get_attribute("role") == "dialog" and dlg.get_attribute("aria-modal") == "true"


def test_done_skip_and_escape_are_remembered(browser):
    for how in ("done", "skip", "esc"):
        page = new_page(browser, page_html())
        page.wait_for_selector("#tour-card")
        if how == "done":
            for _ in range(3):
                page.click("#tour-card .p")
            assert page.locator("#tour-card .p").inner_text() == "Done"
            page.click("#tour-card .p")
        elif how == "skip":
            page.click("#tour-card .s")
        else:
            page.keyboard.press("Escape")
        assert page.locator("#tour-root").count() == 0
        assert page.evaluate("localStorage.getItem('demo-tour-seen')") == "1"


def test_not_shown_again_after_it_was_seen(browser):
    page = new_page(browser, "<html></html>")
    page.evaluate("localStorage.setItem('demo-tour-seen','1')")
    load(page, page_html())
    page.wait_for_timeout(700)
    assert page.locator("#tour-root").count() == 0


def test_not_started_when_visitor_already_interacted(browser):
    page = new_page(browser, page_html('<p data-testid="stChatMessage">hi</p>'))
    page.wait_for_timeout(700)
    assert page.locator("#tour-root").count() == 0
    page = new_page(browser, page_html(delay=600))
    page.mouse.click(600, 300)  # a real click, before the tour's start delay is over
    page.wait_for_timeout(700)
    assert page.locator("#tour-root").count() == 0


def test_focus_is_trapped_and_returns_on_close(browser):
    page = new_page(browser, page_html())
    page.focus("textarea")
    page.evaluate("document.querySelector('textarea').blur()")  # tour starts with focus on the body
    page.wait_for_selector("#tour-card")
    assert page.evaluate("document.activeElement.className") == "p"
    for _ in range(6):
        page.keyboard.press("Tab")
        assert page.evaluate("!!document.activeElement.closest('#tour-card')")
    page.keyboard.press("Shift+Tab")
    assert page.evaluate("!!document.activeElement.closest('#tour-card')")


def test_replay_via_nonce_even_when_seen(browser):
    page = new_page(browser, "<html></html>")
    page.evaluate("localStorage.setItem('demo-tour-seen','1')")
    load(page, page_html(nonce=1))
    page.wait_for_selector("#tour-card")


def test_phone_docks_card_to_bottom_and_opens_sidebar_steps(browser):
    page = new_page(browser, page_html(collapsed="true"), width=375, height=700)
    page.wait_for_selector("#tour-card")
    page.wait_for_timeout(450)  # entrance animation
    assert page.get_attribute("[data-testid=stSidebar]", "data-collapsed") == "true"  # the welcome step needs no sidebar
    box = page.locator("#tour-card").bounding_box()
    assert box["x"] == 0 and box["width"] == 375 and abs(box["y"] + box["height"] - 700) < 1
    page.click("#tour-card .p")
    page.wait_for_timeout(700)
    assert page.get_attribute("[data-testid=stSidebar]", "data-collapsed") == "false"  # opened for the sidebar step
    h3, hole = page.locator("h3").bounding_box(), page.locator("#tour-hole").bounding_box()
    assert h3["width"] > 0 and hole["width"] >= h3["width"]
    for _ in range(2):
        page.click("#tour-card .p")
        page.wait_for_timeout(700)
        box = page.locator("#tour-card").bounding_box()
        assert 0 <= box["x"] and box["x"] + box["width"] <= 375 and box["y"] + box["height"] <= 700 + 1
    page.click("#tour-card .p")
    btns = page.locator("#tour-card button:visible")
    for i in range(btns.count()):
        assert btns.nth(i).bounding_box()["height"] >= 44


def test_reduced_motion_removes_animation_and_transition(browser):
    page = new_page(browser, page_html(), reduced=True)
    page.wait_for_selector("#tour-card")
    assert page.locator("#tour-card").evaluate("e => getComputedStyle(e).animationName") == "none"
    assert page.locator("#tour-hole").evaluate("e => getComputedStyle(e).transitionDuration") in ("0s", "0s, 0s, 0s, 0s")


def test_script_embeds_valid_config():
    s = tour.build_script("x", [{"title": "</script>", "body": "b"}])
    cfg = json.loads(s.split("const cfg = ")[1].split(";\n")[0])
    assert cfg["id"] == "x" and cfg["phonePx"] == 768
