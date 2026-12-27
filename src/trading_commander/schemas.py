from datetime import datetime, timezone
from enum import Enum
from pydantic import BaseModel, Field, field_validator


class Direction(str, Enum):
    CALL = "CALL"
    PUT = "PUT"
    NO_TRADE = "NO TRADE"


class MarketSnapshot(BaseModel):
    snapshot_id: str = Field(min_length=1)
    symbol: str = Field(min_length=1)
    asset_class: str = Field(min_length=1)
    price: float = Field(gt=0)
    source: str = Field(min_length=1)
    observed_at: datetime
    verified: bool
    is_otc: bool = False

    @field_validator("observed_at")
    @classmethod
    def timestamp_must_be_timezone_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("observed_at must include a timezone")
        return value.astimezone(timezone.utc)


class ModelAssessment(BaseModel):
    snapshot_id: str = Field(min_length=1)
    direction: Direction
    rationale: str = Field(min_length=1)
    confidence: float = Field(ge=0, le=1)


class ConsensusResult(BaseModel):
    decision: Direction
    reason: str
    snapshot_id: str
    chatgpt_direction: Direction
    claude_direction: Direction
