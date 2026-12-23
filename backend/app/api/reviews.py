"""审查入口：手动路径（pr_url 或 diff）经编排返回结构化审查结果。"""
from fastapi import APIRouter

from app.core.pipeline import run_review
from app.schemas import ReviewRequest, StructuredChangeResult

router = APIRouter(prefix="/api", tags=["reviews"])


@router.post("/reviews")
def create_review(payload: ReviewRequest) -> StructuredChangeResult:
    """依据 pr_url 或 diff 产出结构化改动；失败由全局异常处理器映射。"""
    return run_review(payload)