import json

import pytest

from app.core import webhook as webhook_core
from app.schemas import WebhookStatus


def _body(
    action="opened",
    full_name="owner/repo",
    number=1,
    html_url="https://github.com/owner/repo/pull/1",
) -> bytes:
    return json.dumps(
        {
            "action": action,
            "repository": {"full_name": full_name},
            "pull_request": {"number": number, "html_url": html_url},
        }
    ).encode()


def test_ping_ignored():
    decision = webhook_core.evaluate_event("ping", b"{}")
    assert decision.status == WebhookStatus.ignored
    assert decision.reason == "unsupported_event"


def test_missing_event_type_ignored():
    decision = webhook_core.evaluate_event(None, b"{}")
    assert decision.status == WebhookStatus.ignored
    assert decision.reason == "missing_event_type"


def test_closed_action_ignored():
    decision = webhook_core.evaluate_event("pull_request", _body(action="closed"))
    assert decision.status == WebhookStatus.ignored
    assert decision.reason == "unsupported_action"


@pytest.mark.parametrize("action", ["opened", "synchronize"])
def test_trigger_actions_accepted(action):
    decision = webhook_core.evaluate_event("pull_request", _body(action=action))
    assert decision.status == WebhookStatus.accepted
    assert decision.pr_url == "https://github.com/owner/repo/pull/1"


def test_non_json_invalid():
    with pytest.raises(webhook_core.WebhookError) as exc:
        webhook_core.evaluate_event("pull_request", b"not json")
    assert exc.value.kind.value == "payload_invalid"


def test_missing_action_invalid():
    with pytest.raises(webhook_core.WebhookError):
        webhook_core.evaluate_event("pull_request", b'{"repository":{}}')


def test_missing_number_invalid():
    body = json.dumps(
        {
            "action": "opened",
            "repository": {"full_name": "owner/repo"},
            "pull_request": {"html_url": "https://github.com/owner/repo/pull/1"},
        }
    ).encode()
    with pytest.raises(webhook_core.WebhookError):
        webhook_core.evaluate_event("pull_request", body)


def test_non_github_url_invalid():
    with pytest.raises(webhook_core.WebhookError):
        webhook_core.evaluate_event(
            "pull_request",
            _body(html_url="https://gitlab.com/owner/repo/pull/1"),
        )


def test_mismatch_full_name_invalid():
    with pytest.raises(webhook_core.WebhookError):
        webhook_core.evaluate_event(
            "pull_request", _body(full_name="other/repo")
        )