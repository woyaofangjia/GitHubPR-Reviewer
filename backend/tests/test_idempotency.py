from app.core.idempotency import DeliveryRegistry


def test_claim_ttl_and_expiry():
    now = {"t": 0.0}
    registry = DeliveryRegistry(
        ttl_seconds=10.0, capacity=100, clock=lambda: now["t"]
    )
    assert registry.claim("k") is True
    assert registry.claim("k") is False
    now["t"] = 5.0
    assert registry.claim("k") is False
    now["t"] = 11.0
    assert registry.claim("k") is True


def test_capacity_eviction():
    registry = DeliveryRegistry(
        ttl_seconds=100.0, capacity=2, clock=lambda: 0.0
    )
    assert registry.claim("a") is True
    assert registry.claim("b") is True
    assert registry.claim("c") is True
    assert registry.size() == 2
    assert registry.claim("a") is True


def test_reset():
    registry = DeliveryRegistry(
        ttl_seconds=10.0, capacity=10, clock=lambda: 0.0
    )
    registry.claim("k")
    assert registry.size() == 1
    registry.reset()
    assert registry.size() == 0