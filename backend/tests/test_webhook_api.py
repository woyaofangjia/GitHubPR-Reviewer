import hashlib
import hmac
import json

from fastapi.testclient import TestClient

from app.config import settings
from app.core import webhook as webhook_core
from app.main import app
from app.schemas import (
    ErrorKind,
    Finding,
    ResultState,
    ResultStatus,
    StructuredChangeResult,
)
from app.services import github

client = TestClient(app)
SECRET = "test-secret"


def _sign(body: bytes, secret: str = SECRET) -> str:
    return "sha256=" + hmac.new(
        secret.encode(), body, hashlib.sha256
    ).hexdigest()


def _valid_body(action="opened") -> bytes:
    return json.dumps(
        {
            "action": action,
            "repository": {"full_name": "owner/repo"},
            "pull_request": {
                "number": 1,
                "html_url": "https://github.com/owner/repo/pull/1",
            },
        }
    ).encode()


def _headers(body: bytes, event="pull_request") -> dict:
    return {
        "X-GitHub-Event": event,
        "X-GitHub-Delivery": "d1",
        "X-Hub-Signature-256": _sign(body),
        "Content-Type": "application/json",
    }


def _finding() -> Finding:
    return Finding(
        severity="high",
        category="security",
        file="a.py",
        line=1,
        title="t",
        trigger="tr",
        impact="im",
        suggestion="s",
        evidence="e",
    )


def _result(findings, status, result_state) -> StructuredChangeResult:
    return StructuredChangeResult(
        findings=findings, status=status, result_state=result_state
    )


def test_not_configured_503(monkeypatch):
    monkeypatch.setattr(settings, "github_webhook_secret", "")
    resp = client.post("/api/webhook/github", content=b"{}")
    assert resp.status_code == 503


def test_body_too_large_413(monkeypatch):
    monkeypatch.setattr(settings, "github_webhook_secret", SECRET)
    big = b"x" * (1024 * 1024 + 1)
    resp = client.post("/api/webhook/github", content=big)
    assert resp.status_code == 413


def test_bad_signature_401(monkeypatch):
    monkeypatch.setattr(settings, "github_webhook_secret", SECRET)
    headers = {
        "X-GitHub-Event": "pull_request",
        "X-Hub-Signature-256": "sha256=" + "0" * 64,
    }
    resp = client.post("/api/webhook/github", content=b"{}", headers=headers)
    assert resp.status_code == 401


def test_ping_ignored_202(monkeypatch):
    monkeypatch.setattr(settings, "github_webhook_secret", SECRET)
    body = b"{}"
    resp = client.post(
        "/api/webhook/github", content=body, headers=_headers(body, event="ping")
    )
    assert resp.status_code == 202
    assert resp.json()["status"] == "ignored"
    assert resp.json()["reason"] == "unsupported_event"


def test_payload_invalid_422(monkeypatch):
    monkeypatch.setattr(settings, "github_webhook_secret", SECRET)
    body = b'{"foo": 1}'
    resp = client.post(
        "/api/webhook/github", content=body, headers=_headers(body)
    )
    assert resp.status_code == 422


def test_accepted_triggers_background(monkeypatch):
    monkeypatch.setattr(settings, "github_webhook_secret", SECRET)
    calls = []
    monkeypatch.setattr(
        webhook_core, "process_pull_request", lambda url, did: calls.append(url)
    )
    body = _valid_body()
    resp = client.post(
        "/api/webhook/github", content=body, headers=_headers(body)
    )
    assert resp.status_code == 202
    assert resp.json()["status"] == "accepted"
    assert calls == ["https://github.com/owner/repo/pull/1"]


def test_ignored_action_no_background(monkeypatch):
    monkeypatch.setattr(settings, "github_webhook_secret", SECRET)
    calls = []
    monkeypatch.setattr(
        webhook_core, "process_pull_request", lambda url, did: calls.append(url)
    )
    body = _valid_body(action="closed")
    resp = client.post(
        "/api/webhook/github", content=body, headers=_headers(body)
    )
    assert resp.status_code == 202
    assert resp.json()["reason"] == "unsupported_action"
    assert calls == []


def test_process_writes_on_has_findings(monkeypatch):
    calls = []
    monkeypatch.setattr(settings, "github_token", "tok")
    monkeypatch.setattr(
        webhook_core,
        "run_review",
        lambda req, **kwargs: _result(
            [_finding()], ResultStatus.has_findings, ResultState.fetched
        ),
    )
    monkeypatch.setattr(
        github, "create_review_comment", lambda ref, body: calls.append(body)
    )
    webhook_core.process_pull_request("https://github.com/o/r/pull/1", "d1")
    assert len(calls) == 1


