"""
Fair Value Gap (FVG) detection with displacement validation.

An FVG is an untraded price zone between 3 consecutive candles:
- Bullish FVG: candle[i+2].low > candle[i].high (gap up)
- Bearish FVG: candle[i+2].high < candle[i].low (gap down)

Boundaries use wicks (not bodies) per standard ICT definition.
"""

import pandas as pd

from src.models import Direction, FVG
from src.config import V1_CONFIG
from src.utils.indicators import calculate_atr, calculate_average_body, calculate_body_size


def detect_fvg(
    df: pd.DataFrame,
    min_atr_multiple: float = V1_CONFIG["fvg_min_atr"],
    displacement_multiplier: float = V1_CONFIG["displacement_multiplier"],
) -> list[FVG]:
    """
    Detect Fair Value Gaps in OHLCV data.

    Detection criteria:
    1. Three consecutive candles form a gap (no price overlap between
       candle 1 and candle 3 wicks).
    2. The gap size must be >= min_atr_multiple * ATR (significance filter).
    3. The middle candle (candle 2) must show displacement — its body
       must be >= displacement_multiplier * average body size.

    Why displacement matters: An FVG formed by a weak, small candle is
    not a true institutional imbalance. The displacement filter ensures
    we only catch gaps created by strong moves.

    Args:
        df: OHLCV DataFrame with columns [high, low, open, close, timestamp].
        min_atr_multiple: Minimum gap size as ATR ratio (default 0.3).
        displacement_multiplier: Body size threshold relative to avg (default 2.0).

    Returns:
        List of detected FVG instances, sorted by formation index.
    """
    if len(df) < 3:
        return []

    atr = calculate_atr(df)
    avg_body = calculate_average_body(df)
    body_sizes = calculate_body_size(df)

    highs = df["high"].values
    lows = df["low"].values
    closes = df["close"].values
    opens = df["open"].values

    # Get timestamps
    if isinstance(df.index, pd.DatetimeIndex):
        timestamps = df.index
    elif "timestamp" in df.columns:
        timestamps = pd.to_datetime(df["timestamp"])
    else:
        timestamps = [None] * len(df)

    fvg_list: list[FVG] = []

    for i in range(len(df) - 2):
        # ATR at the middle candle must be valid
        current_atr = atr.iloc[i + 1]
        if pd.isna(current_atr) or current_atr == 0:
            continue

        # Check displacement: middle candle body must be strong
        current_body = body_sizes.iloc[i + 1]
        current_avg_body = avg_body.iloc[i + 1]
        if pd.isna(current_avg_body) or current_avg_body == 0:
            continue

        if current_body < displacement_multiplier * current_avg_body:
            continue

        # ---- Bullish FVG check ----
        # Gap exists when candle[i+2].low > candle[i].high
        if lows[i + 2] > highs[i]:
            gap_size = lows[i + 2] - highs[i]

            # Significance filter
            if gap_size >= min_atr_multiple * current_atr:
                top = lows[i + 2]     # Upper boundary
                bottom = highs[i]     # Lower boundary
                midpoint = (top + bottom) / 2

                fvg_list.append(FVG(
                    direction=Direction.BULLISH,
                    top=float(top),
                    bottom=float(bottom),
                    midpoint=float(midpoint),
                    index=i + 1,  # Middle candle
                    timestamp=timestamps[i + 1],
                    size_atr=float(gap_size / current_atr),
                ))

        # ---- Bearish FVG check ----
        # Gap exists when candle[i+2].high < candle[i].low
        if highs[i + 2] < lows[i]:
            gap_size = lows[i] - highs[i + 2]

            if gap_size >= min_atr_multiple * current_atr:
                top = lows[i]         # Upper boundary
                bottom = highs[i + 2] # Lower boundary
                midpoint = (top + bottom) / 2

                fvg_list.append(FVG(
                    direction=Direction.BEARISH,
                    top=float(top),
                    bottom=float(bottom),
                    midpoint=float(midpoint),
                    index=i + 1,
                    timestamp=timestamps[i + 1],
                    size_atr=float(gap_size / current_atr),
                ))

    return sorted(fvg_list, key=lambda f: f.index)


def filter_unfilled_fvgs(
    fvg_list: list[FVG],
    df: pd.DataFrame,
) -> list[FVG]:
    """
    Mark FVGs as filled if price has returned and closed the gap.

    An FVG is filled when:
    - Bullish: price drops and low touches or passes below the FVG top boundary
    - Bearish: price rises and high touches or passes above the FVG bottom boundary

    Args:
        fvg_list: List of detected FVGs.
        df: OHLCV DataFrame (to check post-FVG price action).

    Returns:
        The input list with filled FVGs marked (filled=True).
    """
    highs = df["high"].values
    lows = df["low"].values

    for fvg in fvg_list:
        if fvg.filled or fvg.used:
            continue

        # Check candles after the FVG formed
        for j in range(fvg.index + 2, len(df)):
            if fvg.direction == Direction.BULLISH:
                # Filled if price drops below the FVG bottom (fully closed)
                if lows[j] <= fvg.bottom:
                    fvg.filled = True
                    break
            else:  # BEARISH
                # Filled if price rises above the FVG top
                if highs[j] >= fvg.top:
                    fvg.filled = True
                    break

    return fvg_list


def get_active_fvgs(fvg_list: list[FVG]) -> list[FVG]:
    """
    Get FVGs that are still tradeable: not filled and not used.

    Args:
        fvg_list: List of all detected FVGs.

    Returns:
        Filtered list of active FVGs.
    """
    return [f for f in fvg_list if not f.filled and not f.used]
