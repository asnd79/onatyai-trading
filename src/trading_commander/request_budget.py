"""Conservative daily request guard for automatic OTC paper trading."""

PAPER_DAILY_REQUEST_BUDGET = 15
MIN_REQUESTS_PER_CYCLE = 2  # Primary request plus one possible quota-only failover.


def has_auto_request_reserve(requests_used: int) -> bool:
    """Return whether another AUTO cycle can safely start within the daily cap."""
    try:
        used = int(requests_used)
    except (TypeError, ValueError, OverflowError):
        return False
    return used >= 0 and (PAPER_DAILY_REQUEST_BUDGET - used) >= MIN_REQUESTS_PER_CYCLE
