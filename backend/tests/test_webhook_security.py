import hashlib
import hmac

from app.core.webhook_security import verify_signature


def _sign(body: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(
        secret.encode(), body, hashlib.sha256
    ).hexdigest()


def test_correct_signature_passes():
    body = b'{"a":1}'
    assert verify_signature(body, _sign(body, "s"), "s") is True


def test_wrong_signature_rejected():
    body = b'{"a":1}'
    assert verify_signature(body, _sign(body, "other"), "s") is False


def test_missing_header_rejected():
    assert verify_signature(b"x", None, "s") is False
    assert verify_signature(b"x", "", "s") is False


def test_bad_prefix_rejected():
    assert verify_signature(b"x", "md5=abc", "s") is False


def test_bad_hex_length_rejected():
    assert verify_signature(b"x", "sha256=abcd", "s") is False


def test_raw_bytes_deterministic():
    body = b'{"a": 1}'
    header = _sign(body, "s")
    assert verify_signature(body, header, "s") is True
    # 改变空白后的字节不应匹配原始签名（证明基于原始字节）
    assert verify_signature(b'{"a":1}', header, "s") is False