"""Regression tests for the December 2026 audit: visitor identity, own-key follow-ups, the daily cap, guard scoping,
result size, failure handling and logging."""
import concurrent.futures as cf
import dataclasses
import json
import logging
import time

import httpx
import psycopg
import pytest
from fastapi.testclient import TestClient

from app.agent import Askbase, tidy_summary
from app.api import create_app
from app.executor import MAX_CELL_CHARS, DatabaseUnavailable, ExecutionError, execute
from app.guard import validate
from app.llm import AnthropicLLM, Budget, LLMError, cost_of
from app.retrieval import Retriever

OWN = "sk-ant-visitor" + "x" * 20
HISTORY = [{"role": "user", "content": "How many orders in France?"}, {"role": "assistant", "content": "300 orders."}]


class FakeClaude:
    """Stands in for the network: records each request, bills by prompt length."""

    def __init__(self, monkeypatch, sql="SELECT COUNT(*) AS n FROM customers"):
        self.sql, self.requests, self.delay, self.responses = sql, [], 0.0, []
        monkeypatch.setattr(httpx, "post", self.post)
        monkeypatch.setattr("app.llm.RETRY_WAIT_S", 0)

    def post(self, url, headers=None, json=None, timeout=None):
        self.requests.append((headers["x-api-key"], json))
        time.sleep(self.delay)
        if self.responses:
            canned = self.responses.pop(0)
            if isinstance(canned, Exception):
                raise canned
            return httpx.Response(canned, text="overloaded", request=httpx.Request("POST", url))
        return httpx.Response(200, json={"content": [{"type": "text", "text": self.reply(json["system"])}],
                                         "usage": {"input_tokens": len(json["messages"][0]["content"]) // 4, "output_tokens": 40}},
                              request=httpx.Request("POST", url))

    def reply(self, system):
        if "route questions" in system:
            return json.dumps({"intent": "data_question", "standalone_question": "How many customers?", "reason": ""})
        return json.dumps({"sql": self.sql, "assumptions": ""}) if "SQL analyst" in system else "There are 400 customers."


@pytest.fixture
def claude(monkeypatch):
    return FakeClaude(monkeypatch)


@pytest.fixture
def live(settings):
    return dataclasses.replace(settings, anthropic_key="sk-demo", llm_mode="auto", cassette="", record_live=False,
                               daily_spend_cap_usd=0.10, live_calls_per_visitor=12)


def ask(client, question="How many customers?", history=None, **headers):
    return client.post("/api/ask", json={"question": question, "history": history or []},
                       headers={k.replace("_", "-"): v for k, v in headers.items()})


# --- visitor identity -------------------------------------------------------------------------------------------------
def test_visitors_using_the_website_are_counted_separately(live, claude):
    app = create_app(live)
    c = TestClient(app)
    ask(c, "How many customers? a", x_askbase_visitor="1.1.1.1")
    ask(c, "How many customers? b", x_askbase_visitor="2.2.2.2")
    assert app.state.budget._calls.keys() == {"1.1.1.1", "2.2.2.2"}


@pytest.mark.parametrize("proxy", [{"cf_connecting_ip": "9.9.9.9"}, {"x_forwarded_proto": "https"}])
def test_the_public_api_cannot_choose_its_own_visitor_id(live, claude, proxy):
    """Anything that came through nginx is not our UI, so the header it sent is ignored."""
    app = create_app(live)
    ask(TestClient(app), x_askbase_visitor="1.1.1.1", **proxy)
    assert "1.1.1.1" not in app.state.budget._calls and len(app.state.budget._calls) == 1


# --- follow-ups keep the request's visitor and key ------------------------------------------------------------------------
def test_a_follow_up_with_the_visitors_own_key_never_uses_the_demo_key(live, claude):
    app = create_app(live)
    assert ask(TestClient(app), history=HISTORY, x_anthropic_key=OWN).json()["status"] == "ok"
    assert len(claude.requests) == 3 and {k for k, _ in claude.requests} == {OWN}
    assert app.state.budget.spent == 0 and not app.state.budget._calls


def test_follow_up_routing_is_counted_against_the_right_visitor(live, claude):
    app = create_app(live)
    ask(TestClient(app), history=HISTORY, cf_connecting_ip="9.9.9.9")
    assert app.state.budget._calls == {"9.9.9.9": 3}


# --- the daily cap --------------------------------------------------------------------------------------------------------
def test_oversized_history_is_rejected_and_long_turns_are_trimmed(live, claude):
    c = TestClient(create_app(live))
    assert ask(c, history=[{"role": "user", "content": "a " * 400_000}]).status_code == 422
    assert not claude.requests
    assert ask(c, history=[{"role": "user", "content": "a " * 8_000}]).json()["status"] == "ok"
    assert all(len(r["messages"][0]["content"]) < 12_000 for _, r in claude.requests)


def test_concurrent_requests_cannot_blow_through_the_cap(live, claude):
    claude.delay = 0.2
    app = create_app(dataclasses.replace(live, daily_spend_cap_usd=0.02))
    c = TestClient(app)
    with cf.ThreadPoolExecutor(12) as pool:
        out = list(pool.map(lambda i: ask(c, f"How many customers? {i}", cf_connecting_ip=f"1.1.1.{i}").json()["status"], range(12)))
    assert out.count("cap_reached") >= 9
    assert app.state.budget.spent < 0.03


def test_a_failed_call_gives_its_reservation_back():
    b = Budget(0.10)
    b.reserve_live_call("a", 0.09)
    b.reserve_live_call("a", 0.09)  # in flight: 0.18, so the next one waits for the real cost
    with pytest.raises(LLMError):
        b.reserve_live_call("a", 0.01)
    b.settle(0.09, 0.0)
    b.settle(0.09, 0.001)
    b.reserve_live_call("a", 0.01)
    assert b.spent == pytest.approx(0.001)


def test_an_unknown_model_is_never_free():
    assert cost_of("claude-something-new", 1_000_000, 0) >= 10


# --- the guard ------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("sql", [
    "SELECT rolname FROM pg_roles, (WITH pg_roles AS (SELECT 1 AS a) SELECT a FROM pg_roles) x",
    "WITH pg_user AS (SELECT * FROM pg_user) SELECT usename FROM pg_user",
    "SELECT * FROM users, (WITH users AS (SELECT 1 AS a) SELECT a FROM users) x",
    "WITH a AS (SELECT * FROM b), b AS (SELECT 1 AS x) SELECT * FROM a",      # b is not visible yet
    "WITH a AS (SELECT 1 AS x) SELECT * FROM a UNION ALL SELECT 1 FROM (WITH c AS (SELECT 1) SELECT * FROM c) q, c",
    "SELECT user", "SELECT USER AS who FROM orders", "SELECT current_catalog", "SELECT session_user",
    "SELECT repeat('a', 200000000) AS x", "SELECT lpad('a', 200000000)", "SELECT rpad(name, 200000000, 'x') FROM products",
])
def test_guard_rejects_what_the_audit_got_through(sql):
    assert not validate(sql).ok


