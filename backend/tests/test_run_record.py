import logging

from app.core.run_record import ReviewRunRecord, emit

_FIELDS = (
    "source",
    "delivery_id",
    "pr_ref",
    "llm_calls",
    "retries",
    "segments",
    "tokens_estimated",
    "truncated",
    "degraded",
    "duration_ms",
    "status",
    "result_state",
    "error_kind",
    "cost_control_enabled",
)


def _record() -> ReviewRunRecord:
    return ReviewRunRecord(
        source="reviews",
        delivery_id="",
        pr_ref="o/r#1",
        llm_calls=1,
        retries=0,
        segments=1,
        tokens_estimated=10,
        truncated=False,
        degraded=False,
        duration_ms=5,
        status="has_findings",
        result_state="fetched",
        error_kind="",
        cost_control_enabled=True,
    )


def test_fields_present():
    record = _record()
    for name in _FIELDS:
        assert hasattr(record, name)


def test_emit_single_line(caplog):
    with caplog.at_level(logging.INFO):
        emit(_record())
    joined = "\n".join(r.getMessage() for r in caplog.records)
    assert "review_run" in joined
    assert "source=reviews" in joined
    assert "cost_control_enabled=True" in joined


def test_emit_never_raises():
    class Broken:
        pass

    emit(Broken())  # 缺字段也不外抛