"""GitHub REST 接入：PR 引用解析、PR 元信息/diff/文件原文拉取、评论写入与错误分类。

依赖方向：services 仅依赖 schemas 与 config，不反向依赖 core。
"""
import base64
import logging
import re
from urllib.parse import urlparse

import httpx

from app.config import settings
from app.schemas import ErrorKind, PrMetadata, PRReference
from app.services.retry import CallCounter, RetrySpec

logger = logging.getLogger(__name__)

API_VERSION = "2022-11-28"
# 标准 PR URL 路径：/{owner}/{repo}/pull/{number}
_PR_PATH_RE = re.compile(r"^/([^/]+)/([^/]+)/pull/(\d+)/?$")


class GitHubFetchError(Exception):
    """GitHub 拉取/输入错误，携带可分类的 ErrorKind。"""

    def __init__(self, kind: ErrorKind, message: str) -> None:
        super().__init__(message)
        self.kind = kind
        self.message = message


def parse_pr_reference(pr_url: str) -> PRReference:
    """解析标准 PR URL 为 owner/repo/pull_number，畸形输入抛 invalid_input。"""
    parsed = urlparse(pr_url)
    if parsed.hostname != "github.com":
        raise GitHubFetchError(ErrorKind.invalid_input, "仅支持 github.com 的 PR URL")
    match = _PR_PATH_RE.match(parsed.path)
    if not match:
        raise GitHubFetchError(
            ErrorKind.invalid_input,
            "PR URL 形态非法：需 /{owner}/{repo}/pull/{number}",
        )
    owner, repo, number = match.group(1), match.group(2), int(match.group(3))
    if number <= 0:
        raise GitHubFetchError(ErrorKind.invalid_input, "PR 编号须为正整数")
    return PRReference(owner=owner, repo=repo, pull_number=number)


def _build_client(transport: httpx.BaseTransport | None = None) -> httpx.Client:
    """构建统一 HTTP 客户端：HTTPS 校验、API 版本头、可选 token、分离超时。"""
    base_url = settings.github_api_base_url
    if not base_url.startswith("https://"):
        raise GitHubFetchError(
            ErrorKind.invalid_input, "GitHub API base_url 必须使用 https"
        )
    headers = {"X-GitHub-Api-Version": API_VERSION}
    if settings.github_token:
        headers["Authorization"] = f"Bearer {settings.github_token}"
    timeout = httpx.Timeout(
        settings.github_read_timeout,
        connect=settings.github_connect_timeout,
    )
    return httpx.Client(
        base_url=base_url, headers=headers, timeout=timeout, transport=transport
    )


def _map_status_error(response: httpx.Response) -> GitHubFetchError:
    code = response.status_code
    if code == 404:
        return GitHubFetchError(ErrorKind.pr_not_found, "PR 或仓库不存在")
    if code == 401:
        return GitHubFetchError(ErrorKind.unauthorized, "鉴权失败")
    if code == 429:
        return GitHubFetchError(ErrorKind.rate_limited, "请求过于频繁或配额受限")
    if code == 403:
        if response.headers.get("X-RateLimit-Remaining") == "0":
            return GitHubFetchError(ErrorKind.rate_limited, "请求过于频繁或配额受限")
        return GitHubFetchError(ErrorKind.forbidden, "无访问权限")
    if code >= 500:
        return GitHubFetchError(ErrorKind.upstream_error, "GitHub 上游错误")
    return GitHubFetchError(ErrorKind.upstream_error, f"GitHub 返回 {code}")


def _request(
    client: httpx.Client,
    path: str,
    *,
    accept: str | None = None,
    params: dict[str, str] | None = None,
    retry: "RetrySpec | None" = None,
    counter: "CallCounter | None" = None,
) -> httpx.Response:
    headers = {"Accept": accept} if accept else {}
    attempt = 0
    while True:
        if counter is not None and not counter.try_spend():
            raise GitHubFetchError(ErrorKind.rate_limited, "已达单请求读取上限")
        try:
            response = client.get(path, headers=headers, params=params)
        except httpx.TimeoutException:
            error = GitHubFetchError(ErrorKind.timeout, "GitHub 请求超时")
            retryable = True
        except httpx.HTTPError:
            error = GitHubFetchError(ErrorKind.network, "GitHub 网络不可达")
            retryable = True
        else:
            if response.status_code == 200:
                return response
            error = _map_status_error(response)
            retryable = response.status_code == 429 or response.status_code >= 500
        if (
            retryable
            and retry is not None
            and retry.allow_retry(attempt)
        ):
            attempt += 1
            retry.sleep(retry.delay(attempt))
            continue
        raise error


