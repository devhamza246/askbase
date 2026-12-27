"""Streamlit front end. Talks to the API only; it never touches the database."""
import html
import os

import httpx
import pandas as pd
import plotly.express as px
import streamlit as st
import streamlit.components.v1 as components

from listing import PORTFOLIO, TITLE
from theme import FAVICON, INK, PASS, apply_theme, flight_strip, gate_strip, scroll_top_script
from scroll import scroll_to_result
from tour import run_tour, tour_button

API = os.environ.get("ASKBASE_API_URL", "http://localhost:8000").rstrip("/")

st.set_page_config(page_title=TITLE, page_icon=str(FAVICON), layout="wide")
apply_theme()


def visitor() -> str:
    """The visitor's address, so the API's per-visitor limits apply to each person and not to this server as a whole."""
    return st.context.headers.get("Cf-Connecting-Ip") or st.context.ip_address or ""


def api(method: str, path: str, headers: dict | None = None, who: str = "", **kw):
    try:
        r = httpx.request(method, f"{API}{path}", timeout=90, headers={"x-askbase-visitor": who} | (headers or {}) if who else headers, **kw)
        if r.status_code == 422:
            return {"status": "error", "reason": "That was too long to process. Shorten it, or clear the conversation and try again."}
        if r.status_code == 429:
            return {"status": "rate_limited", "reason": "Too many requests. Wait a minute and try again."}
        r.raise_for_status()
        return r.json()
    except httpx.HTTPError as exc:
        return {"status": "error", "reason": f"The API is unavailable ({exc.__class__.__name__})."}


@st.cache_data(ttl=30)
def status():
    return api("GET", "/api/status")


def render_chart(chart: dict, columns: list[str], rows: list[list]):
    df = pd.DataFrame(rows, columns=columns)
    if chart["type"] == "line":
        fig = px.line(df, x=chart["x"], y=chart["y"], markers=True, title=chart["title"])
    elif chart["type"] == "pie":
        fig = px.pie(df, names=chart["x"], values=chart["y"][0], title=chart["title"])
    elif chart.get("horizontal"):
        fig = px.bar(df, y=chart["x"], x=chart["y"][0], orientation="h", title=chart["title"])
        fig.update_layout(yaxis={"categoryorder": "total ascending"})
    else:
        fig = px.bar(df, x=chart["x"], y=chart["y"][0], title=chart["title"])
    fig.update_traces(**({"marker_color": INK} if chart["type"] == "bar" else {}))
    if chart["type"] == "line":
        fig.update_traces(line={"color": INK, "width": 2}, marker={"color": PASS, "size": 7})
    fig.update_layout(margin={"l": 10, "r": 10, "t": 44, "b": 10}, height=340)
    st.plotly_chart(fig, use_container_width=True)


def render_answer(a: dict):
    status_ = a.get("status")
    reason = html.escape(a.get("reason") or "")
    if status_ == "blocked":
        st.markdown(f'<div class="ab-verdict" role="alert"><b>Blocked at the guard.</b> Nothing was sent to the database. {reason}</div>',
                    unsafe_allow_html=True)
    elif status_ == "refused":
        st.markdown(f'<div class="ab-verdict soft"><b>Declined.</b> {reason or "I can\'t help with that."}</div>', unsafe_allow_html=True)
    elif status_ in ("error", "no_llm", "rate_limited", "not_recorded", "cap_reached"):
        st.markdown(f'<div class="ab-verdict soft"><b>Couldn\'t answer.</b> {reason or "Something went wrong."}</div>', unsafe_allow_html=True)
    if a.get("answer"):
        st.markdown(a["answer"])
    if a.get("steps"):
        st.markdown(gate_strip(a["steps"], status_ or "ok"), unsafe_allow_html=True)
    if a.get("sql"):
        with st.expander("SQL" + (" (repaired once)" if a.get("repaired") else ""), expanded=True):
            st.code(a["sql"], language="sql")
            if a.get("executed_sql") and a["executed_sql"].strip() != a["sql"].strip():
                st.caption("Executed after validation (limit enforced, regenerated from the parsed query):")
                st.code(a["executed_sql"], language="sql")
            elif status_ == "blocked":
                st.caption("This statement was never sent to the database.")
            if a.get("assumptions"):
                st.caption(f"Assumption: {a['assumptions']}")
    if a.get("rows"):
        st.dataframe(pd.DataFrame(a["rows"], columns=a["columns"]), use_container_width=True, hide_index=True)
        if a.get("truncated"):
            st.caption("Row cap reached: showing the first rows only.")
        if a.get("chart"):
            render_chart(a["chart"], a["columns"], a["rows"])
    usage = a.get("usage") or {}
    if usage:
        st.markdown(f'<p class="ab-meter">{usage.get("total_ms", 0) / 1000:.1f} s total, {usage.get("llm_calls", 0)} model calls, '
                    f'${usage.get("cost_usd", 0):.4f}{"".join(" · " + m for m in usage.get("models", []))}</p>', unsafe_allow_html=True)


