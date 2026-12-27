from datetime import datetime, timezone
from trading_commander.schemas import (
    ConsensusResult,
    Direction,
    MarketSnapshot,
    ModelAssessment,
)


def evaluate_consensus(
    snapshot: MarketSnapshot,
    chatgpt: ModelAssessment,
    claude: ModelAssessment,
    *,
    now: datetime | None = None,
    max_age_seconds: int = 15,
    future_tolerance_seconds: int = 2,
) -> ConsensusResult:
    """Return a conservative decision; any failed gate results in NO TRADE."""
    current_time = now or datetime.now(timezone.utc)
    if current_time.tzinfo is None or current_time.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    current_time = current_time.astimezone(timezone.utc)
    observed_at = snapshot.observed_at.astimezone(timezone.utc)
    age = (current_time - observed_at).total_seconds()

    reason = "Both independent assessments agree and all data gates passed."
    decision = chatgpt.direction

    if not snapshot.verified:
        decision, reason = Direction.NO_TRADE, "Market snapshot is not verified."
    elif snapshot.is_otc:
        decision, reason = Direction.NO_TRADE, "OTC instruments are disabled in V1."
    elif age > max_age_seconds:
        decision, reason = Direction.NO_TRADE, "Market snapshot is stale."
    elif age < -future_tolerance_seconds:
        decision, reason = Direction.NO_TRADE, "Market snapshot timestamp is in the future."
    elif chatgpt.snapshot_id != snapshot.snapshot_id or claude.snapshot_id != snapshot.snapshot_id:
        decision, reason = Direction.NO_TRADE, "Assessment snapshot ID does not match the market snapshot."
    elif chatgpt.direction == Direction.NO_TRADE or claude.direction == Direction.NO_TRADE:
        decision, reason = Direction.NO_TRADE, "At least one model abstained."
    elif chatgpt.direction != claude.direction:
        decision, reason = Direction.NO_TRADE, "ChatGPT and Claude disagree."
    elif chatgpt.direction not in (Direction.CALL, Direction.PUT):
        decision, reason = Direction.NO_TRADE, "Unsupported assessment direction."

    return ConsensusResult(
        decision=decision,
        reason=reason,
        snapshot_id=snapshot.snapshot_id,
        chatgpt_direction=chatgpt.direction,
        claude_direction=claude.direction,
    )
