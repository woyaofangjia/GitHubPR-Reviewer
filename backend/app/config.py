"""集中读取运行期环境变量；必需项缺失时告警但允许以占位模式启动。"""
import logging
import os

logger = logging.getLogger(__name__)

# 缺失即告警的必需接入变量
REQUIRED_KEYS = ("llm_base_url", "llm_api_key", "llm_model")


class Settings:
    """类型化配置对象，所有配置经环境变量注入，代码不硬编码。"""

    def __init__(self) -> None:
        self.llm_base_url = os.getenv("LLM_BASE_URL", "")
        self.llm_api_key = os.getenv("LLM_API_KEY", "")
        self.llm_model = os.getenv("LLM_MODEL", "")
        self.llm_timeout = float(os.getenv("LLM_TIMEOUT", "90"))
        self.github_token = os.getenv("GITHUB_TOKEN", "")
        self.github_webhook_secret = os.getenv("GITHUB_WEBHOOK_SECRET", "")
        self.github_api_base_url = os.getenv(
            "GITHUB_API_BASE_URL", "https://api.github.com"
        )
        self.github_connect_timeout = float(os.getenv("GITHUB_CONNECT_TIMEOUT", "5"))
        self.github_read_timeout = float(os.getenv("GITHUB_READ_TIMEOUT", "15"))
        self.max_context_files = int(os.getenv("MAX_CONTEXT_FILES", "50"))
        self.context_enhance_enabled = (
            os.getenv("CONTEXT_ENHANCE_ENABLED", "true").lower() != "false"
        )
        self.context_max_chars = int(os.getenv("CONTEXT_MAX_CHARS", "8000"))
        self.context_max_functions = int(os.getenv("CONTEXT_MAX_FUNCTIONS", "10"))
        self.llm_max_retries = int(os.getenv("LLM_MAX_RETRIES", "2"))
        self.retry_base_delay_seconds = float(
            os.getenv("RETRY_BASE_DELAY_SECONDS", "1.0")
        )
        self.retry_max_delay_seconds = float(
            os.getenv("RETRY_MAX_DELAY_SECONDS", "8.0")
        )
        self.llm_total_timeout = float(os.getenv("LLM_TOTAL_TIMEOUT", "180"))
        self.review_total_timeout = float(os.getenv("REVIEW_TOTAL_TIMEOUT", "240"))
        self.max_llm_calls_per_review = int(
            os.getenv("MAX_LLM_CALLS_PER_REVIEW", "10")
        )
        self.max_diff_lines = int(os.getenv("MAX_DIFF_LINES", "3000"))
        self.max_diff_bytes = int(os.getenv("MAX_DIFF_BYTES", "524288"))
        self.max_segment_lines = int(os.getenv("MAX_SEGMENT_LINES", "600"))
        self.max_diff_segments = int(os.getenv("MAX_DIFF_SEGMENTS", "8"))
        self.max_prompt_tokens = int(os.getenv("MAX_PROMPT_TOKENS", "24000"))
        self.max_output_tokens = int(os.getenv("MAX_OUTPUT_TOKENS", "4096"))
        self.max_total_tokens_per_review = int(
            os.getenv("MAX_TOTAL_TOKENS_PER_REVIEW", "200000")
        )
        self.cost_control_enabled = (
            os.getenv("COST_CONTROL_ENABLED", "true").lower() != "false"
        )
        self.webhook_idempotency_ttl_seconds = float(
            os.getenv("WEBHOOK_IDEMPOTENCY_TTL_SECONDS", "600")
        )
        self.idempotency_max_entries = int(
            os.getenv("IDEMPOTENCY_MAX_ENTRIES", "2048")
        )
        self.github_max_retries = int(os.getenv("GITHUB_MAX_RETRIES", "2"))
        self.backend_port = int(os.getenv("BACKEND_PORT", "8000"))
        self.frontend_port = int(os.getenv("FRONTEND_PORT", "5173"))

    def warn_missing(self) -> None:
        """仅报告缺失键名，绝不打印密钥明文。"""
        missing = [key for key in REQUIRED_KEYS if not getattr(self, key)]
        if missing:
            logger.warning(
                "缺失环境变量: %s；以占位模式启动，不调用外部服务",
                ", ".join(missing),
            )


settings = Settings()