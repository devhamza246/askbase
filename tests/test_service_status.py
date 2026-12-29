"""The line the home server reads to tell Hamza that Claude stopped accepting the shared key. No network, no paid calls."""
import httpx
import pytest

from app.config import Settings
from app.llm import AnthropicLLM, LLMError, user_key

OK = 'HOMELAB_ALERT {"service": "claude", "state": "ok"}\n'


@pytest.fixture
def ask(monkeypatch):
    """One question to a Claude that answers with this status and body."""
    def run(status, body=None, text="", own_key=""):
        monkeypatch.setattr("app.llm.RETRY_WAIT_S", 0)
        monkeypatch.setattr("app.llm.httpx.post", lambda url, **kw: httpx.Response(
            status, request=httpx.Request("POST", url), **({"json": body} if body else {"text": text})))
        token = user_key.set(own_key)
        try:
            return AnthropicLLM(Settings(anthropic_key="sk-ant-shared", cassette="")).complete("sql", "system", "a question")
        finally:
            user_key.reset(token)
    return run


ANSWER = {"content": [{"type": "text", "text": "hi"}], "usage": {"input_tokens": 1, "output_tokens": 1}, "stop_reason": "end_turn"}


def test_an_answer_reports_ok_on_a_line_of_its_own(ask, capfd):
    ask(200, ANSWER)
    assert capfd.readouterr().err == OK


def test_a_refusal_still_means_that_claude_accepts_the_key(ask, capfd):
    with pytest.raises(LLMError):
        ask(200, {**ANSWER, "stop_reason": "refusal"})
    assert capfd.readouterr().err == OK


@pytest.mark.parametrize("status,text,state", [
    (401, "invalid x-api-key", "key"),
    (400, "Your credit balance is too low to access the Anthropic API.", "credit"),
    (400, "You have reached your specified API usage limits.", "credit"),
    (402, "billing", "credit"),
    (404, "model: claude-sonnet-5-6", "model"),
])
def test_a_problem_hamza_must_fix_is_reported(ask, capfd, status, text, state):
    with pytest.raises(LLMError):
        ask(status, text=text)
    assert capfd.readouterr().err == f'HOMELAB_ALERT {{"service": "claude", "state": "{state}"}}\n'


@pytest.mark.parametrize("status,text", [(429, "rate limit"), (529, "overloaded"), (500, "error"), (400, "max_tokens: too large")])
def test_a_problem_that_passes_or_is_ours_is_not_reported(ask, capfd, status, text):
    with pytest.raises(LLMError):
        ask(status, text=text)
    assert capfd.readouterr().err == ""


def test_a_visitors_own_key_is_never_reported(ask, capfd):
    with pytest.raises(LLMError):
        ask(401, text="invalid x-api-key", own_key="sk-ant-visitor")
    ask(200, ANSWER, own_key="sk-ant-visitor")
    assert capfd.readouterr().err == ""


def test_an_unreachable_api_is_not_reported(monkeypatch, capfd):
    def down(*args, **kwargs):
        raise httpx.ConnectError("no route")
    monkeypatch.setattr("app.llm.RETRY_WAIT_S", 0)
    monkeypatch.setattr("app.llm.httpx.post", down)
    with pytest.raises(LLMError):
        AnthropicLLM(Settings(anthropic_key="sk-ant-shared", cassette="")).complete("sql", "system", "a question")
    assert capfd.readouterr().err == ""
