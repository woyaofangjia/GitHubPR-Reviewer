"""FastAPI 应用入口：注册路由、配置 CORS、业务异常映射与启动期校验。"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import reviews, webhook
from app.config import settings
from app.core.diff_parser import DiffParseError
from app.core.webhook import WebhookError
from app.schemas import (
    ErrorKind,
    ResultState,
    ResultStatus,
    StructuredChangeResult,
)
from app.services.github import GitHubFetchError

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ErrorKind → HTTP 状态映射（spec 2.1.3 映射表）
_ERROR_HTTP_STATUS = {
    ErrorKind.invalid_input: 422,
    ErrorKind.parse_error: 422,
    ErrorKind.pr_not_found: 404,
    ErrorKind.unauthorized: 401,
    ErrorKind.forbidden: 403,
    ErrorKind.rate_limited: 429,
    ErrorKind.timeout: 504,
    ErrorKind.network: 502,
    ErrorKind.upstream_error: 502,
    ErrorKind.invalid_signature: 401,
    ErrorKind.webhook_not_configured: 503,
    ErrorKind.payload_too_large: 413,
    ErrorKind.payload_invalid: 422,
}


def _failed_body(message: str) -> dict:
    """构造 result_state=failed 的结构化失败体，不含敏感信息。"""
    return StructuredChangeResult(
        findings=[],
        status=ResultStatus.failed,
        structured_diff=None,
        context=[],
        result_state=ResultState.failed,
        error=message,
    ).model_dump(mode="json")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # 缺失必需变量时告警，但仍以占位模式启动
    settings.warn_missing()
    logger.info("成本控制开关 cost_control_enabled=%s", settings.cost_control_enabled)
    yield


app = FastAPI(
    title="GitHub PR Review Agent",
    version="1.0.0",
    description=(
        "GitHub PR 自动审查：手动 diff/PR URL 与 Webhook 实时触发，"
        "输出结构化 Findings。"
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(GitHubFetchError)
async def _handle_github_error(
    _request: Request, exc: GitHubFetchError
) -> JSONResponse:
    status_code = _ERROR_HTTP_STATUS.get(exc.kind, 502)
    return JSONResponse(status_code=status_code, content=_failed_body(exc.message))


@app.exception_handler(DiffParseError)
async def _handle_diff_parse_error(
    _request: Request, exc: DiffParseError
) -> JSONResponse:
    return JSONResponse(status_code=422, content=_failed_body(exc.message))


@app.exception_handler(WebhookError)
async def _handle_webhook_error(
    _request: Request, exc: WebhookError
) -> JSONResponse:
    # Webhook 拒绝体为简单 {detail}，不回显摘要、密钥、token
    status_code = _ERROR_HTTP_STATUS.get(exc.kind, 500)
    return JSONResponse(status_code=status_code, content={"detail": exc.message})


@app.get("/health", tags=["health"])
def health() -> dict[str, str]:
    """健康检查：1 秒内返回就绪标识，供编排探针与人工判断。"""
    return {"status": "ok"}


# 依赖方向：api 层在此装配；api → core → services
app.include_router(reviews.router)
app.include_router(webhook.router)