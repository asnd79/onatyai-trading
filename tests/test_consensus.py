from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from trading_commander.consensus import evaluate_consensus
from trading_commander.schemas import Direction, MarketSnapshot, ModelAssessment

NOW = datetime(2026, 12, 27, 10, 0, tzinfo=timezone.utc)


def make_snapshot(**overrides):
    data = {
        "snapshot_id": "snap-001", "symbol": "EURUSD", "asset_class": "forex",
        "price": 1.175, "source": "manual-demo",
        "observed_at": NOW - timedelta(seconds=3), "verified": True, "is_otc": False,
    }
    data.update(overrides)
    return MarketSnapshot(**data)


def make_assessment(direction=Direction.CALL, snapshot_id="snap-001"):
    return ModelAssessment(
        snapshot_id=snapshot_id, direction=direction,
        rationale="Test rationale", confidence=0.65,
    )


def test_matching_assessments_allow_direction():
    result = evaluate_consensus(
        make_snapshot(), make_assessment(), make_assessment(), now=NOW
    )
    assert result.decision == Direction.CALL


def test_disagreement_returns_no_trade():
    result = evaluate_consensus(
        make_snapshot(), make_assessment(Direction.CALL),
        make_assessment(Direction.PUT), now=NOW
    )
    assert result.decision == Direction.NO_TRADE


@pytest.mark.parametrize(
    ("snapshot", "reason"),
    [
        (make_snapshot(verified=False), "not verified"),
        (make_snapshot(is_otc=True), "OTC"),
        (make_snapshot(observed_at=NOW - timedelta(seconds=30)), "stale"),
        (make_snapshot(observed_at=NOW + timedelta(seconds=10)), "future"),
    ],
)
def test_quality_gates_return_no_trade(snapshot, reason):
    result = evaluate_consensus(
        snapshot, make_assessment(), make_assessment(), now=NOW
    )
    assert result.decision == Direction.NO_TRADE
    assert reason.lower() in result.reason.lower()


def test_mismatched_snapshot_id_returns_no_trade():
    result = evaluate_consensus(
        make_snapshot(), make_assessment(),
        make_assessment(snapshot_id="different"), now=NOW
    )
    assert result.decision == Direction.NO_TRADE
    assert "ID" in result.reason


def test_model_abstention_returns_no_trade():
    result = evaluate_consensus(
        make_snapshot(), make_assessment(),
        make_assessment(Direction.NO_TRADE), now=NOW
    )
    assert result.decision == Direction.NO_TRADE


def test_timezone_naive_snapshot_is_rejected():
    with pytest.raises(ValidationError):
        make_snapshot(observed_at=datetime(2026, 12, 27, 10, 0))
