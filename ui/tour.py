"""Guided tour for Streamlit apps: dims the page, rings real widgets one by one and explains each in a popup card.

    from tour import run_tour
    run_tour("askbase", [{"sel": '[data-testid="stSidebar"]', "title": "...", "body": "..."}, ...])

A step targets an element by CSS selector `sel`, optionally narrowed with `text` (the first matching element whose text
contains it). A step with no match is shown centred, so a missing widget never breaks the tour.

Behaviour (kept identical across the demo apps):
- Starts by itself on a first visit (localStorage flag "<id>-tour-seen", set on Done, Skip or Esc), but not once the visitor
  has already interacted (clicked, typed, scrolled) or a conversation exists. "Take the tour" restarts it any time.
- Card anchored to the target, dimmed backdrop, ring around the target, target scrolled into view. At 768px and below the
  card docks to the bottom edge and the sidebar is opened for sidebar steps.
- Next / Back / Skip, "Step n of N", arrow keys, Esc, focus trap, polite live region, focus restored on close.
- No dependency; transitions switch off under prefers-reduced-motion. Nothing is sent anywhere.
"""
from __future__ import annotations

import json

import streamlit as st
import streamlit.components.v1 as components

PHONE_PX = 768

_JS = r"""
<script>
(function () {
  const cfg = __CFG__;
  let P; try { P = window.parent; P.document.body; } catch (e) { return; }
  const D = P.document;
  const seenKey = cfg.id + "-tour-seen", legacyKey = "tour-seen-" + cfg.id;
  const store = { get(k) { try { return P.localStorage.getItem(k); } catch (e) { return null; } },
                  set(k) { try { P.localStorage.setItem(k, "1"); } catch (e) {} } };
  const nonceKey = "__tourNonce_" + cfg.id;
  const manual = !!cfg.nonce && P[nonceKey] !== cfg.nonce;
  P[nonceKey] = cfg.nonce;

  // remember whether the visitor has touched the page before the tour had a chance to start
  if (!P.__tourTouch) {
    P.__tourTouch = { v: false };
    ["pointerdown", "keydown", "wheel", "touchstart"].forEach(t =>
      D.addEventListener(t, ev => { if (!D.getElementById("tour-root") && ev.isTrusted) P.__tourTouch.v = true; }, true));
  }
  if (D.getElementById("tour-root")) { if (!manual) return; D.getElementById("tour-root").remove(); }
  if (!manual && (store.get(seenKey) || store.get(legacyKey))) return;

  const phone = () => P.innerWidth <= cfg.phonePx;
  const sidebar = () => D.querySelector('[data-testid="stSidebar"]');
  const sidebarOpen = () => { const s = sidebar(); return !!s && s.getAttribute("aria-expanded") !== "false" && s.getAttribute("data-collapsed") !== "true"; };
  function toggleSidebar(open) {
    if (sidebarOpen() === open) return false;
    const b = open ? D.querySelector('[data-testid="stExpandSidebarButton"] button, [data-testid="stExpandSidebarButton"], [data-testid="collapsedControl"] button, [data-testid="collapsedControl"]')
                   : D.querySelector('[data-testid="stSidebarCollapseButton"] button, [data-testid="stSidebar"] button[kind="headerNoPadding"]');
    if (b) { b.click(); return true; }
    return false;
  }
  function find(step) {
    if (!step.sel) return null;
    const all = Array.from(D.querySelectorAll(step.sel));
    const want = step.text && step.text.toLowerCase();
    return (want ? all.find(e => (e.textContent || "").toLowerCase().includes(want)) : all[0]) || null;
  }
  const inSidebar = el => !!el && !!el.closest('[data-testid="stSidebar"]');

  function start() {
    if (D.getElementById("tour-root")) return;
    if (!manual && (P.__tourTouch.v || store.get(seenKey))) return;   // the visitor got going during the start delay
    const prevFocus = D.activeElement;
    const sidebarWasOpen = sidebarOpen();
    const css = D.createElement("style"); css.id = "tour-css";
    css.textContent = `
    #tour-root{position:fixed;inset:0;z-index:2147483000;pointer-events:none;font-family:'Schibsted Grotesk',system-ui,-apple-system,Segoe UI,sans-serif}
    #tour-block{position:fixed;inset:0;pointer-events:auto;background:transparent}
    #tour-hole{position:fixed;border-radius:4px;box-shadow:0 0 0 9999px rgba(14,26,34,.74),0 0 0 3px #3fd6a4;pointer-events:none;
      transition:top .28s cubic-bezier(.22,1,.36,1),left .28s cubic-bezier(.22,1,.36,1),width .28s cubic-bezier(.22,1,.36,1),height .28s cubic-bezier(.22,1,.36,1)}
    #tour-card{position:fixed;width:min(340px,calc(100vw - 24px));box-sizing:border-box;background:#0e1a22;color:#e4eaed;border-radius:3px;border-top:6px solid #3fd6a4;
      padding:16px 16px 12px;box-shadow:0 12px 40px rgba(0,0,0,.45);pointer-events:auto;line-height:1.45}
    #tour-card.dock{left:0!important;right:0;top:auto!important;bottom:0;width:auto;border-radius:12px 12px 0 0;padding:16px 16px calc(12px + env(safe-area-inset-bottom))}
    #tour-card h4{margin:0 0 6px;font-size:17px;font-weight:600;color:#fff}
    #tour-card p{margin:0 0 12px;font-size:14px;color:#c4cfd5}
    #tour-bar{display:flex;align-items:center;gap:8px}
    #tour-bar .n{flex:1;font:12px 'Martian Mono',ui-monospace,monospace;color:#93a5af}
    #tour-card button{font:inherit;font-size:13px;border-radius:3px;padding:6px 12px;border:1px solid #4f606b;background:transparent;color:#e4eaed;cursor:pointer;min-height:36px}
    #tour-card.dock button{min-height:44px;min-width:44px}
    #tour-card button.p{background:#3fd6a4;border-color:#3fd6a4;color:#0e1a22;font-weight:600}
    #tour-card button:focus-visible{outline:3px solid #3fd6a4;outline-offset:2px}
    #tour-card button.s{border:none;background:none;color:#93a5af;text-decoration:underline;padding:6px 4px}
    #tour-live{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
    @keyframes tour-in{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}
    #tour-card.in{animation:tour-in .28s cubic-bezier(.22,1,.36,1) both}
    @media (prefers-reduced-motion:reduce){#tour-hole{transition:none}#tour-card.in{animation:none}}`;
    D.head.appendChild(css);

    const root = D.createElement("div"); root.id = "tour-root";
    root.innerHTML = '<div id="tour-block"></div><div id="tour-hole"></div>' +
      '<div id="tour-card" role="dialog" aria-modal="true" aria-labelledby="tour-title" aria-describedby="tour-body">' +
      '<h4 id="tour-title"></h4><p id="tour-body"></p><div id="tour-bar"><span class="n"></span>' +
      '<button class="s" type="button">Skip</button><button class="b" type="button">Back</button><button class="p" type="button">Next</button></div></div>' +
      '<div id="tour-live" role="status" aria-live="polite" aria-atomic="true"></div>';
    D.body.appendChild(root);
    const hole = root.querySelector("#tour-hole"), card = root.querySelector("#tour-card"), live = root.querySelector("#tour-live");
    const h4 = card.querySelector("h4"), para = card.querySelector("p"), num = card.querySelector(".n");
    const bSkip = card.querySelector(".s"), bBack = card.querySelector(".b"), bNext = card.querySelector(".p");
    const last = cfg.steps.length - 1;
    let i = 0, token = 0;

    function finish() {
      store.set(seenKey);
      D.removeEventListener("keydown", onKey, true);
      P.removeEventListener("resize", place); D.removeEventListener("scroll", place, true);
      root.remove(); css.remove();
      if (phone() && !sidebarWasOpen) toggleSidebar(false);
      try { if (prevFocus && prevFocus.focus) prevFocus.focus(); } catch (e) {}
    }
    function scrollerOf(el) {
      for (let n = el.parentElement; n; n = n.parentElement) {
        const o = P.getComputedStyle(n).overflowY;
        if ((o === "auto" || o === "scroll") && n.scrollHeight > n.clientHeight) return n;
      }
      return null;
    }
    function place() {
      const step = cfg.steps[i], el = find(step), vw = P.innerWidth, vh = P.innerHeight, dock = vw <= cfg.phonePx;
      card.classList.toggle("dock", dock);
      const cw = card.offsetWidth, ch = card.offsetHeight;
      const visible = el && el.getClientRects().length && el.getBoundingClientRect().width > 0;
      if (visible) {
        const r = el.getBoundingClientRect(), pad = 6;
        const top = Math.max(4, r.top - pad), left = Math.max(4, r.left - pad);
        hole.style.display = "block"; root.querySelector("#tour-block").style.background = "transparent";
        hole.style.top = top + "px"; hole.style.left = left + "px";
        hole.style.width = Math.max(0, Math.min(vw - left - 4, r.width + pad * 2)) + "px";
        hole.style.height = Math.max(0, Math.min(vh - top - 4, r.height + pad * 2)) + "px";
        if (dock) { card.style.top = ""; card.style.left = ""; return; }
        let cy = r.bottom + 14; if (cy + ch > vh - 8) cy = Math.max(8, r.top - ch - 14);
        if (cy < 8 || cy + ch > vh - 8) cy = Math.max(8, vh - ch - 12);
        let cx = Math.min(Math.max(12, r.left), vw - cw - 12);
        if (r.width < vw * 0.4 && r.right + cw + 24 < vw) {   // a narrow target (e.g. in the sidebar): card beside it
          cx = r.right + 20; cy = Math.min(Math.max(8, r.top + r.height / 2 - ch / 2), vh - ch - 8);
        }
        card.style.top = cy + "px"; card.style.left = cx + "px";
      } else {
        hole.style.display = "none"; root.querySelector("#tour-block").style.background = "rgba(14,26,34,.74)";
        if (dock) { card.style.top = ""; card.style.left = ""; return; }
        card.style.top = Math.max(12, (vh - ch) / 2) + "px"; card.style.left = Math.max(12, (vw - cw) / 2) + "px";
      }
    }
    function reveal(el) {
      if (!el) return;
      el.scrollIntoView({ block: "center", behavior: "auto" });
      if (phone()) {   // keep the target above the docked card
        const room = P.innerHeight - card.offsetHeight - 24, r = el.getBoundingClientRect();
        if (r.bottom > room) { const sc = scrollerOf(el) || D.scrollingElement; if (sc) sc.scrollTop += r.bottom - room + 8; }
      }
    }
    function show() {
      const my = ++token, step = cfg.steps[i];
      h4.textContent = step.title; para.textContent = step.body;
      num.textContent = "Step " + (i + 1) + " of " + cfg.steps.length;
      bBack.style.visibility = i === 0 ? "hidden" : "visible";
      bNext.textContent = i === last ? "Done" : "Next";
      card.classList.remove("in"); void card.offsetWidth; card.classList.add("in");
      live.textContent = num.textContent + ": " + step.title + ". " + step.body;
      let el = find(step), waited = false;
      if (phone()) { const want = inSidebar(el); if (want !== sidebarOpen() && (want || sidebarOpen())) waited = toggleSidebar(!!want); }
      const settle = () => { if (my !== token) return; el = find(step); place(); reveal(el); place(); bNext.focus({ preventScroll: true }); };
      if (waited) setTimeout(settle, 380); else settle();
    }
    function go(d) { const n = i + d; if (n < 0) return; if (n > last) return finish(); i = n; show(); }
    function onKey(ev) {
      if (ev.key === "Escape") { ev.preventDefault(); ev.stopPropagation(); finish(); }
      else if (ev.key === "ArrowRight") { ev.preventDefault(); ev.stopPropagation(); go(1); }
      else if (ev.key === "ArrowLeft") { ev.preventDefault(); ev.stopPropagation(); go(-1); }
      else if (ev.key === "Tab") {   // focus trap
        const btns = Array.from(card.querySelectorAll("button")).filter(b => b.style.visibility !== "hidden");
        const a = D.activeElement, idx = btns.indexOf(a);
        if (idx === -1) { ev.preventDefault(); btns[0].focus(); }
        else if (ev.shiftKey && idx === 0) { ev.preventDefault(); btns[btns.length - 1].focus(); }
        else if (!ev.shiftKey && idx === btns.length - 1) { ev.preventDefault(); btns[0].focus(); }
      }
    }
    bSkip.onclick = finish; bBack.onclick = () => go(-1); bNext.onclick = () => go(1);
    D.addEventListener("keydown", onKey, true);
    P.addEventListener("resize", place); D.addEventListener("scroll", place, true);
    show();
  }

  // wait (bounded) for the page to draw the widgets the tour points at, then start unless the visitor got going on their own
  const t0 = Date.now(), ready = () => cfg.steps.every(s => !s.sel || !s.wait || find(s));
  (function tick() {
    if (D.getElementById("tour-root")) return;
    if (!manual) {
      if (P.__tourTouch.v || (cfg.guard && D.querySelector(cfg.guard))) return;
      if (store.get(seenKey)) return;
    }
    if (ready() || Date.now() - t0 > 8000) return setTimeout(start, cfg.delay);
    setTimeout(tick, 200);
  })();
})();
</script>
"""


def build_script(tour_id: str, steps: list[dict], nonce: int = 0, delay_ms: int = 400, guard: str | None = None) -> str:
    """The HTML injected into the page. `guard` is a CSS selector that, if present, means the visitor already started
    (e.g. a chat message) so the tour must not start by itself. A step may set "wait": true to hold the start until its target exists."""
    cfg = {"id": tour_id, "steps": steps, "nonce": nonce, "delay": delay_ms, "guard": guard, "phonePx": PHONE_PX}
    return _JS.replace("__CFG__", json.dumps(cfg))


def run_tour(tour_id: str, steps: list[dict], delay_ms: int = 400, guard: str | None = None) -> None:
    """Inject the tour. Call once per script run, after the widgets it points at have been drawn."""
    components.html(build_script(tour_id, steps, st.session_state.get("tour_nonce", 0), delay_ms, guard), height=0)


def tour_button(label: str = "Take the tour") -> None:
    """A sidebar/page button that restarts the tour."""
    if st.button(label, use_container_width=True, key="tour_btn"):
        st.session_state["tour_nonce"] = st.session_state.get("tour_nonce", 0) + 1
        st.rerun()
