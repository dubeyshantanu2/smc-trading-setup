"""
Utilities Module — public API.

Session management (IST market hours) and technical indicator helpers.
"""

from src.utils.session import (
    IST,
    MARKET_OPEN,
    MARKET_CLOSE,
    NO_TRADE_START,
    NO_TRADE_END,
    now_ist,
    is_market_open,
    is_no_trade_window,
    is_opening_volatility,
    is_trading_day,
    filter_market_hours,
    filter_no_trade_window,
    seconds_until_market_open,
    next_candle_close_time,
)
from src.utils.indicators import (
    calculate_atr,
    calculate_ema,
    calculate_sma,
    calculate_body_size,
    calculate_average_body,
    calculate_volume_ratio,
    is_bullish_candle,
    is_bearish_candle,
)

__all__ = [
    # Session
    "IST",
    "MARKET_OPEN",
    "MARKET_CLOSE",
    "NO_TRADE_START",
    "NO_TRADE_END",
    "now_ist",
    "is_market_open",
    "is_no_trade_window",
    "is_opening_volatility",
    "is_trading_day",
    "filter_market_hours",
    "filter_no_trade_window",
    "seconds_until_market_open",
    "next_candle_close_time",
    # Indicators
    "calculate_atr",
    "calculate_ema",
    "calculate_sma",
    "calculate_body_size",
    "calculate_average_body",
    "calculate_volume_ratio",
    "is_bullish_candle",
    "is_bearish_candle",
]
