"""
Liquidity level detection and sweep identification.

Liquidity pools form at:
- Equal highs (clustered swing highs at the same price level)
- Equal lows (clustered swing lows at the same price level)

Stop-loss orders cluster at these levels. When price sweeps (takes out)
liquidity before reversing, it signals institutional activity —
a key confluence for high-quality FVG setups.
"""

import pandas as pd

from src.models import LiquidityLevel, SwingPoint
from src.config import V1_CONFIG
from src.utils.indicators import calculate_atr


def detect_liquidity_levels(
    df: pd.DataFrame,
    swings: list[SwingPoint],
    tolerance_atr: float = V1_CONFIG["equal_hl_tolerance_atr"],
) -> list[LiquidityLevel]:
    """
    Detect equal highs and equal lows — liquidity pools.

    Two swing points are "equal" if their prices are within
    tolerance_atr * ATR of each other. This adaptive threshold
    accounts for volatility differences across instruments.

    Args:
        df: OHLCV DataFrame.
        swings: Detected swing points.
        tolerance_atr: ATR-relative tolerance for equal H/L (default 0.1).

    Returns:
        List of detected liquidity levels.
    """
    if not swings or df.empty:
        return []

    atr = calculate_atr(df)
    levels: list[LiquidityLevel] = []

    if isinstance(df.index, pd.DatetimeIndex):
        timestamps = df.index
    elif "timestamp" in df.columns:
        timestamps = pd.to_datetime(df["timestamp"])
    else:
        timestamps = [None] * len(df)

    # Group swings by type
    swing_highs = [s for s in swings if s.type == "high"]
    swing_lows = [s for s in swings if s.type == "low"]

    # Find equal highs
    used_highs: set[int] = set()
    for i, sh1 in enumerate(swing_highs):
        if i in used_highs:
            continue

        atr_at_swing = atr.iloc[min(sh1.index, len(atr) - 1)]
        if pd.isna(atr_at_swing):
            continue

        tolerance = tolerance_atr * atr_at_swing
        cluster = [sh1]

        for j, sh2 in enumerate(swing_highs[i + 1 :], start=i + 1):
            if j in used_highs:
                continue
            if abs(sh1.price - sh2.price) <= tolerance:
                cluster.append(sh2)
                used_highs.add(j)

        if len(cluster) >= 2:
            # Average price of the cluster
            avg_price = sum(s.price for s in cluster) / len(cluster)
            latest = max(cluster, key=lambda s: s.index)
            used_highs.add(i)

            levels.append(LiquidityLevel(
                price=float(avg_price),
                type="equal_highs",
                index=latest.index,
                timestamp=latest.timestamp,
            ))

    # Find equal lows
    used_lows: set[int] = set()
    for i, sl1 in enumerate(swing_lows):
        if i in used_lows:
            continue

        atr_at_swing = atr.iloc[min(sl1.index, len(atr) - 1)]
        if pd.isna(atr_at_swing):
            continue

        tolerance = tolerance_atr * atr_at_swing
        cluster = [sl1]

        for j, sl2 in enumerate(swing_lows[i + 1 :], start=i + 1):
            if j in used_lows:
                continue
            if abs(sl1.price - sl2.price) <= tolerance:
                cluster.append(sl2)
                used_lows.add(j)

        if len(cluster) >= 2:
            avg_price = sum(s.price for s in cluster) / len(cluster)
            latest = max(cluster, key=lambda s: s.index)
            used_lows.add(i)

            levels.append(LiquidityLevel(
                price=float(avg_price),
                type="equal_lows",
                index=latest.index,
                timestamp=latest.timestamp,
            ))

    return sorted(levels, key=lambda l: l.index)


def detect_sweeps(
    df: pd.DataFrame,
    levels: list[LiquidityLevel],
) -> list[LiquidityLevel]:
    """
    Detect which liquidity levels have been swept.

    A sweep occurs when:
    - Price wick goes beyond the liquidity level
    - But the close comes back inside (wick beyond, close inside)

    This pattern signals institutional stop hunting.

    Args:
        df: OHLCV DataFrame.
        levels: Detected liquidity levels.

    Returns:
        The input list with swept levels marked (swept=True).
    """
    highs = df["high"].values
    lows = df["low"].values
    closes = df["close"].values

    for level in levels:
        if level.swept:
            continue

        # Check candles after the liquidity level formed
        for j in range(level.index + 1, len(df)):
            if level.type == "equal_highs":
                # Sweep: wick above the level, close back below
                if highs[j] > level.price and closes[j] <= level.price:
                    level.swept = True
                    break

            elif level.type == "equal_lows":
                # Sweep: wick below the level, close back above
                if lows[j] < level.price and closes[j] >= level.price:
                    level.swept = True
                    break

    return levels


def was_liquidity_swept_before_fvg(
    levels: list[LiquidityLevel],
    fvg_index: int,
    lookback: int = 10,
) -> bool:
    """
    Check if any liquidity was swept shortly before an FVG formed.

    Liquidity sweep → FVG is a high-confluence pattern indicating
    institutional stop hunting followed by aggressive positioning.

    Args:
        levels: List of liquidity levels.
        fvg_index: DataFrame index where the FVG formed.
        lookback: How many candles before the FVG to check.

    Returns:
        True if any liquidity level was swept within the lookback window.
    """
    for level in levels:
        if level.swept:
            sweep_window_start = fvg_index - lookback
            if sweep_window_start <= level.index <= fvg_index:
                return True
    return False
