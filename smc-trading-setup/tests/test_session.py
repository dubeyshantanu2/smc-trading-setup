"""
Tests for src/utils/session.py — IST market hours, no-trade window.
"""

from datetime import datetime, time
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from src.utils.session import (
    IST,
    MARKET_OPEN,
    MARKET_CLOSE,
    NO_TRADE_START,
    NO_TRADE_END,
    is_market_open,
    is_no_trade_window,
    is_opening_volatility,
    is_trading_day,
    filter_market_hours,
    filter_no_trade_window,
)


class TestIsMarketOpen:
    """Market open/close boundary tests."""

    def test_open_during_market_hours(self):
        dt = datetime(2026, 3, 5, 10, 30, tzinfo=IST)  # Thursday 10:30 IST
        assert is_market_open(dt) is True

    def test_closed_before_open(self):
        dt = datetime(2026, 3, 5, 9, 0, tzinfo=IST)  # Before 9:15
        assert is_market_open(dt) is False

    def test_closed_after_close(self):
        dt = datetime(2026, 3, 5, 15, 35, tzinfo=IST)  # After 15:30
        assert is_market_open(dt) is False

    def test_closed_on_weekend(self):
        dt = datetime(2026, 3, 7, 10, 30, tzinfo=IST)  # Saturday
        assert is_market_open(dt) is False

    def test_open_at_exact_open_time(self):
        dt = datetime(2026, 3, 5, 9, 15, tzinfo=IST)
        assert is_market_open(dt) is True

    def test_closed_at_exact_close_time(self):
        dt = datetime(2026, 3, 5, 15, 30, tzinfo=IST)
        assert is_market_open(dt) is False


class TestIsNoTradeWindow:
    """No-trade window (11:30–13:00 IST) tests."""

    def test_inside_no_trade_window(self):
        dt = datetime(2026, 3, 5, 12, 0, tzinfo=IST)
        assert is_no_trade_window(dt) is True

    def test_at_start_of_no_trade(self):
        dt = datetime(2026, 3, 5, 11, 30, tzinfo=IST)
        assert is_no_trade_window(dt) is True

    def test_before_no_trade(self):
        dt = datetime(2026, 3, 5, 11, 29, tzinfo=IST)
        assert is_no_trade_window(dt) is False

    def test_at_end_of_no_trade(self):
        dt = datetime(2026, 3, 5, 13, 0, tzinfo=IST)
        assert is_no_trade_window(dt) is False

    def test_after_no_trade(self):
        dt = datetime(2026, 3, 5, 13, 1, tzinfo=IST)
        assert is_no_trade_window(dt) is False


class TestIsOpeningVolatility:
    """Opening volatility window (9:15–9:30) tests."""

    def test_during_opening_volatility(self):
        dt = datetime(2026, 3, 5, 9, 20, tzinfo=IST)
        assert is_opening_volatility(dt) is True

    def test_after_opening_volatility(self):
        dt = datetime(2026, 3, 5, 9, 35, tzinfo=IST)
        assert is_opening_volatility(dt) is False


class TestIsTradingDay:
    """Trading day (weekday) tests."""

    def test_weekday_is_trading_day(self):
        dt = datetime(2026, 3, 5, tzinfo=IST)  # Thursday
        assert is_trading_day(dt) is True

    def test_saturday_is_not_trading_day(self):
        dt = datetime(2026, 3, 7, tzinfo=IST)  # Saturday
        assert is_trading_day(dt) is False

    def test_sunday_is_not_trading_day(self):
        dt = datetime(2026, 3, 8, tzinfo=IST)  # Sunday
        assert is_trading_day(dt) is False


class TestFilterMarketHours:
    """DataFrame market-hours filtering tests."""

    def test_removes_pre_open_candles(self):
        timestamps = [
            datetime(2026, 3, 5, 9, 0, tzinfo=IST),   # Pre-open — drop
            datetime(2026, 3, 5, 9, 15, tzinfo=IST),  # Market open — keep
            datetime(2026, 3, 5, 10, 0, tzinfo=IST),  # Market hours — keep
        ]
        df = pd.DataFrame({
            "timestamp": timestamps,
            "open": [100, 100, 100],
            "high": [110, 110, 110],
            "low": [90, 90, 90],
            "close": [105, 105, 105],
            "volume": [1000, 1000, 1000],
        })
        filtered = filter_market_hours(df)
        assert len(filtered) == 2

    def test_empty_df_returns_empty(self):
        df = pd.DataFrame()
        result = filter_market_hours(df)
        assert result.empty


class TestFilterNoTradeWindow:
    """DataFrame no-trade window filtering tests."""

    def test_removes_no_trade_candles(self):
        timestamps = [
            datetime(2026, 3, 5, 10, 0, tzinfo=IST),  # keep
            datetime(2026, 3, 5, 12, 0, tzinfo=IST),  # no-trade — drop
            datetime(2026, 3, 5, 14, 0, tzinfo=IST),  # keep
        ]
        df = pd.DataFrame({
            "timestamp": timestamps,
            "open": [100, 100, 100],
            "high": [110, 110, 110],
            "low": [90, 90, 90],
            "close": [105, 105, 105],
            "volume": [1000, 1000, 1000],
        })
        filtered = filter_no_trade_window(df)
        assert len(filtered) == 2
