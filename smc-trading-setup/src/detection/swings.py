"""
Fractal-based swing point detection.

Detects swing highs and swing lows using a fractal approach:
a candle is a swing high if its high is the highest within ±lookback candles.
Similarly for swing lows.
"""

from datetime import datetime

import pandas as pd

from src.models import SwingPoint
from src.config import V1_CONFIG


def detect_swings(
    df: pd.DataFrame,
    lookback: int = V1_CONFIG["swing_lookback"],
) -> list[SwingPoint]:
    """
    Detect swing highs and swing lows using fractal logic.

    A swing high at index i means:
        high[i] == max(high[i-lookback : i+lookback+1])

    A swing low at index i means:
        low[i] == min(low[i-lookback : i+lookback+1])

    Why fractals?: Fractal-based detection is objective and avoids
    the subjectivity of manual swing marking. The lookback parameter
    controls sensitivity — higher = fewer, more significant swings.

    Args:
        df: OHLCV DataFrame with 'high', 'low', 'timestamp' columns.
        lookback: Number of candles on each side to check (default 5 = ±5).

    Returns:
        List of SwingPoint instances, sorted by index.
    """
    if len(df) < (2 * lookback + 1):
        return []

    swings: list[SwingPoint] = []
    highs = df["high"].values
    lows = df["low"].values

    # Determine timestamps — handle both index-based and column-based
    if isinstance(df.index, pd.DatetimeIndex):
        timestamps = df.index
    elif "timestamp" in df.columns:
        timestamps = pd.to_datetime(df["timestamp"])
    else:
        # Fallback: use index position as a proxy
        timestamps = [datetime.min] * len(df)

    for i in range(lookback, len(df) - lookback):
        window_highs = highs[i - lookback : i + lookback + 1]
        window_lows = lows[i - lookback : i + lookback + 1]

        # Swing High: this candle's high is the max in the window
        if highs[i] == window_highs.max():
            # Ensure it's a unique maximum (not a flat top)
            if (window_highs == highs[i]).sum() == 1:
                swings.append(SwingPoint(
                    index=i,
                    price=float(highs[i]),
                    type="high",
                    timestamp=timestamps[i],
                ))

        # Swing Low: this candle's low is the min in the window
        if lows[i] == window_lows.min():
            # Ensure unique minimum
            if (window_lows == lows[i]).sum() == 1:
                swings.append(SwingPoint(
                    index=i,
                    price=float(lows[i]),
                    type="low",
                    timestamp=timestamps[i],
                ))

    return sorted(swings, key=lambda s: s.index)


def get_swing_highs(swings: list[SwingPoint]) -> list[SwingPoint]:
    """Filter swing points to only swing highs."""
    return [s for s in swings if s.type == "high"]


def get_swing_lows(swings: list[SwingPoint]) -> list[SwingPoint]:
    """Filter swing points to only swing lows."""
    return [s for s in swings if s.type == "low"]


def get_latest_swing(
    swings: list[SwingPoint],
    swing_type: str,
    before_index: int | None = None,
) -> SwingPoint | None:
    """
    Get the most recent swing point of a given type.

    Args:
        swings: List of swing points.
        swing_type: "high" or "low".
        before_index: Only consider swings before this DataFrame index.

    Returns:
        The most recent matching SwingPoint, or None.
    """
    filtered = [s for s in swings if s.type == swing_type]
    if before_index is not None:
        filtered = [s for s in filtered if s.index < before_index]

    return filtered[-1] if filtered else None
