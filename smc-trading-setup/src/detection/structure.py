"""
Market structure detection: Break of Structure (BOS) and Change of Character (CHoCH).

BOS: Price breaks a previous swing high (bullish) or swing low (bearish),
     confirming the existing trend direction.

CHoCH: The FIRST break of structure in the opposite direction of the trend,
       signaling a potential reversal.

The distinction matters: BOS = continuation, CHoCH = reversal signal.
"""

import pandas as pd

from src.models import Direction, StructureBreak, StructureType, SwingPoint
from src.detection.swings import get_swing_highs, get_swing_lows


def detect_structure_breaks(
    df: pd.DataFrame,
    swings: list[SwingPoint],
) -> list[StructureBreak]:
    """
    Detect all structure breaks (both BOS and CHoCH) from swing points.

    Algorithm:
    1. Track the current market bias (bullish/bearish) based on swing sequence.
    2. When price breaks a previous swing high → bullish break.
    3. When price breaks a previous swing low → bearish break.
    4. If the break is WITH the current trend → BOS (continuation).
    5. If the break is AGAINST the current trend → CHoCH (reversal).

    Args:
        df: OHLCV DataFrame.
        swings: List of detected swing points (from swings.py).

    Returns:
        List of StructureBreak instances, sorted by index.
    """
    if len(swings) < 3:
        return []

    breaks: list[StructureBreak] = []
    closes = df["close"].values
    highs = df["high"].values
    lows = df["low"].values

    # Get timestamps
    if isinstance(df.index, pd.DatetimeIndex):
        timestamps = df.index
    elif "timestamp" in df.columns:
        timestamps = pd.to_datetime(df["timestamp"])
    else:
        timestamps = [None] * len(df)

    swing_highs = get_swing_highs(swings)
    swing_lows = get_swing_lows(swings)

    # Determine initial bias from the first few swings
    # Bullish: Higher Highs + Higher Lows
    # Bearish: Lower Highs + Lower Lows
    current_bias = _determine_initial_bias(swing_highs, swing_lows)

    # Track the most recent swing high and low
    last_sh_idx = 0
    last_sl_idx = 0

    for i in range(len(swings)):
        swing = swings[i]

        if swing.type == "high":
            # Check if any candle after this swing breaks below
            # the most recent swing low → bearish break
            if swing_lows:
                prev_sl = _get_nearest_swing_before(swing_lows, swing.index)
                if prev_sl:
                    # Look for candles that close below this swing low
                    for j in range(swing.index + 1, min(swing.index + 50, len(df))):
                        if closes[j] < prev_sl.price:
                            break_type = (
                                StructureType.BOS if current_bias == Direction.BEARISH
                                else StructureType.CHOCH
                            )
                            breaks.append(StructureBreak(
                                type=break_type,
                                direction=Direction.BEARISH,
                                level=prev_sl.price,
                                index=j,
                                timestamp=timestamps[j],
                            ))
                            if break_type == StructureType.CHOCH:
                                current_bias = Direction.BEARISH
                            break

        elif swing.type == "low":
            # Check if any candle after this swing breaks above
            # the most recent swing high → bullish break
            if swing_highs:
                prev_sh = _get_nearest_swing_before(swing_highs, swing.index)
                if prev_sh:
                    for j in range(swing.index + 1, min(swing.index + 50, len(df))):
                        if closes[j] > prev_sh.price:
                            break_type = (
                                StructureType.BOS if current_bias == Direction.BULLISH
                                else StructureType.CHOCH
                            )
                            breaks.append(StructureBreak(
                                type=break_type,
                                direction=Direction.BULLISH,
                                level=prev_sh.price,
                                index=j,
                                timestamp=timestamps[j],
                            ))
                            if break_type == StructureType.CHOCH:
                                current_bias = Direction.BULLISH
                            break

    # Deduplicate: remove breaks at the same index
    seen_indices = set()
    unique_breaks = []
    for b in breaks:
        if b.index not in seen_indices:
            seen_indices.add(b.index)
            unique_breaks.append(b)

    return sorted(unique_breaks, key=lambda b: b.index)


def detect_bos(
    df: pd.DataFrame,
    swings: list[SwingPoint],
) -> list[StructureBreak]:
    """Detect only Break of Structure (trend continuation) events."""
    all_breaks = detect_structure_breaks(df, swings)
    return [b for b in all_breaks if b.type == StructureType.BOS]


def detect_choch(
    df: pd.DataFrame,
    swings: list[SwingPoint],
) -> list[StructureBreak]:
    """Detect only Change of Character (reversal signal) events."""
    all_breaks = detect_structure_breaks(df, swings)
    return [b for b in all_breaks if b.type == StructureType.CHOCH]


def get_current_bias(
    breaks: list[StructureBreak],
) -> Direction | None:
    """
    Get the current market bias based on the most recent structure break.

    Args:
        breaks: List of structure breaks (sorted by index).

    Returns:
        Direction.BULLISH or Direction.BEARISH, or None if no breaks.
    """
    if not breaks:
        return None
    return breaks[-1].direction


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _determine_initial_bias(
    swing_highs: list[SwingPoint],
    swing_lows: list[SwingPoint],
) -> Direction:
    """
    Determine the initial market bias from the first swing points.

    Checks if swing highs/lows are making higher-highs/higher-lows (bullish)
    or lower-highs/lower-lows (bearish).
    """
    if len(swing_highs) >= 2:
        if swing_highs[-1].price > swing_highs[-2].price:
            return Direction.BULLISH
        else:
            return Direction.BEARISH

    if len(swing_lows) >= 2:
        if swing_lows[-1].price > swing_lows[-2].price:
            return Direction.BULLISH
        else:
            return Direction.BEARISH

    return Direction.BULLISH  # Default bias


def _get_nearest_swing_before(
    swings: list[SwingPoint],
    before_index: int,
) -> SwingPoint | None:
    """Get the most recent swing point before a given index."""
    candidates = [s for s in swings if s.index < before_index]
    return candidates[-1] if candidates else None
