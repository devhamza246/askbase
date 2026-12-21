"""Guards for the UI motion layer: purposeful, cheap to animate, and always switch-off-able."""
import re
import sys
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
pytest.importorskip("plotly")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ui"))

import theme  # noqa: E402

ALLOWED = {"transform", "opacity", "animation-timing-function", "visibility"}


def _keyframes():
    return re.findall(r"@keyframes\s+([\w-]+)\s*\{((?:[^{}]|\{[^{}]*\})*)\}", theme.CSS)


def test_keyframes_exist():
    assert {name for name, _ in _keyframes()} >= {"ab-rise", "ab-fill", "ab-shake"}


def test_keyframes_animate_only_transform_and_opacity():
    for name, body in _keyframes():
        props = set(re.findall(r"([a-z-]+)\s*:", re.sub(r"\{[^{}]*\}", lambda m: m.group(0), body)))
        assert props <= ALLOWED, f"{name} animates {props - ALLOWED}"


def test_reduced_motion_switches_everything_off():
    m = re.search(r"@media \(prefers-reduced-motion:\s*reduce\)\s*\{(.*?)\}\s*\}", theme.CSS + "}", re.S)
    assert m and "animation:none" in m.group(1).replace(" ", "") and "transition:none" in m.group(1).replace(" ", "")


def test_flight_strip_lists_all_five_stages_and_announces_progress():
    out = theme.flight_strip()
    assert out.count("<li") == len(theme.STAGES)
    for name, *_ in theme.STAGES:
        assert name in out
    assert 'role="status"' in out and "ab-flight" in out
    assert "--i:4" in out.replace(" ", "")


def test_gate_strip_stages_get_a_stagger_index():
    out = theme.gate_strip([{"name": "guard", "ms": 3}], "ok")
    assert "--i:0" in out.replace(" ", "") and "--i:4" in out.replace(" ", "")


def test_empty_state_scrolls_back_to_top():
    """Streamlit sticks chat apps to the bottom; on the empty state that hid the headline under the header."""
    js = theme.scroll_top_script()
    assert "stAppScrollToBottomContainer" in js and "scrollTo(0" in js
    assert "setInterval" not in js and "n<" in js  # bounded retries only
    assert "wheel" in js and "touchstart" in js  # and it stops once the visitor scrolls, so they are never fought


def test_content_clears_the_fixed_header():
    """Streamlit's header is 60px tall and opaque; the page must start below it or the masthead is cut off."""
    m = re.search(r"\.block-container\s*\{[^}]*padding-top:\s*([\d.]+)rem", theme.CSS)
    assert m and float(m.group(1)) * 16 >= 64


def test_answer_scroll_script_is_gentle():
    """The auto-scroll to a fresh answer must respect reduced motion, skip visible answers, yield to the visitor and not jump focus."""
    import scroll

    js = scroll.SCRIPT
    assert "prefers-reduced-motion: reduce" in js
    assert "preventScroll" in js and "scrollMarginTop" in js
    assert "innerHeight" in js  # skipped when the answer is already on screen
    assert "wheel" in js and "touchstart" in js  # a visitor who scrolls themselves wins
    assert "setInterval" not in js and "tries++ > 12" in js  # bounded


def test_app_scrolls_only_for_a_fresh_answer():
    src = (Path(__file__).resolve().parents[1] / "ui" / "app.py").read_text()
    assert 'st.session_state.fresh_answer = True' in src
    assert 'st.session_state.pop("fresh_answer", False)' in src  # one-shot: a plain rerun or reload does not scroll
