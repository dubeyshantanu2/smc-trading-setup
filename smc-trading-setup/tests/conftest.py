"""
Shared test fixtures for the SMC Trading Setup test suite.

Provides synthetic OHLCV DataFrames that contain known patterns
(swings, FVGs, structure breaks) for deterministic testing.
No external API calls — all data is constructed in-memory.
"""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import numpy as np
import pytest

IST = ZoneInfo("Asia/Kolkata")


def _make_timestamps(n: int, start_hour: int = 10, interval_min: int = 5) -> list[datetime]:
    """Generate n IST timestamps starting at 10:00 AM today."""
    base = datetime(2026, 3, 5, start_hour, 0, tzinfo=IST)
    return [base + timedelta(minutes=i * interval_min) for i in range(n)]


@pytest.fixture
def sample_df() -> pd.DataFrame:
    """
    50-candle DataFrame with an embedded bullish FVG around index 20.

    Structure:
    - Candles 0–15: gentle uptrend (small bodies, no gaps)
    - Candles 16–22: strong impulse up with a bullish FVG at index 20
      (candle 19 high < candle 21 low, candle 20 body > 2x average)
    - Candles 23–49: consolidation with minor pullback (doesn't fill the FVG)

    Also contains identifiable swing highs/lows for structure detection.
    """
    n = 50
    np.random.seed(42)
    timestamps = _make_timestamps(n)

    # Base price path: uptrend with a strong impulse at index 20
    base_prices = np.zeros(n)
    base_prices[0] = 22000.0

    for i in range(1, n):
        if 18 <= i <= 21:
            # Strong impulse zone
            base_prices[i] = base_prices[i - 1] + np.random.uniform(30, 60)
        elif 25 <= i <= 30:
            # Pullback
            base_prices[i] = base_prices[i - 1] - np.random.uniform(5, 15)
        else:
            # Normal drift
            base_prices[i] = base_prices[i - 1] + np.random.uniform(-10, 15)

    opens = base_prices.copy()
    closes = base_prices + np.random.uniform(-5, 15, n)
    highs = np.maximum(opens, closes) + np.random.uniform(2, 12, n)
    lows = np.minimum(opens, closes) - np.random.uniform(2, 12, n)

    # Force a bullish FVG at index 20 (middle candle):
    # candle[19].high < candle[21].low (gap between candle 19 and 21)
    # candle[20] body must be large (displacement)
    highs[19] = lows[19] + 15  # Limit candle 19 high
    lows[21] = highs[19] + 25  # Force gap: candle 21 low > candle 19 high
    highs[21] = lows[21] + 30
    opens[21] = lows[21] + 5
    closes[21] = highs[21] - 5

    # Make candle 20 body very large (displacement)
    opens[20] = lows[20] + 5
    closes[20] = opens[20] + 80  # Large bullish body
    highs[20] = closes[20] + 5
    lows[20] = opens[20] - 5

    # Force swing high at index 10 and swing low at index 7
    highs[10] = max(highs[5:16]) + 20
    lows[7] = min(lows[2:13]) - 20

    volume = np.random.randint(500, 5000, n)
    # High volume on impulse candle
    volume[20] = 15000

    return pd.DataFrame({
        "timestamp": timestamps,
        "open": opens,
        "high": highs,
        "low": lows,
        "close": closes,
        "volume": volume,
    })


@pytest.fixture
def trending_up_df() -> pd.DataFrame:
    """
    30-candle DataFrame with clear higher-highs and higher-lows.

    Each "wave" of 5 candles trends up, pulls down, then makes a new HH.
    Good for testing BOS detection in bullish trend.
    """
    n = 30
    timestamps = _make_timestamps(n)

    base = 22000.0
    opens, highs, lows, closes = [], [], [], []

    for i in range(n):
        wave = i // 5
        pos = i % 5
        trend_offset = wave * 50  # Each wave starts 50pts higher

        if pos < 3:
            # Upward leg
            o = base + trend_offset + pos * 20
            c = o + 15
        else:
            # Pullback leg (but stays above prior wave low)
            o = base + trend_offset + 60 - (pos - 3) * 10
            c = o - 8

        h = max(o, c) + 5
        lo = min(o, c) - 5
        opens.append(o)
        closes.append(c)
        highs.append(h)
        lows.append(lo)

    return pd.DataFrame({
        "timestamp": timestamps,
        "open": opens,
        "high": highs,
        "low": lows,
        "close": closes,
        "volume": [2000] * n,
    })


@pytest.fixture
def trending_down_df() -> pd.DataFrame:
    """
    30-candle DataFrame with lower-highs and lower-lows.

    Mirror of trending_up_df, useful for testing bearish BOS.
    """
    n = 30
    timestamps = _make_timestamps(n)

    base = 22500.0
    opens, highs, lows, closes = [], [], [], []

    for i in range(n):
        wave = i // 5
        pos = i % 5
        trend_offset = wave * 50

        if pos < 3:
            o = base - trend_offset - pos * 20
            c = o - 15
        else:
            o = base - trend_offset - 60 + (pos - 3) * 10
            c = o + 8

        h = max(o, c) + 5
        lo = min(o, c) - 5
        opens.append(o)
        closes.append(c)
        highs.append(h)
        lows.append(lo)

    return pd.DataFrame({
        "timestamp": timestamps,
        "open": opens,
        "high": highs,
        "low": lows,
        "close": closes,
        "volume": [2000] * n,
    })


@pytest.fixture
def equal_highs_df() -> pd.DataFrame:
    """
    20-candle DataFrame with two swing highs at nearly the same price.

    Candle 5 and candle 12 both have highs near 22100, creating an
    equal-highs liquidity level for testing.
    """
    n = 20
    np.random.seed(99)
    timestamps = _make_timestamps(n)

    base = 22000.0
    opens = np.full(n, base) + np.random.uniform(-10, 10, n)
    closes = opens + np.random.uniform(-15, 15, n)
    highs = np.maximum(opens, closes) + np.random.uniform(3, 10, n)
    lows = np.minimum(opens, closes) - np.random.uniform(3, 10, n)

    # Create two swing highs at ~22100 (within ATR tolerance)
    target_high = 22100.0
    highs[5] = target_high
    highs[12] = target_high + 1.5  # Very close — within 0.1 ATR

    # Ensure surrounding candles are lower for fractal detection
    for offset in range(1, 4):
        if 5 - offset >= 0:
            highs[5 - offset] = min(highs[5 - offset], target_high - 20)
        if 5 + offset < n:
            highs[5 + offset] = min(highs[5 + offset], target_high - 20)
        if 12 - offset >= 0:
            highs[12 - offset] = min(highs[12 - offset], target_high - 20)
        if 12 + offset < n:
            highs[12 + offset] = min(highs[12 + offset], target_high - 20)

    return pd.DataFrame({
        "timestamp": timestamps,
        "open": opens,
        "high": highs,
        "low": lows,
        "close": closes,
        "volume": [2000] * n,
    })


@pytest.fixture
def minimal_df() -> pd.DataFrame:
    """Tiny 3-candle DataFrame for edge case testing."""
    timestamps = _make_timestamps(3)
    return pd.DataFrame({
        "timestamp": timestamps,
        "open": [22000.0, 22010.0, 22020.0],
        "high": [22015.0, 22025.0, 22035.0],
        "low": [21990.0, 22000.0, 22010.0],
        "close": [22010.0, 22020.0, 22030.0],
        "volume": [1000, 1000, 1000],
    })