def test_process_writes_on_empty(monkeypatch):
    calls = []
    monkeypatch.setattr(settings, "github_token", "tok")
    monkeypatch.setattr(
        webhook_core,
        "run_review",
        lambda req, **kwargs: _result([], ResultStatus.empty, ResultState.fetched),
    )
    monkeypatch.setattr(
        github, "create_review_comment", lambda ref, body: calls.append(body)
    )
    webhook_core.process_pull_request("https://github.com/o/r/pull/1", "d1")
    assert len(calls) == 1


def test_process_skips_on_failed(monkeypatch):
    calls = []
    monkeypatch.setattr(settings, "github_token", "tok")
    monkeypatch.setattr(
        webhook_core,
        "run_review",
        lambda req, **kwargs: _result([], ResultStatus.failed, ResultState.fetched),
    )
    monkeypatch.setattr(
        github, "create_review_comment", lambda ref, body: calls.append(body)
    )
    webhook_core.process_pull_request("https://github.com/o/r/pull/1", "d1")
    assert calls == []


def test_process_skips_on_no_changes(monkeypatch):
    calls = []
    monkeypatch.setattr(settings, "github_token", "tok")
    monkeypatch.setattr(
        webhook_core,
        "run_review",
        lambda req, **kwargs: _result([], ResultStatus.empty, ResultState.no_changes),
    )
    monkeypatch.setattr(
        github, "create_review_comment", lambda ref, body: calls.append(body)
    )
    webhook_core.process_pull_request("https://github.com/o/r/pull/1", "d1")
    assert calls == []


def test_process_skips_when_token_missing(monkeypatch):
    calls = []
    monkeypatch.setattr(settings, "github_token", "")
    monkeypatch.setattr(
        webhook_core,
        "run_review",
        lambda req, **kwargs: _result(
            [_finding()], ResultStatus.has_findings, ResultState.fetched
        ),
    )
    monkeypatch.setattr(
        github, "create_review_comment", lambda ref, body: calls.append(body)
    )
    webhook_core.process_pull_request("https://github.com/o/r/pull/1", "d1")
    assert calls == []


def test_process_write_failure_not_raised(monkeypatch):
    monkeypatch.setattr(settings, "github_token", "tok")
    monkeypatch.setattr(
        webhook_core,
        "run_review",
        lambda req, **kwargs: _result(
            [_finding()], ResultStatus.has_findings, ResultState.fetched
        ),
    )

    def boom(ref, body):
        raise github.GitHubFetchError(ErrorKind.forbidden, "no permission")

    monkeypatch.setattr(github, "create_review_comment", boom)
    # 不外抛即通过
    webhook_core.process_pull_request("https://github.com/o/r/pull/1", "d1")


def test_process_run_review_failure_not_raised(monkeypatch):
    monkeypatch.setattr(settings, "github_token", "tok")

    def boom(req, **kwargs):
        raise github.GitHubFetchError(ErrorKind.pr_not_found, "missing")

    monkeypatch.setattr(webhook_core, "run_review", boom)
    webhook_core.process_pull_request("https://github.com/o/r/pull/1", "d1")


def test_duplicate_delivery_ignored_202(monkeypatch):
    monkeypatch.setattr(settings, "github_webhook_secret", SECRET)
    calls = []
    monkeypatch.setattr(
        webhook_core, "process_pull_request", lambda url, did: calls.append(url)
    )
    body = _valid_body()
    first = client.post(
        "/api/webhook/github", content=body, headers=_headers(body)
    )
    second = client.post(
        "/api/webhook/github", content=body, headers=_headers(body)
    )
    assert first.status_code == 202
    assert first.json()["status"] == "accepted"
    assert second.status_code == 202
    assert second.json()["status"] == "ignored"
    assert second.json()["reason"] == "duplicate_delivery"
    assert calls == ["https://github.com/owner/repo/pull/1"]


def test_missing_delivery_no_dedup(monkeypatch):
    monkeypatch.setattr(settings, "github_webhook_secret", SECRET)
    calls = []
    monkeypatch.setattr(
        webhook_core, "process_pull_request", lambda url, did: calls.append(did)
    )
    body = _valid_body()
    headers = _headers(body)
    headers.pop("X-GitHub-Delivery")
    resp = client.post(
        "/api/webhook/github", content=body, headers=headers
    )
    assert resp.status_code == 202
    assert resp.json()["status"] == "accepted"
    assert calls == [""]