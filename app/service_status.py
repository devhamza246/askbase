"""Tells the home server whether a paid service still accepts us. Homelab reads this line and posts to Slack.

Homelab docs: docs/app-alerts.md. Never add free text, keys or visitor data to the line."""
import json
import re
import sys

_CREDIT = re.compile(r"credit balance|usage limits|spend(ing)? (cap|limit)|prepay|depleted", re.I)


def state_of(status: int | None, message: str = "") -> str | None:
    """'key', 'credit' or 'model' when Hamza must act. None for problems that pass by themselves."""
    if status == 402 or (status in (400, 403, 429) and _CREDIT.search(message)):
        return "credit"
    if status in (401, 403) or (status == 400 and re.search(r"api key", message, re.I)):
        return "key"
    return "model" if status == 404 else None


def report(service: str, state: str | None) -> None:
    """state: 'ok' after an answer, or the result of state_of()."""
    if state:  # __stderr__: Celery replaces stdout and stderr and would put its own text in front
        print("HOMELAB_ALERT " + json.dumps({"service": service, "state": state}), file=sys.__stderr__, flush=True)