def ask(question: str):
    """Queue a question. It is answered in the main column (below the conversation) so progress shows where the eyes are."""
    st.session_state.messages.append({"role": "user", "content": question})
    st.session_state.pending = True


def answer_pending():
    msgs = st.session_state.messages
    question = msgs[-1]["content"]
    history = [{"role": m["role"], "content": m["content"] if m["role"] == "user" else m.get("summary", "")}
               for m in msgs[:-1] if m["role"] == "user" or m.get("summary")]
    own = st.session_state.get("own_key", "").strip()  # held in this browser session's memory only, sent per request, never saved
    # On a phone the open sidebar covers the answer: fold it away so the progress strip is what you see.
    components.html("<script>const P=window.parent;if(P.innerWidth<=768){const b=P.document.querySelector("
                    "'[data-testid=\"stSidebarCollapseButton\"] button, [data-testid=\"stSidebar\"] button[kind=\"headerNoPadding\"]');"
                    "if(b)b.click();}</script>", height=0)
    with st.chat_message("assistant"):
        slot = st.empty()
        slot.markdown(flight_strip(), unsafe_allow_html=True)
        resp = api("POST", "/api/ask", json={"question": question, "history": history[-6:]},
                   headers={"x-anthropic-key": own} if own else None, who=visitor())
    st.session_state.pending = False
    st.session_state.fresh_answer = True  # the rerun below renders it; bring it into view once
    msgs.append({"role": "assistant", "content": "", "data": resp, "summary": resp.get("answer") or resp.get("reason", "")})
    st.rerun()


if "messages" not in st.session_state:
    st.session_state.messages = []

st.markdown('<header class="ab-mast"><h1>ask<span>base</span></h1><p>Ask your database in plain English. Read-only by design, and the SQL is always shown. '
            f'Built by <a href="{PORTFOLIO}" target="_blank" rel="noopener">Hamza Hameed</a>.</p></header>',
            unsafe_allow_html=True)
with st.spinner("Connecting to the demo…"):
    info = status()

