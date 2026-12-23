import pytest
from pydantic import ValidationError

from app.schemas import ReviewRequest
from app.services import github


def test_review_request_diff_only():
    assert ReviewRequest(diff="x").diff == "x"


def test_review_request_url_only():
    request = ReviewRequest(pr_url="https://github.com/o/r/pull/1")
    assert request.pr_url == "https://github.com/o/r/pull/1"


def test_review_request_both_invalid():
    with pytest.raises(ValidationError):
        ReviewRequest(pr_url="https://github.com/o/r/pull/1", diff="x")


def test_review_request_none_invalid():
    with pytest.raises(ValidationError):
        ReviewRequest()


def test_parse_pr_reference_ok():
    ref = github.parse_pr_reference("https://github.com/o/r/pull/12")
    assert (ref.owner, ref.repo, ref.pull_number) == ("o", "r", 12)


@pytest.mark.parametrize(
    "url",
    [
        "https://gitlab.com/o/r/pull/1",
        "https://github.com/o/r/issues/1",
        "https://github.com/o/r/pull/abc",
        "https://github.com/o/r/pull/0",
        "https://github.com/o/r",
    ],
)
def test_parse_pr_reference_invalid(url):
    with pytest.raises(github.GitHubFetchError) as exc:
        github.parse_pr_reference(url)
    assert exc.value.kind.value == "invalid_input"


def test_invalid_url_no_network(monkeypatch):
    def boom(*_args, **_kwargs):
        raise AssertionError("不应发起网络请求")

    monkeypatch.setattr(github, "_request", boom)
    with pytest.raises(github.GitHubFetchError):
        github.parse_pr_reference("https://github.com/o/r/issues/1")