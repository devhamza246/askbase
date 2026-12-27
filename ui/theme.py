"""Askbase visual identity: styles, the chart template and the "gate strip" that shows a query's path through the guard."""
from __future__ import annotations

import html
from pathlib import Path

import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

INK, PAPER, PANEL, STEEL, RULE = "#0e1a22", "#e9edef", "#f7f9f9", "#4f606b", "#c3ccd1"
PASS, STOP = "#0b7a5b", "#b82d22"
FAVICON = Path(__file__).with_name("favicon.png")

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Martian+Mono:wght@400;500;700&family=Schibsted+Grotesk:wght@400;500;600;800&display=swap');
:root {{ --ink:{INK}; --paper:{PAPER}; --panel:{PANEL}; --steel:{STEEL}; --rule:{RULE}; --pass:{PASS}; --stop:{STOP};
  --ease:cubic-bezier(.22,1,.36,1);
  --sans:'Schibsted Grotesk',system-ui,-apple-system,'Segoe UI',sans-serif; --mono:'Martian Mono',ui-monospace,'SFMono-Regular',Menlo,monospace; }}
html, body, [data-testid="stApp"], .stApp {{ font-family:var(--sans); }}
[data-testid="stApp"] p, [data-testid="stApp"] li, [data-testid="stApp"] label, button {{ font-family:var(--sans); }}
code, pre, [data-testid="stCode"] * {{ font-family:var(--mono) !important; font-size:12.5px; }}
[data-testid="stHeader"] {{ background:var(--paper); }}
@media (max-width:1024px),(pointer:coarse) {{ html .stApp button[data-testid^="stBaseButton"], html .stApp button[role="tab"], html .stApp button[data-testid="stExpandSidebarButton"], html .stApp button[data-testid="stMainMenuButton"] {{ min-height:44px; min-width:44px; }} }}
footer, [data-testid="stDecoration"] {{ display:none; }}
.block-container {{ max-width:60rem; padding-top:5rem; padding-bottom:13rem; }}
/* extra room under the last answer so the auto-scroll can put its top below the fixed header */

/* masthead */
.ab-mast {{ display:flex; align-items:baseline; gap:1rem; flex-wrap:wrap; margin:0 0 2.2rem; }}
.ab-mast h1 {{ font:800 1.55rem/1 var(--sans); letter-spacing:-.03em; margin:0; padding:0; }}
.ab-mast h1 span {{ color:var(--pass); }}
.ab-mast p {{ margin:0; color:var(--steel); font-size:.95rem; }}
.ab-mast p a {{ color:var(--pass); }}

