"""Conservative daily request guard for automatic OTC paper trading.

OTCFeed's documented free allowance is up to 50 candle requests per UTC day.
Keep an app-level ceiling of 40 to leave headroom for manual diagnostics,
the optional scanner, provider accounting differences, and quota-only failover.
This is a local guard, not an increase to or bypass of the provider's limits.
"""

PAPER_DAILY_REQUEST_BUDGET = 40
MIN_REQUESTS_PER_CYCLE = 2  # Primary request plus one possible quota-only failover.


def has_auto_request_reserve(requests_used: int) -> bool:
    """Return whether another AUTO cycle can safely start within the daily cap."""
    try:
        used = int(requests_used)
    except (TypeError, ValueError, OverflowError):
        return False
    return used >= 0 and (PAPER_DAILY_REQUEST_BUDGET - used) >= MIN_REQUESTS_PER_CYCLE
