import base64

import httpx
import pytest

from app.config import settings
from app.schemas import ErrorKind, PRReference
from app.services import github

REF = PRReference(owner="o", repo="r", pull_number=1)


def _client(handler):
    return httpx.Client(
        transport=httpx.MockTransport(handler), base_url="https://api.github.com"
    )


def test_fetch_pr_metadata_ok():
    def handler(_request):
        return httpx.Response(
            200,
            json={
                "base": {"sha": "b1"},
                "head": {"sha": "h1"},
                "changed_files": 2,
                "title": "T",
            },
        )

    meta = github.fetch_pr_metadata(REF, client=_client(handler))
    assert (meta.base_sha, meta.head_sha) == ("b1", "h1")
    assert meta.changed_files == 2
    assert meta.title == "T"


@pytest.mark.parametrize(
    "status,kind",
    [
        (401, ErrorKind.unauthorized),
        (404, ErrorKind.pr_not_found),
        (429, ErrorKind.rate_limited),
        (500, ErrorKind.upstream_error),
    ],
)
def test_fetch_status_mapping(status, kind):
    def handler(_request):
        return httpx.Response(status, json={})

    with pytest.raises(github.GitHubFetchError) as exc:
        github.fetch_pr_metadata(REF, client=_client(handler))
    assert exc.value.kind == kind


def test_fetch_403_rate_limited():
    def handler(_request):
        return httpx.Response(
            403, headers={"X-RateLimit-Remaining": "0"}, json={}
        )

    with pytest.raises(github.GitHubFetchError) as exc:
        github.fetch_pr_diff(REF, client=_client(handler))
    assert exc.value.kind == ErrorKind.rate_limited


def test_fetch_403_forbidden():
    def handler(_request):
        return httpx.Response(403, json={})

    with pytest.raises(github.GitHubFetchError) as exc:
        github.fetch_pr_diff(REF, client=_client(handler))
    assert exc.value.kind == ErrorKind.forbidden


def test_fetch_pr_diff_ok():
    diff = "diff --git a/a b/a\n"

    def handler(_request):
        return httpx.Response(200, text=diff)

    assert github.fetch_pr_diff(REF, client=_client(handler)) == diff


def test_fetch_file_content_base64():
    content = base64.b64encode(b"hello").decode()

    def handler(_request):
        return httpx.Response(200, json={"encoding": "base64", "content": content})

    result = github.fetch_file_content(REF, "a.py", "h1", client=_client(handler))
    assert result == "hello"


def test_fetch_file_content_404_returns_none():
    def handler(_request):
        return httpx.Response(404, json={})

    assert github.fetch_file_content(REF, "a.py", "h1", client=_client(handler)) is None


def test_fetch_file_content_binary_returns_none():
    content = base64.b64encode(b"\xff\xfe\x00").decode()

    def handler(_request):
        return httpx.Response(200, json={"encoding": "base64", "content": content})

    result = github.fetch_file_content(REF, "a.bin", "h1", client=_client(handler))
    assert result is None


def test_token_header_present(monkeypatch):
    monkeypatch.setattr(settings, "github_token", "tok")
    captured = {}

    def handler(request):
        captured["auth"] = request.headers.get("Authorization")
        return httpx.Response(200, text="")

    client = github._build_client(transport=httpx.MockTransport(handler))
    github.fetch_pr_diff(REF, client=client)
    assert captured["auth"] == "Bearer tok"


def test_no_token_header(monkeypatch):
    monkeypatch.setattr(settings, "github_token", "")
    captured = {}

    def handler(request):
        captured["auth"] = request.headers.get("Authorization")
        return httpx.Response(200, text="")

    client = github._build_client(transport=httpx.MockTransport(handler))
    github.fetch_pr_diff(REF, client=client)
    assert captured["auth"] is None

def test_create_review_comment_success():
    def handler(request):
        assert request.method == "POST"
        return httpx.Response(201, json={"id": 1})

    github.create_review_comment(REF, "body", client=_client(handler))


def test_create_review_comment_error_mapping():
    def handler(_request):
        return httpx.Response(403, json={})

    with pytest.raises(github.GitHubFetchError) as exc:
        github.create_review_comment(REF, "body", client=_client(handler))
    assert exc.value.kind == ErrorKind.forbidden


def test_create_review_comment_timeout():
    def handler(_request):
        raise httpx.TimeoutException("boom")

    with pytest.raises(github.GitHubFetchError) as exc:
        github.create_review_comment(REF, "body", client=_client(handler))
    assert exc.value.kind == ErrorKind.timeout

def test_read_retry_then_success():
    statuses = [429, 200]

    def handler(_request):
        code = statuses.pop(0)
        if code == 200:
            return httpx.Response(
                200,
                json={
                    "base": {"sha": "b"},
                    "head": {"sha": "h"},
                    "changed_files": 1,
                    "title": "t",
                },
            )
        return httpx.Response(code, json={})

    waits = []
    retry = github.RetrySpec(
        max_retries=2,
        base_delay=1.0,
        max_delay=8.0,
        jitter=lambda _n: 0.0,
        clock=lambda: 0.0,
        sleep=lambda s: waits.append(s),
    )
    meta = github.fetch_pr_metadata(
        REF,
        client=_client(handler),
        retry=retry,
        counter=github.CallCounter(limit=10),
    )
    assert meta.base_sha == "b"
    assert waits == [1.0]


def test_read_404_not_retried():
    calls = {"n": 0}

    def handler(_request):
        calls["n"] += 1
        return httpx.Response(404, json={})

    retry = github.RetrySpec(
        max_retries=2,
        jitter=lambda _n: 0.0,
        clock=lambda: 0.0,
        sleep=lambda _s: None,
    )
    with pytest.raises(github.GitHubFetchError):
        github.fetch_pr_metadata(
            REF,
            client=_client(handler),
            retry=retry,
            counter=github.CallCounter(limit=10),
        )
    assert calls["n"] == 1