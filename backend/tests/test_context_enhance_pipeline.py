from app.core import pipeline
from app.schemas import PrMetadata, ReviewRequest
from app.services import analyzer, github

MODIFIED_DIFF = (
    "diff --git a/app.py b/app.py\n"
    "--- a/app.py\n"
    "+++ b/app.py\n"
    "@@ -1,2 +1,2 @@\n"
    " def app():\n"
    "-    pass\n"
    "+    return 1\n"
)

SOURCE = "def app():\n    return 1\n"


def test_pr_url_path_enriches_context(monkeypatch):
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
        lambda ref, path, git_ref, **kwargs: SOURCE,
    )
    captured = {}

    def fake_enrich(structured, context):
        captured["count"] = len(context)
        return context

    monkeypatch.setattr(pipeline, "enrich_context", fake_enrich)
    monkeypatch.setattr(
        analyzer, "analyze", lambda structured, context, **kwargs: []
    )
    result = pipeline.run_review(
        ReviewRequest(pr_url="https://github.com/o/r/pull/1")
    )
    assert captured["count"] == 1
    assert result.result_state.value == "fetched"


def test_diff_path_skips_enrich(monkeypatch):
    def boom(structured, context):
        raise AssertionError("diff 路径不应调用 enrich_context")

    monkeypatch.setattr(pipeline, "enrich_context", boom)
    monkeypatch.setattr(
        analyzer, "analyze", lambda structured, context, **kwargs: []
    )
    result = pipeline.run_review(ReviewRequest(diff=MODIFIED_DIFF))
    assert result.result_state.value == "fetched"