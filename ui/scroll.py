"""Bring a freshly finished answer into view (smooth, unless the visitor asked for reduced motion)."""

import streamlit.components.v1 as components

# Runs in the zero-height component iframe and reaches the page through window.parent (same origin).
# No-ops when the answer is already on screen, so a visitor who scrolled to it is left alone; any wheel, touch, key or
# mouse press aborts it; focus moves to the answer without scrolling so keyboard and screen-reader users land there.
SCRIPT = """<script>
(function () {
  // ab-result
  var P = window.parent, D = P.document, tries = 0, stopped = false, focused = false;
  var reduce = P.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var stop = function () { stopped = true; };
  ["wheel", "touchstart", "keydown", "mousedown"].forEach(function (t) { P.addEventListener(t, stop, {once: true, passive: true}); });
  function go() {
    if (stopped || tries++ > 12) return;
    var all = D.querySelectorAll('[data-testid="stChatMessage"]'), el = all[all.length - 1];
    if (el) {
      el.style.scrollMarginTop = "84px";  // land below the fixed header
      var r = el.getBoundingClientRect(), vh = P.innerHeight;
      if (tries === 1 && r.top >= 72 && r.top < vh * 0.6) return;  // already on screen: leave the page alone
      if (Math.abs(r.top - 84) > 12) el.scrollIntoView({block: "start", behavior: reduce ? "auto" : "smooth"});  // Streamlit scrolls an inner container, not the window
      if (!focused) { focused = true; el.setAttribute("tabindex", "-1"); el.focus({preventScroll: true}); }
    }
    setTimeout(go, 250);  // charts and tables keep growing the page, so re-aim a few times
  }
  setTimeout(go, 150);
})();
</script>"""


def scroll_to_result() -> None:
    components.html(SCRIPT, height=0)
