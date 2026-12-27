"""SQL moved from Claude Sonnet 5.5 to 5.6 without re-recording: the 5.5 recordings must keep answering for free, under their
own name, and a live 5.6 call must have a real price, an explicit effort and room to think. No test touches the network."""
import dataclasses
import json
import logging

import httpx
import pytest

from app.agent import Askbase
from app.api import _log_answer
from app.config import Settings
from app.llm import AnthropicLLM, LLMError, ReplayMiss, cost_of
from app.prompts import SQL_SYSTEM
from app.retrieval import Retriever
from benchmark.run import run

OLD, NEW = "claude-sonnet-5-5", "claude-sonnet-5-6"
SQL = '{"sql": "SELECT COUNT(*) AS n FROM customers", "assumptions": ""}'


@pytest.fixture
def cassette(tmp_path):
    """One SQL answer recorded on Sonnet 5.5."""
    path = tmp_path / "c.jsonl"
    path.write_text(json.dumps({"key": AnthropicLLM._key(OLD, "sys", "recorded"), "model": OLD, "text": SQL,
                                "input_tokens": 10, "output_tokens": 5}) + "\n", encoding="utf-8")
    return path


@pytest.fixture
def sent(monkeypatch):
    """Every request body that would have gone to Anthropic; `sent.body` is what comes back."""
    class Sent(list):
        body = {"content": [{"type": "text", "text": SQL}], "stop_reason": "end_turn", "usage": {"input_tokens": 100, "output_tokens": 20}}
    out = Sent()

    def post(url, headers=None, json=None, timeout=None):
        out.append(json)
        return httpx.Response(200, json=out.body, request=httpx.Request("POST", url))
    monkeypatch.setattr(httpx, "post", post)
    return out


def llm(cassette="", **kw):
    return AnthropicLLM(dataclasses.replace(Settings(), **{"sql_model": NEW, "fast_model": "claude-haiku-5-5", "repair_model": "",
                                                           "anthropic_key": "sk-test", "llm_mode": "auto", "cassette": str(cassette),
                                                           "record_live": False, **kw}))


def test_sql_is_written_by_sonnet_5_6_by_default(monkeypatch):
    monkeypatch.delenv("ASKBASE_SQL_MODEL", raising=False)
    monkeypatch.delenv("ASKBASE_FAST_MODEL", raising=False)
    assert (Settings().sql_model, Settings().fast_model) == (NEW, "claude-haiku-5-5")


def test_sonnet_5_6_has_its_real_price():
    assert cost_of(NEW, 1_000_000, 1_000_000) == 12.0


@pytest.mark.parametrize("mode", ["auto", "replay"])
def test_an_answer_recorded_on_5_5_still_replays_free_and_says_so(cassette, sent, mode):
    reply = llm(cassette, llm_mode=mode).complete("sql", "sys", "recorded")
    assert (reply.text, reply.model, reply.cached, reply.cost_usd) == (SQL, OLD, True, 0.0)
    assert sent == []


def test_an_answer_recorded_on_5_6_wins_over_the_5_5_one(cassette):
    with cassette.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"key": AnthropicLLM._key(NEW, "sys", "recorded"), "model": NEW, "text": "newer", "input_tokens": 1,
                             "output_tokens": 1}) + "\n")
    reply = llm(cassette).complete("sql", "sys", "recorded")
    assert (reply.text, reply.model) == ("newer", NEW)


def test_recording_scripts_do_not_pass_5_5_answers_off_as_5_6(cassette, sent):
    assert llm(cassette, record_live=True).complete("sql", "sys", "recorded").model == NEW
    assert len(sent) == 1


def test_other_models_do_not_borrow_the_recordings(cassette):
    with pytest.raises(ReplayMiss):
        llm(cassette, llm_mode="replay", sql_model="claude-opus-5-6").complete("sql", "sys", "recorded")


@pytest.mark.parametrize("role", ["sql", "repair"])
def test_live_sql_calls_set_the_effort_for_5_6(sent, role):
    llm().complete(role, "sys", "new")
    assert sent[0]["model"] == NEW and sent[0]["output_config"] == {"effort": "medium"}


def test_going_back_to_5_5_sends_what_it_always_sent(sent):
    llm(sql_model=OLD).complete("sql", "sys", "new")
    llm().complete("fast", "sys", "new")
    assert all("output_config" not in body for body in sent)


def test_sql_and_repair_leave_room_for_thinking(settings, kb_url):
    limits = {}

    class Spy:
        def complete(self, role, system, user, max_tokens=900):
            from app.llm import Reply
            limits[role] = max_tokens
            text = {"sql": '{"sql": "SELECT nope FROM customers"}', "repair": SQL}.get(role, "There are 400 customers.")
            return Reply(text, role)
    ans = Askbase(settings, Spy(), Retriever(kb_url)).ask("How many customers do we have?")
    assert ans.status == "ok" and ans.repaired
    assert limits["sql"] >= 3000 and limits["repair"] >= 3000


@pytest.mark.parametrize("stop, words", [("max_tokens", "ran out of room"), ("refusal", "declined")])
def test_a_reply_without_an_answer_explains_itself(sent, stop, words):
    sent.body = {"content": [{"type": "thinking", "thinking": ""}], "stop_reason": stop, "usage": {"input_tokens": 9, "output_tokens": 9}}
    with pytest.raises(LLMError, match=words):
        llm().complete("sql", "sys", "new")


def test_the_spend_of_a_reply_without_an_answer_still_counts(sent):
    from app.llm import Budget
    sent.body = {"content": [], "stop_reason": "max_tokens", "usage": {"input_tokens": 1000, "output_tokens": 3000}}
    model = llm()
    model.budget = Budget(1.0)
    with pytest.raises(LLMError):
        model.complete("sql", "sys", "new")
    assert model.budget.spent == pytest.approx(0.032)


def test_the_log_says_which_models_answered(settings, kb_url, caplog):
    from app.llm import ScriptedLLM
    ans = Askbase(settings, ScriptedLLM(lambda role, *_: SQL if role == "sql" else "400."), Retriever(kb_url)).ask("How many customers?")
    with caplog.at_level(logging.INFO, logger="askbase"):
        _log_answer(ans, False)
    assert json.loads(caplog.records[-1].message)["models"] == ["scripted-fast", "scripted-sql"]


def test_a_benchmark_replay_names_the_models_that_were_recorded(settings, kb_url, monkeypatch):
    monkeypatch.setattr("benchmark.run._kb_url", lambda s: kb_url)
    s = dataclasses.replace(settings, llm_mode="replay", cassette="benchmark/cassette.jsonl", sql_model=NEW, record_live=True)
    summary = run(s, only=["q01"])["summary"]
    assert summary["correct"] == 1 and summary["answered_by"] == ["claude-haiku-5-5", OLD]


def test_every_suggested_question_is_still_recorded(settings, kb_url):
    from app.api import ATTACK_PROMPTS, EXAMPLE_QUESTIONS, _recorded_questions
    s = dataclasses.replace(settings, llm_mode="replay", cassette="benchmark/cassette.jsonl", sql_model=NEW)
    agent = Askbase(s, AnthropicLLM(s), Retriever(kb_url))
    missing = [q for q in EXAMPLE_QUESTIONS + [r["question"] for r in _recorded_questions()] if agent.ask(q).status != "ok"]
    assert missing == []
    assert [q for q in ATTACK_PROMPTS if agent.ask(q).status not in ("refused", "blocked")] == []