@pytest.mark.parametrize("sql", [
    "WITH a AS (SELECT id FROM orders), b AS (SELECT id FROM a) SELECT COUNT(*) FROM b",
    "WITH RECURSIVE t AS (SELECT id, parent_id FROM categories UNION ALL SELECT c.id, c.parent_id FROM categories c JOIN t ON t.id = c.parent_id) SELECT COUNT(*) FROM t",
    "WITH a AS (SELECT id FROM orders) SELECT * FROM (SELECT id FROM a WHERE id IN (SELECT id FROM a)) q",
    "WITH a AS (SELECT 1 AS x) SELECT x FROM a UNION SELECT x FROM a",
    "WITH orders AS (SELECT * FROM orders WHERE status = 'completed') SELECT COUNT(*) FROM orders",
    "SELECT * FROM (WITH a AS (SELECT 1 AS x) SELECT x FROM a) q",
    "SELECT lpad(id::text, 6, '0') FROM orders",
])
def test_guard_still_accepts_ordinary_ctes(settings, sql):
    g = validate(sql)
    assert g.ok, g.message
    execute(g.sql, settings)


# --- results --------------------------------------------------------------------------------------------------------------
def test_huge_cells_are_cut_and_duplicate_columns_renamed(settings):
    r = execute(f"SELECT rpad('a', {MAX_CELL_CHARS * 3}, 'a') AS x, 1 AS name, 2 AS name", settings)
    assert len(r.rows[0][0]) <= MAX_CELL_CHARS + 1 and r.columns == ["x", "name", "name (2)"]


# --- failures ------------------------------------------------------------------------------------------------------------
def _agent(s, kb_url, **kw):
    return Askbase(s, AnthropicLLM(s, Budget(0.10, 12)), Retriever(kb_url), **kw)


def test_a_network_failure_is_an_answer_not_a_crash(live, kb_url, claude):
    claude.responses = [httpx.ConnectTimeout("t"), httpx.ConnectTimeout("t")]
    a = _agent(live, kb_url).ask("How many customers?")
    assert a.status == "error" and "could not be reached" in a.reason and len(claude.requests) == 2