def fetch_pr_metadata(
    ref: PRReference,
    client: httpx.Client | None = None,
    *,
    retry: "RetrySpec | None" = None,
    counter: "CallCounter | None" = None,
) -> PrMetadata:
    """拉取 PR 元信息（base/head sha、改动文件数、标题）。"""
    owns_client = client is None
    client = client or _build_client()
    try:
        response = _request(
            client,
            f"/repos/{ref.owner}/{ref.repo}/pulls/{ref.pull_number}",
            accept="application/vnd.github+json",
            retry=retry,
            counter=counter,
        )
        data = response.json()
        return PrMetadata(
            base_sha=data["base"]["sha"],
            head_sha=data["head"]["sha"],
            changed_files=int(data.get("changed_files", 0)),
            title=data.get("title", ""),
        )
    except GitHubFetchError as exc:
        logger.warning(
            "拉取 PR 元信息失败 %s/%s#%s kind=%s",
            ref.owner,
            ref.repo,
            ref.pull_number,
            exc.kind.value,
        )
        raise
    finally:
        if owns_client:
            client.close()


def fetch_pr_diff(
    ref: PRReference,
    client: httpx.Client | None = None,
    *,
    retry: "RetrySpec | None" = None,
    counter: "CallCounter | None" = None,
) -> str:
    """拉取 PR 的 unified diff 文本；PR 无改动时返回空串（非异常）。"""
    owns_client = client is None
    client = client or _build_client()
    try:
        response = _request(
            client,
            f"/repos/{ref.owner}/{ref.repo}/pulls/{ref.pull_number}",
            accept="application/vnd.github.v3.diff",
            retry=retry,
            counter=counter,
        )
        return response.text
    except GitHubFetchError as exc:
        logger.warning(
            "拉取 PR diff 失败 %s/%s#%s kind=%s",
            ref.owner,
            ref.repo,
            ref.pull_number,
            exc.kind.value,
        )
        raise
    finally:
        if owns_client:
            client.close()


def fetch_file_content(
    ref: PRReference,
    path: str,
    git_ref: str,
    client: httpx.Client | None = None,
    *,
    retry: "RetrySpec | None" = None,
    counter: "CallCounter | None" = None,
) -> str | None:
    """拉取单文件在指定基线的原文；二进制/超大/取数失败返回 None。

    限流（rate_limited）向上抛出，供编排停止后续批量取数。
    """
    owns_client = client is None
    client = client or _build_client()
    try:
        response = _request(
            client,
            f"/repos/{ref.owner}/{ref.repo}/contents/{path}",
            accept="application/vnd.github+json",
            params={"ref": git_ref},
            retry=retry,
            counter=counter,
        )
        data = response.json()
        if data.get("encoding") != "base64" or not data.get("content"):
            return None
        try:
            return base64.b64decode(data["content"]).decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            return None
    except GitHubFetchError as exc:
        if exc.kind == ErrorKind.rate_limited:
            raise
        logger.warning(
            "拉取文件内容失败 %s kind=%s", path, exc.kind.value
        )
        return None
    finally:
        if owns_client:
            client.close()

def _post(
    client: httpx.Client, path: str, payload: dict
) -> httpx.Response:
    try:
        response = client.post(path, json=payload)
    except httpx.TimeoutException as exc:
        raise GitHubFetchError(ErrorKind.timeout, "GitHub 请求超时") from exc
    except httpx.HTTPError as exc:
        raise GitHubFetchError(ErrorKind.network, "GitHub 网络不可达") from exc
    if response.status_code in (200, 201):
        return response
    raise _map_status_error(response)


def create_review_comment(
    ref: PRReference, body: str, client: httpx.Client | None = None
) -> None:
    """向 PR 会话区创建一条评论；失败抛 GitHubFetchError，不重试。"""
    owns_client = client is None
    client = client or _build_client()
    try:
        _post(
            client,
            f"/repos/{ref.owner}/{ref.repo}/issues/{ref.pull_number}/comments",
            {"body": body},
        )
    except GitHubFetchError as exc:
        logger.warning(
            "创建 PR 评论失败 %s/%s#%s kind=%s",
            ref.owner,
            ref.repo,
            ref.pull_number,
            exc.kind.value,
        )
        raise
    finally:
        if owns_client:
            client.close()