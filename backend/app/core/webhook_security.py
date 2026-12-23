"""Webhook 签名校验（纯函数、无网络、无副作用）。

以原始请求体字节重算 HMAC-SHA256，并与 `X-Hub-Signature-256` 做常量时间比较。
"""
import hashlib
import hmac

# 单个 Webhook 请求体大小上限：1 MB
MAX_BODY_BYTES = 1024 * 1024
_PREFIX = "sha256="
_HEX_LENGTH = 64


def verify_signature(
    raw_body: bytes, signature_header: str | None, secret: str
) -> bool:
    """校验签名：缺失/非 sha256=<hex>/不匹配一律返回 False，不抛异常。"""
    if not signature_header or not signature_header.startswith(_PREFIX):
        return False
    provided = signature_header[len(_PREFIX) :].strip()
    if len(provided) != _HEX_LENGTH:
        return False
    expected = hmac.new(
        secret.encode("utf-8"), raw_body, hashlib.sha256
    ).hexdigest()
    # 常量时间比较，避免时间侧信道
    return hmac.compare_digest(expected, provided)