/* empty state */
.ab-hero h2 {{ font:800 clamp(2rem,5.2vw,3.5rem)/1.02 var(--sans); letter-spacing:-.04em; margin:0 0 1rem; padding:0; max-width:13em; }}
.ab-hero .lede {{ font-size:1.12rem; line-height:1.5; max-width:38em; margin:0 0 2rem; color:#26343d; }}
.ab-spec {{ background:var(--ink); color:#e4eaed; border-radius:3px; margin:0 0 .5rem; overflow:hidden; }}
.ab-spec .stmt {{ padding:1.4rem 1.4rem 1.2rem; font:500 1.05rem/1.4 var(--mono); }}
.ab-spec .verdict {{ display:flex; gap:.9rem; align-items:flex-start; background:var(--stop); color:#fff; padding:.8rem 1.4rem; font-size:.95rem; line-height:1.4; }}
.ab-spec .verdict b {{ font-weight:800; white-space:nowrap; }}
.ab-note {{ color:var(--steel); font-size:.85rem; margin:0 0 2.4rem; }}
.ab-hero .data {{ color:var(--steel); font-size:.92rem; max-width:44em; margin:2rem 0 0; }}

/* the gate strip: one answer's path through the guard */
.ab-gates {{ display:grid; grid-template-columns:repeat(5,minmax(0,1fr)); margin:.9rem 0 1.1rem; padding:0; list-style:none; }}
.ab-gates li {{ --bw:4px; position:relative; border-top:var(--bw) solid var(--rule); padding:.55rem .6rem .2rem 0; min-width:0; animation:ab-rise .4s var(--ease) both; animation-delay:calc(var(--i,0) * 80ms); }}
.ab-gates li.guard {{ --bw:8px; margin-top:-2px; }}
.ab-gates li::before {{ content:""; position:absolute; left:0; right:0; top:calc(var(--bw) * -1); height:var(--bw); transform-origin:left center; }}
.ab-gates li.ok::before {{ background:var(--pass); animation:ab-fill .5s var(--ease) both; animation-delay:calc(var(--i,0) * 120ms + 200ms); }}
.ab-gates li.stop::before {{ background:var(--stop); animation:ab-fill .5s var(--ease) both; animation-delay:calc(var(--i,0) * 120ms + 200ms); }}
.ab-gates li.stop .n {{ display:inline-block; animation:ab-shake .45s var(--ease) both; animation-delay:calc(var(--i,0) * 120ms + 600ms); }}
.ab-gates .n {{ font:600 .88rem/1.2 var(--sans); display:block; }}
.ab-gates .m {{ font:400 .72rem/1.5 var(--mono); color:var(--steel); display:block; }}
.ab-gates li.stop .m {{ color:var(--stop); font-weight:700; }}
.ab-gates li.ok .m {{ color:var(--pass); }}
.ab-gates li.idle .n {{ color:var(--steel); }}
.ab-gates .d {{ font-size:.8rem; line-height:1.4; color:var(--steel); display:block; margin-top:.25rem; }}
/* in flight: stages fill as a typical question moves through them (estimates; the real timings replace this when the answer lands) */
.ab-flight li::before {{ background:var(--pass); animation:ab-fill var(--d) var(--ease) var(--t) both; }}
.ab-flight li.fly-last::before {{ animation:ab-fill var(--d) var(--ease) var(--t) both, ab-pulse 1.1s ease-in-out calc(var(--t) + var(--d)) infinite alternate; }}
.ab-wait {{ color:var(--steel); font-size:.9rem; margin:0 0 1rem; }}
@media (max-width:640px) {{ .ab-spec .verdict {{ flex-direction:column; gap:.2rem; }} .ab-gates {{ grid-template-columns:1fr; }}
  .ab-gates li {{ border-top:0; border-left:var(--bw) solid var(--rule); padding:.2rem 0 .2rem .7rem; margin-bottom:.4rem; }}
  .ab-gates li.guard {{ margin-top:0; }}
  .ab-gates li::before {{ left:calc(var(--bw) * -1); right:auto; top:0; bottom:0; width:var(--bw); height:auto; transform-origin:center top; }}
  .ab-gates li.ok::before, .ab-gates li.stop::before, .ab-flight li::before {{ animation-name:ab-fill-y; }}
  .ab-flight li.fly-last::before {{ animation-name:ab-fill-y, ab-pulse; }} }}

/* motion: purposeful entrances only, transform and opacity only, all off under prefers-reduced-motion */
@keyframes ab-rise {{ from {{ opacity:0; transform:translateY(10px); }} to {{ opacity:1; transform:none; }} }}
@keyframes ab-fill {{ from {{ transform:scaleX(0); }} to {{ transform:scaleX(1); }} }}
@keyframes ab-fill-y {{ from {{ transform:scaleY(0); }} to {{ transform:scaleY(1); }} }}
@keyframes ab-pulse {{ from {{ opacity:1; }} to {{ opacity:.35; }} }}
@keyframes ab-shake {{ 0%,100% {{ transform:none; }} 20% {{ transform:translateX(-5px); }} 40% {{ transform:translateX(4px); }} 60% {{ transform:translateX(-3px); }} 80% {{ transform:translateX(2px); }} }}
@keyframes ab-stamp {{ from {{ transform:translateY(-100%); }} to {{ transform:none; }} }}
.ab-hero > * {{ animation:ab-rise .55s var(--ease) both; }}
.ab-hero > :nth-child(2) {{ animation-delay:.08s; }} .ab-hero > :nth-child(3) {{ animation-delay:.16s; }}
.ab-hero > :nth-child(4) {{ animation-delay:.24s; }} .ab-hero > :nth-child(5) {{ animation-delay:.32s; }} .ab-hero > :nth-child(6) {{ animation-delay:.4s; }}
.ab-spec .verdict {{ animation:ab-stamp .45s var(--ease) .7s both; }}
.ab-mast {{ animation:ab-rise .5s var(--ease) both; }}
[data-testid="stChatMessage"] {{ animation:ab-rise .4s var(--ease) both; }}
[data-testid="stChatMessage"] [data-testid="stVerticalBlock"] > * {{ animation:ab-rise .45s var(--ease) both; }}
[data-testid="stChatMessage"] [data-testid="stVerticalBlock"] > :nth-child(2) {{ animation-delay:.07s; }}
[data-testid="stChatMessage"] [data-testid="stVerticalBlock"] > :nth-child(3) {{ animation-delay:.14s; }}
[data-testid="stChatMessage"] [data-testid="stVerticalBlock"] > :nth-child(4) {{ animation-delay:.21s; }}
[data-testid="stChatMessage"] [data-testid="stVerticalBlock"] > :nth-child(5) {{ animation-delay:.28s; }}
[data-testid="stChatMessage"] [data-testid="stVerticalBlock"] > :nth-child(n+6) {{ animation-delay:.35s; }}
.ab-verdict:not(.soft) {{ animation:ab-shake .45s var(--ease) .15s both; }}

/* conversation */
[data-testid="stChatMessageAvatarUser"], [data-testid="stChatMessageAvatarAssistant"], [data-testid="stChatMessageAvatarCustom"] {{ display:none; }}
[data-testid="stChatMessage"] {{ background:transparent; padding:0; gap:0; margin:0 0 2.2rem; }}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) p {{ font:600 1.45rem/1.25 var(--sans); letter-spacing:-.02em; margin:0; }}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {{ border-top:2px solid var(--ink); padding-top:1rem; margin-bottom:1rem; }}
.ab-verdict {{ border:2px solid var(--stop); background:#fbefed; padding:.8rem 1rem; margin:0 0 1rem; line-height:1.45; }}
.ab-verdict b {{ color:var(--stop); font-weight:800; }}
.ab-verdict.soft {{ border-color:var(--steel); background:var(--panel); }}
.ab-verdict.soft b {{ color:var(--ink); }}
.ab-meter {{ font:400 .72rem/1.5 var(--mono); color:var(--steel); margin:.4rem 0 0; }}
[data-testid="stExpander"] {{ border:1px solid var(--rule); background:var(--panel); border-radius:3px; }}
[data-testid="stExpander"] summary {{ font-weight:600; }}
[data-testid="stCode"] pre {{ border-left:4px solid var(--ink); }}

/* chat input */
[data-testid="stChatInput"] {{ border:2px solid var(--ink); background:#fff; border-radius:3px; }}
[data-testid="stChatInput"] textarea {{ font-family:var(--sans); font-size:1rem; }}
[data-testid="stChatInput"]:focus-within {{ outline:3px solid var(--pass); outline-offset:2px; }}
[data-testid="stBottom"] > div {{ background:linear-gradient(transparent, var(--paper) 30%); }}

/* sidebar: a docket of things to try */
[data-testid="stSidebar"] {{ border-right:0; }}
[data-testid="stSidebar"] h3 {{ font:600 .95rem/1.2 var(--sans); letter-spacing:0; color:#fff; border-bottom:1px solid #2b3d48; padding:1.2rem 0 .5rem; margin:0 0 .4rem; }}
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] {{ color:#93a5af; }}
[data-testid="stSidebar"] .stButton > button {{ justify-content:flex-start; text-align:left; border:0; border-left:3px solid #2b3d48; border-radius:0; background:transparent;
  color:#e4eaed; padding:.35rem .7rem; min-height:0; font-weight:400; line-height:1.35; }}
[data-testid="stSidebar"] .stButton > button > div, [data-testid="stSidebar"] .stButton > button span, [data-testid="stSidebar"] .stButton > button [data-testid="stMarkdownContainer"] {{ justify-content:flex-start; width:100%; }}
[data-testid="stSidebar"] .stButton > button p {{ text-align:left; font-size:.92rem; }}
[data-testid="stSidebar"] .stButton > button {{ transition:transform .16s var(--ease); }}
[data-testid="stSidebar"] .stButton > button:hover {{ transform:translateX(3px); }}
[data-testid="stSidebar"] .stButton > button:active {{ transform:scale(.98); }}
[data-testid="stSidebar"] .stButton > button:hover {{ border-left-color:#3fd6a4; background:#17262f; color:#fff; }}
[data-testid="stSidebar"] .stButton > button:focus-visible {{ outline:2px solid #3fd6a4; outline-offset:1px; }}
[data-testid="stSidebar"] .st-key-tour_btn button {{ border:1px solid #3fd6a4; border-radius:3px; color:#3fd6a4; margin-bottom:.4rem; }}
[data-testid="stSidebar"] .st-key-tour_btn button > div {{ justify-content:center; }}
[data-testid="stSidebar"] [class*="st-key-at-"] button {{ border-left-color:#7a2d27; }}
[data-testid="stSidebar"] [class*="st-key-at-"] button:hover {{ border-left-color:#ff7a6e; }}
[data-testid="stSidebar"] [class*="st-key-more_go"] button, [data-testid="stSidebar"] [class*="st-key-chk"] button {{ border:1px solid #3fd6a4; border-radius:3px; color:#3fd6a4; justify-content:center; }}
[data-testid="stSidebar"] textarea, [data-testid="stSidebar"] input {{ font-family:var(--mono); font-size:.8rem; }}
[data-testid="stSidebar"] [data-testid="stExpander"] {{ background:#17262f; border-color:#2b3d48; }}

@media (prefers-reduced-motion:reduce) {{ * {{ animation:none !important; transition:none !important; }} }}
</style>
"""


def apply_theme() -> None:
    st.markdown(CSS, unsafe_allow_html=True)
    pio.templates["askbase"] = go.layout.Template(layout=go.Layout(
        font={"family": "Martian Mono, ui-monospace, monospace", "size": 11, "color": INK},
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        colorway=[INK, PASS, "#7b8c96", "#b9c4ca", STOP],
        title={"font": {"family": "Schibsted Grotesk, system-ui, sans-serif", "size": 16, "color": INK}, "x": 0, "xanchor": "left"},
        xaxis={"gridcolor": "#d3dade", "linecolor": INK, "zeroline": False, "ticks": "outside", "tickcolor": INK},
        yaxis={"gridcolor": "#d3dade", "linecolor": INK, "zeroline": False},
        hoverlabel={"bgcolor": INK, "font": {"color": "#fff", "family": "Martian Mono, monospace"}},
    ))
    pio.templates.default = "askbase"


# Each stage of a question's trip, and which recorded agent steps belong to it.
STAGES = [
    ("Retrieve", ("route", "retrieve"), "finds the tables, definitions and solved examples that fit"),
    ("Write SQL", ("generate", "repair"), "the model writes one SELECT, or declines"),
    ("Guard", ("guard",), "parses the query, checks it, forces a LIMIT, rebuilds the SQL"),
    ("Run", ("execute",), "runs it as a role that cannot write"),
    ("Summarize", ("summarize",), "explains the result and picks a chart"),
]


def _ms(v: float) -> str:
    return f"{v / 1000:.1f} s" if v >= 1000 else f"{v:.0f} ms"


def gate_strip(steps: list[dict] | None = None, status: str = "ok", described: bool = False, run_detail: str = "") -> str:
    """The five stages as a strip. With no steps it is a legend; otherwise it shows what happened to this question."""
    items, stopped = [], False
    for idx, (name, keys, desc) in enumerate(STAGES):
        mine = [s for s in (steps or []) if str(s.get("name", "")).startswith(keys)]
        ms = sum(float(s.get("ms", 0)) for s in mine)
        cls, meta = "idle", ""
        if steps is not None:
            if stopped:
                cls, meta = "idle", "not reached"
            elif name == "Guard" and status == "blocked":
                cls, meta, stopped = "stop", "stopped it", True
            elif mine:
                cls, meta = "ok", ("passed, " if name == "Guard" else "") + _ms(ms)
            else:
                cls, meta = "idle", "not needed" if status == "ok" else "not reached"
            if name == "Guard":
                cls += " guard"
        elif name == "Guard":
            cls += " guard"
        label = f"{name}: {meta}" if meta else f"{name}: {desc}"
        blurb = f'<span class="d">{html.escape(run_detail if (name == "Run" and run_detail) else desc)}</span>' if described else ""
        items.append(f'<li class="{cls}" style="--i:{idx}" aria-label="{html.escape(label)}"><span class="n">{name}</span>'
                     f'{f"<span class=m>{html.escape(meta)}</span>" if meta else ""}{blurb}</li>')
    return f'<ol class="ab-gates" role="list">{"".join(items)}</ol>'


# When each stage typically starts and how long it takes, in seconds. A visual estimate only: the real timings replace it with the answer.
FLIGHT = [(0.0, 0.9), (0.9, 6.0), (6.9, 0.4), (7.3, 0.6), (7.9, 3.0)]


def flight_strip() -> str:
    """The five stages filling in one after another while a question is on its way. Announced once, politely, to screen readers."""
    items = []
    for idx, ((name, _, desc), (start, dur)) in enumerate(zip(STAGES, FLIGHT)):
        last = " fly-last" if idx == len(STAGES) - 1 else ""
        items.append(f'<li class="idle{" guard" if name == "Guard" else ""}{last}" style="--i:{idx};--t:{start}s;--d:{dur}s">'
                     f'<span class="n">{name}</span><span class="d">{html.escape(desc)}</span></li>')
    return ('<div role="status" class="ab-flight-wrap"><p class="ab-wait">Working on it: writing the SQL, checking it is read-only, running it. '
            'A new question takes about 5-15 seconds.</p>'
            f'<ol class="ab-gates ab-flight" role="list">{"".join(items)}</ol></div>')


def scroll_top_script() -> str:
    """Streamlit keeps a chat page scrolled to the bottom as content loads, which on the empty state pushed the headline under the
    header. Put the page back at the top while it settles: bounded (about 8 s) and it stops at the visitor's first scroll or tap."""
    return ("<script>(function(){const D=window.parent.document;let n=0,stop=false;"
            "['wheel','touchstart','keydown','pointerdown'].forEach(t=>D.addEventListener(t,()=>{stop=true;},{once:true,capture:true}));"
            "function up(){if(stop)return;D.querySelectorAll('[data-testid=\"stAppScrollToBottomContainer\"],[data-testid=\"stMain\"]')"
            ".forEach(e=>{if(e.scrollTop>0)e.scrollTo(0,0);});if(++n<32)setTimeout(up,250);}up();})();</script>")
