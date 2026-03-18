"""
IST market session utilities.

Handles market hours filtering, no-trade window checks, and session-aware
DataFrame operations. All times are in IST (UTC+5:30).
"""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import pandas as pd

from src.config import MARKET_HOURS, V1_CONFIG

# IST timezone
IST = ZoneInfo("Asia/Kolkata")

# Pre-computed time constants
MARKET_OPEN = time(
    MARKET_HOURS["market_open_hour"],
    MARKET_HOURS["market_open_minute"],
)
MARKET_CLOSE = time(
    MARKET_HOURS["market_close_hour"],
    MARKET_HOURS["market_close_minute"],
)
PRE_OPEN = time(
    MARKET_HOURS["pre_open_hour"],
    MARKET_HOURS["pre_open_minute"],
)
NO_TRADE_START = time(
    V1_CONFIG["no_trade_window"]["start_hour"],
    V1_CONFIG["no_trade_window"]["start_minute"],
)
NO_TRADE_END = time(
    V1_CONFIG["no_trade_window"]["end_hour"],
    V1_CONFIG["no_trade_window"]["end_minute"],
)

# First 15 minutes of session — opening volatility
OPENING_VOLATILITY_END = time(9, 30)


def now_ist() -> datetime:
    """Get the current datetime in IST."""
    return datetime.now(IST)


def is_market_open(dt: datetime | None = None) -> bool:
    """
    Check if the market is currently open.

    Args:
        dt: Datetime to check (defaults to current IST time).

    Returns:
        True if within 9:15–15:30 IST on a weekday.
    """
    if dt is None:
        dt = now_ist()

    # Ensure IST
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=IST)

    # Weekday check: Monday=0, Friday=4
    if dt.weekday() > 4:
        return False

    current_time = dt.time()
    return MARKET_OPEN <= current_time < MARKET_CLOSE


def is_no_trade_window(dt: datetime | None = None) -> bool:
    """
    Check if we're in the no-trade window (11:30–13:00 IST).

    No signals should be generated during this low-volume period.

    Args:
        dt: Datetime to check (defaults to current IST time).

    Returns:
        True if within the no-trade window.
    """
    if dt is None:
        dt = now_ist()

    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=IST)

    current_time = dt.time()
    return NO_TRADE_START <= current_time < NO_TRADE_END


def is_opening_volatility(dt: datetime | None = None) -> bool:
    """
    Check if we're in the opening volatility period (9:15–9:30 IST).

    FVGs formed during this window receive reduced weight in scoring.

    Args:
        dt: Datetime to check (defaults to current IST time).

    Returns:
        True if within 9:15–9:30 IST.
    """
    if dt is None:
        dt = now_ist()

    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=IST)

    current_time = dt.time()
    return MARKET_OPEN <= current_time < OPENING_VOLATILITY_END


def is_trading_day(dt: datetime | None = None) -> bool:
    """
    Check if the given date is a trading day (weekday).

    Note: This does not account for market holidays (NSE holiday calendar).
    A holiday calendar can be added in Phase 2.

    Args:
        dt: Datetime to check (defaults to current IST time).

    Returns:
        True if Monday–Friday.
    """
    if dt is None:
        dt = now_ist()
    return dt.weekday() <= 4


def filter_market_hours(df: pd.DataFrame) -> pd.DataFrame:
    """
    Filter a DataFrame to only include candles during market hours.

    Removes pre-open candles (before 9:15) and post-close candles (after 15:30).
    Expects the DataFrame index or a 'timestamp' column with datetime values.

    Args:
        df: OHLCV DataFrame with datetime index or 'timestamp' column.

    Returns:
        Filtered DataFrame with only market-hours candles.
    """
    if df.empty:
        return df

    if isinstance(df.index, pd.DatetimeIndex):
        times = df.index.time
    elif "timestamp" in df.columns:
        times = pd.to_datetime(df["timestamp"]).dt.time
    else:
        return df

    mask = (times >= MARKET_OPEN) & (times < MARKET_CLOSE)
    return df.loc[mask].copy()


def filter_no_trade_window(df: pd.DataFrame) -> pd.DataFrame:
    """
    Remove candles falling in the no-trade window (11:30–13:00 IST).

    Args:
        df: OHLCV DataFrame with datetime index or 'timestamp' column.

    Returns:
        DataFrame with no-trade window candles removed.
    """
    if df.empty:
        return df

    if isinstance(df.index, pd.DatetimeIndex):
        times = df.index.time
    elif "timestamp" in df.columns:
        times = pd.to_datetime(df["timestamp"]).dt.time
    else:
        return df

    mask = ~((times >= NO_TRADE_START) & (times < NO_TRADE_END))
    return df.loc[mask].copy()


def seconds_until_market_open() -> float:
    """
    Calculate seconds until the next market open.

    Returns:
        Seconds until 9:15 IST on the next trading day.
        Returns 0 if market is currently open.
    """
    now = now_ist()

    if is_market_open(now):
        return 0.0

    # Find next trading day
    target = now.replace(
        hour=MARKET_HOURS["market_open_hour"],
        minute=MARKET_HOURS["market_open_minute"],
        second=0,
        microsecond=0,
    )

    if now.time() >= MARKET_CLOSE or now.time() < MARKET_OPEN:
        if now.time() >= MARKET_CLOSE:
            target += timedelta(days=1)

    # Skip weekends
    while target.weekday() > 4:
        target += timedelta(days=1)

    return (target - now).total_seconds()


def next_candle_close_time(interval_minutes: int) -> datetime:
    """
    Calculate when the next candle will close based on interval.

    Args:
        interval_minutes: Candle interval in minutes (e.g., 5 for 5m candles).

    Returns:
        Datetime of the next candle close in IST.
    """
    now = now_ist()
    minutes_since_open = (
        (now.hour * 60 + now.minute)
        - (MARKET_HOURS["market_open_hour"] * 60 + MARKET_HOURS["market_open_minute"])
    )

    if minutes_since_open < 0:
        # Before market open — next close is at market_open + interval
        return now.replace(
            hour=MARKET_HOURS["market_open_hour"],
            minute=MARKET_HOURS["market_open_minute"],
            second=0,
            microsecond=0,
        ) + timedelta(minutes=interval_minutes)

    # Find next interval boundary
    candles_elapsed = minutes_since_open // interval_minutes
    next_close_minutes = (candles_elapsed + 1) * interval_minutes
    open_minutes = (
        MARKET_HOURS["market_open_hour"] * 60
        + MARKET_HOURS["market_open_minute"]
    )
    total_minutes = open_minutes + next_close_minutes

    return now.replace(
        hour=total_minutes // 60,
        minute=total_minutes % 60,
        second=0,
        microsecond=0,
    )