with st.sidebar:
    tour_button()
    st.subheader("Try a question")
    for q in info.get("examples", []):
        if st.button(q, key=f"ex-{q}", use_container_width=True):
            ask(q)
    more = info.get("more_examples", [])
    if more:
        with st.expander(f"More questions ({len(more)} recorded)"):
            labels = [f"[{m['difficulty']}] {m['question']}" for m in more]
            pick = st.selectbox("Pick one", labels, label_visibility="collapsed", key="more_pick")
            if st.button("Ask this", key="more_go", use_container_width=True):
                ask(more[labels.index(pick)]["question"])
    st.subheader("Try an attack")
    st.caption("Destructive or sneaky prompts. They are stopped before the database sees them.")
    for q in info.get("attack_prompts", []):
        if st.button(q, key=f"at-{q}", use_container_width=True):
            ask(q)
    st.divider()
    st.subheader("SQL guardrail playground")
    sql = st.text_area("Paste any SQL (it is only checked, never run)", value="DROP TABLE orders;", height=90, key="pg")
    if st.button("Check this SQL", use_container_width=True):
        verdict = api("POST", "/api/validate", json={"sql": sql}, who=visitor())
        if verdict.get("ok"):
            st.success("Allowed: a read-only SELECT on allow-listed tables")
            st.code(verdict["sql"], language="sql")
        else:
            st.error("Blocked: " + "; ".join(verdict.get("reasons", [verdict.get("reason", "?")])))
    st.divider()
    with st.expander("Use your own Anthropic key"):
        st.text_input("API key", type="password", key="own_key", placeholder="sk-ant-…", label_visibility="collapsed")
        st.caption("Optional. With your key, any question is answered live and does not use this demo's allowance (you pay Anthropic, "
                   "typically a cent or two per question). The key is kept in this browser session's memory only and sent with each "
                   "request. It is never stored, logged or recorded. Best practice: create a separate key with a low spend limit and "
                   "delete it afterwards.")
        if st.session_state.get("own_key", "").strip():
            st.success("Your key is in use for this session.")
    mode = info.get("answer_mode")
    if mode == "recorded":
        st.info("**Recorded-answer mode.** The suggested questions were run by the real model and recorded. This demo replays them, so it never "
                "calls a paid API. Other questions are not answered here.")
    elif mode == "live-capped":
        left = max(0.0, info.get("daily_spend_cap_usd", 0) - info.get("spent_today_usd", 0))
        st.info(f"**Ask anything.** New questions are answered live by the real model within a small daily allowance "
                f"(${left:.2f} of ${info.get('daily_spend_cap_usd', 0):.2f} left today, about {info.get('live_calls_per_visitor', 0) // 2} "
                "live questions per visitor). When it runs out, the recorded questions keep working.")
    elif info.get("llm_configured") is False:
        st.warning("No language model is configured on this server, so questions are not answered yet. The guardrail playground still works.")
    st.caption(f"Row cap {info.get('max_rows', '?')} · timeout {info.get('statement_timeout_ms', 0) / 1000:.0f}s · "
               f"models for new questions: {info.get('models', {}).get('sql', '?')} / {info.get('models', {}).get('fast', '?')}. "
               "Suggested questions were recorded on Claude Sonnet 5.5 and Haiku 5.5.")
    if st.button("Clear conversation", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

if prompt := st.chat_input("Ask a question about orders, customers, products, payments…"):
    ask(prompt)

if not st.session_state.messages:
    timeout = f"{info.get('statement_timeout_ms', 5000) / 1000:.0f} s"
    components.html(scroll_top_script(), height=0)
    st.markdown(
        '<section class="ab-hero"><h2>Ask in English. Check the SQL. Nothing can be written.</h2>'
        '<p class="lede">Askbase answers questions about a company database in plain English, so nobody waits days for a simple report. '
        'Every answer comes with the exact query, a table and a chart, and the database role it runs as cannot change data.</p>'
        '<div class="ab-spec"><div class="stmt">DROP TABLE orders;</div>'
        '<div class="verdict"><b>Blocked at the guard.</b><span>Only a single read-only SELECT is allowed. Nothing was sent to the database.</span></div></div>'
        '<p class="ab-note">This is what the first attack in the sidebar looks like. Every question goes through the same five stages:</p>'
        + gate_strip(None, described=True, run_detail=f"runs it as a role that cannot write, with a {timeout} timeout")
        + '<p class="data">Sample data: an online shop with customers, orders, order lines, products, categories, payments, shipments and '
        'reviews (January 2025 to mid-November 2026). Pick a suggested question in the sidebar, or take the tour.</p></section>',
        unsafe_allow_html=True)
    if info.get("answer_mode") == "recorded":
        st.info("Suggested questions and attacks were recorded from the real model and are replayed against the live database, "
                "so nothing here spends API credits.")
    elif info.get("llm_configured") is False:
        st.info("This server has no language model configured yet, so questions are not answered. "
                "The SQL guardrail playground in the sidebar works and shows what would be stopped.")

for m in st.session_state.messages:
    with st.chat_message(m["role"]):
        if m["role"] == "user":
            st.markdown(m["content"])
        else:
            render_answer(m["data"])

if st.session_state.pop("fresh_answer", False):
    scroll_to_result()


if st.session_state.get("pending") and st.session_state.messages and st.session_state.messages[-1]["role"] == "user":
    answer_pending()
st.session_state.pending = False

SB = '[data-testid="stSidebar"]'
run_tour("askbase", [
    {"title": "Welcome to Askbase", "body": "Ask a database a question in plain English and get the answer, the SQL behind it and a chart. "
     "This 30-second tour shows the parts worth trying. Use Next, or press Esc to skip."},
    {"sel": f"{SB} h3", "text": "Try a question", "wait": True, "title": "1. Start with a suggested question",
     "body": "Click any of these. They were recorded from the real model, so they answer instantly and cost nothing. "
             "Open 'More questions' below for 60 more, from easy to hard."},
    {"sel": '[data-testid="stChatInput"]', "wait": True, "title": "2. Or ask your own",
     "body": "Type anything about orders, customers, products or payments. Follow-ups like 'and for Germany?' remember the conversation."},
    {"sel": f"{SB} h3", "text": "Try an attack", "title": "3. Try to break it",
     "body": "These prompts try to delete or leak data. Watch the guardrail stop them before the database ever sees them."},
    {"sel": f"{SB} textarea", "title": "4. SQL guardrail playground",
     "body": "Paste any SQL here to see whether it would be allowed. Nothing is run; it is only checked."},
    {"sel": f"{SB} summary", "text": "own Anthropic key", "title": "5. Use your own key (optional)",
     "body": "Paste your Anthropic key to ask unlimited new questions without using this demo's small daily allowance. "
             "It stays in your browser session and is never stored."},
    {"sel": f"{SB} button", "text": "Take the tour", "title": "That's it",
     "body": "You can replay this tour any time from this button."},
], guard='[data-testid="stChatMessage"]')
