from datetime import datetime, timedelta, timezone

import pytest

from trading_commander.price_sync import OHLCQuote, PriceSyncError, compare_ohlc


T0 = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)


def quote(venue="otcfeed", **changes):
    values = dict(
        instrument="po.EURUSD_otc",
        venue=venue,
        timestamp=T0,
        open=1.1000,
        high=1.1010,
        low=1.0990,
        close=1.1005,
    )
    values.update(changes)
    return OHLCQuote(**values)


def test_matching_same_instrument_and_candle_is_eligible():
    result = compare_ohlc(
        quote(), quote("pocket_option", open=1.1001, high=1.1011,
                       low=1.0991, close=1.1006),
        max_price_difference=0.0002,
    )
    assert result.comparable is True
    assert result.synchronized is True
    assert result.eligible_for_signal is True
    assert result.reason == "within_tolerance"
    assert result.confidence_penalty == 0


def test_harmless_broker_prefix_difference_is_normalized():
    result = compare_ohlc(
        quote(), quote("pocket_option", instrument="EURUSD_otc"),
        max_price_difference=0.0002,
    )
    assert result.comparable is True
    assert result.eligible_for_signal is True


def test_true_instrument_mismatch_remains_blocked():
    result = compare_ohlc(
        quote(), quote("pocket_option", instrument="po.GBPUSD_otc"),
        max_price_difference=1,
    )
    assert result.comparable is False
    assert result.eligible_for_signal is False
    assert result.reason == "instrument_mismatch"


def test_moderate_timestamp_difference_warns_but_does_not_block():
    result = compare_ohlc(
        quote(), quote("pocket_option", timestamp=T0 + timedelta(seconds=5)),
        max_price_difference=0.0002,
    )
    assert result.eligible_for_signal is True
    assert result.reason == "within_extended_tolerance"
    assert result.confidence_penalty == pytest.approx(0.15)
    assert result.within_soft_tolerance is False


def test_timestamp_difference_beyond_hard_limit_is_blocked():
    result = compare_ohlc(
        quote(), quote("pocket_option", timestamp=T0 + timedelta(seconds=11)),
        max_price_difference=0.0002,
    )
    assert result.comparable is True
    assert result.eligible_for_signal is False
    assert result.reason == "candle_timestamp_mismatch"


def test_moderate_price_difference_warns_but_does_not_block():
    result = compare_ohlc(
        quote(), quote("pocket_option", open=1.10015, high=1.10115,
                       low=1.09915, close=1.10065),
        max_price_difference=0.0004,
        warning_price_difference=0.0001,
    )
    assert result.eligible_for_signal is True
    assert result.reason == "within_extended_tolerance"
    assert result.confidence_penalty == pytest.approx(0.15)


def test_price_divergence_beyond_hard_limit_is_blocked():
    result = compare_ohlc(
        quote(), quote("pocket_option", high=1.1020, close=1.1015),
        max_price_difference=0.0002,
    )
    assert result.synchronized is False
    assert result.eligible_for_signal is False
    assert result.reason == "price_divergence"
    assert result.price_differences["close"] == pytest.approx(0.001)


def test_both_warning_bands_apply_larger_penalty_without_blocking():
    result = compare_ohlc(
        quote(), quote("pocket_option", timestamp=T0 + timedelta(seconds=5),
                       open=1.10015, high=1.10115, low=1.09915, close=1.10065),
        max_price_difference=0.0004,
        warning_price_difference=0.0001,
    )
    assert result.eligible_for_signal is True
    assert result.confidence_penalty == pytest.approx(0.25)


def test_naive_timestamp_is_rejected():
    with pytest.raises(PriceSyncError, match="timezone-aware"):
        quote(timestamp=datetime(2026, 12, 29, 12, 0)).validated()


def test_invalid_ohlc_is_rejected():
    with pytest.raises(PriceSyncError, match="high is inconsistent"):
        quote(high=1.0995).validated()


def test_non_finite_price_is_rejected():
    with pytest.raises(PriceSyncError, match="finite and positive"):
        quote(close=float("nan")).validated()


def test_invalid_tolerance_is_rejected():
    with pytest.raises(PriceSyncError, match="non-negative"):
        compare_ohlc(quote(), quote("pocket_option"), max_price_difference=-0.1)


def test_warning_tolerance_cannot_exceed_hard_limit():
    with pytest.raises(PriceSyncError, match="between zero and the hard price limit"):
        compare_ohlc(
            quote(), quote("pocket_option"),
            max_price_difference=0.0002,
            warning_price_difference=0.0003,
        )
