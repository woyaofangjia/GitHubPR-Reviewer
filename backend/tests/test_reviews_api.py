from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.schemas import ErrorKind, PrMetadata
from app.services import analyzer, github

client = TestClient(app)

MODIFIED_DIFF = (
    "diff --git a/app.py b/app.py\n"
    "--- a/app.py\n"
    "+++ b/app.py\n"
    "@@ -1,2 +1,3 @@\n"
    " def run():\n"
    "-    old()\n"
    "+    new()\n"
    "+    log()\n"
)


def test_diff_only_end_to_end(monkeypatch):
    monkeypatch.setattr(
        analyzer, "analyze", lambda structured, context, **kwargs: []
    )
    response = client.post("/api/reviews", json={"diff": MODIFIED_DIFF})
    assert response.status_code == 200
    body = response.json()
    assert body["result_state"] == "fetched"
    assert body["findings"] == []
    assert body["status"] == "empty"
    assert body["structured_diff"]["file_count"] == 1
    assert body["context"] == []


def test_empty_diff_is_no_changes():
    response = client.post("/api/reviews", json={"diff": ""})
    assert response.status_code == 200
    assert response.json()["result_state"] == "no_changes"


def test_both_sources_422():
    response = client.post(
        "/api/reviews",
        json={"pr_url": "https://github.com/o/r/pull/1", "diff": "x"},
    )
    assert response.status_code == 422


def test_no_source_422():
    assert client.post("/api/reviews", json={}).status_code == 422


def test_invalid_url_422():
    response = client.post(
        "/api/reviews", json={"pr_url": "https://github.com/o/r/issues/1"}
    )
    assert response.status_code == 422
    assert response.json()["result_state"] == "failed"


def test_pr_url_success(monkeypatch):
    monkeypatch.setattr(
        github,
        "fetch_pr_metadata",
        lambda ref, **kwargs: PrMetadata(
            base_sha="b", head_sha="h", changed_files=1, title="T"
        ),
    )
    monkeypatch.setattr(
        github, "fetch_pr_diff", lambda ref, **kwargs: MODIFIED_DIFF
    )
    monkeypatch.setattr(
        github,
        "fetch_file_content",
        lambda ref, path, git_ref, **kwargs: "content",
    )
    monkeypatch.setattr(
        analyzer, "analyze", lambda structured, context, **kwargs: []
    )
    response = client.post(
        "/api/reviews", json={"pr_url": "https://github.com/o/r/pull/1"}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["result_state"] == "fetched"
    assert len(body["context"]) == 1
    assert body["context"][0]["available"] is True


def test_pr_not_found_404(monkeypatch):
    def raise_error(ref, **kwargs):
        raise github.GitHubFetchError(ErrorKind.pr_not_found, "PR 或仓库不存在")

    monkeypatch.setattr(github, "fetch_pr_metadata", raise_error)
    response = client.post(
        "/api/reviews", json={"pr_url": "https://github.com/o/r/pull/1"}
    )
    assert response.status_code == 404
    assert response.json()["result_state"] == "failed"


def test_health_and_webhook_regression(monkeypatch):
    monkeypatch.setattr(settings, "github_webhook_secret", "")
    assert client.get("/health").status_code == 200
    resp = client.post("/api/webhook/github", content=b"{}")
    assert resp.status_code == 503