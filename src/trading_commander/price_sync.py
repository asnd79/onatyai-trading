"""Tolerance-aware comparison of OHLC quotes from independent venues.

This module does not transform prices or infer broker fills. Callers must supply
quotes captured from authorized sources and an explicit canonical instrument ID.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import math
from typing import Mapping


_PRICE_FIELDS = ("open", "high", "low", "close")


class PriceSyncError(ValueError):
    """Raised when quote inputs are malformed or not comparable."""


def _canonical_instrument(value: str) -> str:
    """Normalize harmless formatting/provider-prefix differences only."""
    normalized = value.strip().casefold()
    if normalized.startswith("po."):
        normalized = normalized[3:]
    return normalized


@dataclass(frozen=True)
class OHLCQuote:
    instrument: str
    venue: str
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float

    def validated(self) -> "OHLCQuote":
        if not self.instrument.strip() or not self.venue.strip():
            raise PriceSyncError("instrument and venue are required")
        if self.timestamp.tzinfo is None or self.timestamp.utcoffset() is None:
            raise PriceSyncError("timestamp must be timezone-aware")
        values = {name: float(getattr(self, name)) for name in _PRICE_FIELDS}
        if not all(math.isfinite(value) and value > 0 for value in values.values()):
            raise PriceSyncError("OHLC prices must be finite and positive")
        if values["high"] < max(values["open"], values["close"], values["low"]):
            raise PriceSyncError("high is inconsistent with OHLC")
        if values["low"] > min(values["open"], values["close"], values["high"]):
            raise PriceSyncError("low is inconsistent with OHLC")
        return self


@dataclass(frozen=True)
class PriceSyncResult:
    comparable: bool
    synchronized: bool
    eligible_for_signal: bool
    reason: str
    timestamp_delta_ms: float | None
    price_differences: Mapping[str, float]
    max_absolute_difference: float | None
    within_soft_tolerance: bool = False
    confidence_penalty: float = 0.0


def compare_ohlc(
    source: OHLCQuote,
    broker: OHLCQuote,
    *,
    max_price_difference: float,
    max_timestamp_difference_ms: float = 10_000.0,
    warning_price_difference: float | None = None,
    warning_timestamp_difference_ms: float = 3_000.0,
) -> PriceSyncResult:
    """Compare quotes with warning and hard-stop bands.

    Differences inside the warning band are fully eligible. Differences above a
    warning band but still inside the hard limit remain eligible with a modest
    confidence penalty. Only hard-limit breaches block eligibility.

    Price thresholds are expressed in the instrument's quote-price units and
    must be calibrated by the caller for that instrument/feed. The default
    timestamp hard limit is 10 seconds, with a 3-second warning band.
    """
    source.validated()
    broker.validated()
    if not math.isfinite(max_price_difference) or max_price_difference < 0:
        raise PriceSyncError("max_price_difference must be finite and non-negative")
    if not math.isfinite(max_timestamp_difference_ms) or max_timestamp_difference_ms < 0:
        raise PriceSyncError("max_timestamp_difference_ms must be finite and non-negative")
    if warning_price_difference is None:
        warning_price_difference = max_price_difference * 0.5
    if (
        not math.isfinite(warning_price_difference)
        or warning_price_difference < 0
        or warning_price_difference > max_price_difference
    ):
        raise PriceSyncError("warning_price_difference must be between zero and the hard price limit")
    if (
        not math.isfinite(warning_timestamp_difference_ms)
        or warning_timestamp_difference_ms < 0
        or warning_timestamp_difference_ms > max_timestamp_difference_ms
    ):
        raise PriceSyncError("warning timestamp tolerance must be between zero and the hard time limit")

    if _canonical_instrument(source.instrument) != _canonical_instrument(broker.instrument):
        return PriceSyncResult(False, False, False, "instrument_mismatch", None, {}, None)

    source_time = source.timestamp.astimezone(timezone.utc)
    broker_time = broker.timestamp.astimezone(timezone.utc)
    timestamp_delta_ms = abs((source_time - broker_time).total_seconds() * 1000)
    if timestamp_delta_ms > max_timestamp_difference_ms:
        return PriceSyncResult(
            True, False, False, "candle_timestamp_mismatch",
            timestamp_delta_ms, {}, None,
        )

    differences = {
        field: abs(float(getattr(source, field)) - float(getattr(broker, field)))
        for field in _PRICE_FIELDS
    }
    maximum = max(differences.values())
    if maximum > max_price_difference:
        return PriceSyncResult(
            True, False, False, "price_divergence",
            timestamp_delta_ms, differences, maximum,
        )

    price_warning = maximum > warning_price_difference
    time_warning = timestamp_delta_ms > warning_timestamp_difference_ms
    penalty = 0.25 if price_warning and time_warning else (
        0.15 if price_warning or time_warning else 0.0
    )
    soft = penalty == 0.0
    return PriceSyncResult(
        True,
        True,
        True,
        "within_tolerance" if soft else "within_extended_tolerance",
        timestamp_delta_ms,
        differences,
        maximum,
        soft,
        penalty,
    )