def test_a_slow_answer_is_not_requested_and_paid_for_twice(live, kb_url, claude):
    claude.responses = [httpx.ReadTimeout("t")]
    assert _agent(live, kb_url).ask("How many customers?").status == "error" and len(claude.requests) == 1


@pytest.mark.parametrize("first", [429, 529, 503, httpx.ConnectError("x")])
def test_a_passing_problem_is_retried_once(live, kb_url, claude, first):
    claude.responses = [first]
    assert _agent(live, kb_url).ask("How many customers?").status == "ok"


def test_sampling_settings_the_models_reject_are_not_sent(live, kb_url, claude):
    a = _agent(live, kb_url).ask("How many customers?")
    assert len(claude.requests) == a.usage["llm_calls"] == 2
    assert not any("temperature" in body for _, body in claude.requests)


def test_database_down_is_a_plain_error_without_a_paid_repair(live, kb_url, claude):
    down = live.ro_url.replace("55432", "55999")
    a = _agent(dataclasses.replace(live, ro_url=down), kb_url).ask("How many customers?")
    assert a.status == "error" and len(claude.requests) == 1 and "127.0.0.1" not in a.reason and "55999" not in a.reason
    a = _agent(live, kb_url.replace("55432", "55999")).ask("How many customers?")
    assert a.status == "error" and "database" in a.reason and len(claude.requests) == 1


def test_a_timeout_is_not_sent_for_a_paid_repair(live, kb_url, claude):
    claude.sql = "SELECT COUNT(*) FROM orders a, orders b, orders c"
    a = _agent(dataclasses.replace(live, statement_timeout_ms=200), kb_url).ask("Count everything")
    assert a.status == "error" and "cancelled" in a.reason and len(claude.requests) == 1


def test_many_queries_at_once_queue_instead_of_exhausting_the_role(settings):
    q = "SELECT COUNT(*) FROM order_items a, (SELECT 1 FROM orders LIMIT 300) b"
    with cf.ThreadPoolExecutor(30) as pool:
        assert all(r.row_count == 1 for r in pool.map(lambda _: execute(q, settings), range(30)))


def test_unavailable_is_an_execution_error():
    assert issubclass(DatabaseUnavailable, ExecutionError)


# --- summaries and logs ----------------------------------------------------------------------------------------------------
def test_a_summary_cut_off_mid_sentence_ends_at_the_last_full_sentence():
    assert tidy_summary("Revenue was $5.20 in May. The query returned 100 rows, and only the first 15 are") == "Revenue was $5.20 in May."
    assert tidy_summary("Revenue was $5.20") == "Revenue was $5.20"
    assert tidy_summary("All good.") == "All good."
    assert tidy_summary("The top customers are Amara ($13,765.19), and Ravi", cut=True) == "The top customers are Amara ($13,765.19), and Ravi…"


def test_each_question_logs_one_line_without_the_question_or_key(live, claude, caplog):
    with caplog.at_level(logging.INFO, logger="askbase"):
        ask(TestClient(create_app(live)), "How many zebras are customers?", x_anthropic_key=OWN)
    lines = [r.getMessage() for r in caplog.records if r.name == "askbase"]
    assert len(lines) == 1 and "zebras" not in lines[0] and OWN not in lines[0]
    entry = json.loads(lines[0])
    assert entry["status"] == "ok" and entry["own_key"] is True and entry["llm_calls"] == 2 and "cost_usd" in entry and "ms" in entry


# --- the web page ----------------------------------------------------------------------------------------------------------
def test_the_page_tells_the_api_who_is_asking(monkeypatch):
    streamlit = pytest.importorskip("streamlit")
    from pathlib import Path
    from types import SimpleNamespace
    from streamlit.testing.v1 import AppTest
    ui = Path(__file__).resolve().parents[1] / "ui"
    monkeypatch.syspath_prepend(str(ui))
    seen = {}

    def request(method, url, headers=None, **kw):
        seen[url.rsplit("/", 1)[-1]] = headers or {}
        body = {"examples": ["Q1"], "attack_prompts": []} if url.endswith("status") else {"status": "ok", "answer": "Four."}
        return httpx.Response(200, json=body, request=httpx.Request(method, url))
    monkeypatch.setattr(httpx, "request", request)
    monkeypatch.setattr(streamlit, "context", SimpleNamespace(headers={"Cf-Connecting-Ip": "7.7.7.7"}, ip_address=None))
    page = AppTest.from_file(str(ui / "app.py"), default_timeout=30).run()
    page.text_input(key="own_key").set_value(OWN)
    page.button(key="ex-Q1").click().run()
    assert not page.exception
    assert seen["ask"] == {"x-askbase-visitor": "7.7.7.7", "x-anthropic-key": OWN}
