"""
Order Block detection.

An Order Block (OB) is the last opposite-direction candle before a strong impulse move
that causes a Break of Structure.

- Bullish OB: the last bearish candle before a strong bullish BOS.
- Bearish OB: the last bullish candle before a strong bearish BOS.

OBs represent institutional entry zones. When price returns to an OB,
it often reacts — making them valuable confluence for FVG scoring.
"""

import pandas as pd

from src.models import Direction, OrderBlock, StructureBreak, StructureType
from src.config import V1_CONFIG


def detect_order_blocks(
    df: pd.DataFrame,
    bos_list: list[StructureBreak],
    lookback: int = V1_CONFIG["ob_confirmation_candles"],
) -> list[OrderBlock]:
    """
    Detect Order Blocks confirmed by subsequent Break of Structure.

    For each BOS:
    1. Look backward from the BOS to find the last opposite-direction candle.
    2. That candle becomes the Order Block zone.

    Why OBs matter: Institutional orders are typically placed in these zones.
    When price re-visits an OB and an FVG overlaps it, the setup has
    strong confluence.

    Args:
        df: OHLCV DataFrame.
        bos_list: List of detected structure breaks (from structure.py).
        lookback: How many candles to look back from BOS for the OB.

    Returns:
        List of confirmed OrderBlock instances.
    """
    if not bos_list or df.empty:
        return []

    opens = df["open"].values
    closes = df["close"].values
    highs = df["high"].values
    lows = df["low"].values

    if isinstance(df.index, pd.DatetimeIndex):
        timestamps = df.index
    elif "timestamp" in df.columns:
        timestamps = pd.to_datetime(df["timestamp"])
    else:
        timestamps = [None] * len(df)

    order_blocks: list[OrderBlock] = []

    for bos in bos_list:
        if bos.index < lookback:
            continue

        if bos.direction == Direction.BULLISH:
            # Bullish BOS → look for last bearish candle before it
            for j in range(bos.index - 1, max(bos.index - lookback - 1, -1), -1):
                if closes[j] < opens[j]:  # Bearish candle
                    order_blocks.append(OrderBlock(
                        direction=Direction.BULLISH,
                        high=float(highs[j]),
                        low=float(lows[j]),
                        index=j,
                        timestamp=timestamps[j],
                        confirmed=True,
                    ))
                    break

        elif bos.direction == Direction.BEARISH:
            # Bearish BOS → look for last bullish candle before it
            for j in range(bos.index - 1, max(bos.index - lookback - 1, -1), -1):
                if closes[j] > opens[j]:  # Bullish candle
                    order_blocks.append(OrderBlock(
                        direction=Direction.BEARISH,
                        high=float(highs[j]),
                        low=float(lows[j]),
                        index=j,
                        timestamp=timestamps[j],
                        confirmed=True,
                    ))
                    break

    return sorted(order_blocks, key=lambda ob: ob.index)


def is_price_in_ob(price: float, ob: OrderBlock) -> bool:
    """
    Check if a price level falls within an Order Block zone.

    Args:
        price: Price to check.
        ob: OrderBlock instance.

    Returns:
        True if price is between the OB's high and low.
    """
    return ob.low <= price <= ob.high


def fvg_overlaps_ob(fvg_top: float, fvg_bottom: float, ob: OrderBlock) -> bool:
    """
    Check if an FVG zone overlaps with an Order Block.

    Used for confluence scoring — FVGs that overlap OBs are stronger.

    Args:
        fvg_top: Upper boundary of the FVG.
        fvg_bottom: Lower boundary of the FVG.
        ob: OrderBlock to check against.

    Returns:
        True if there is any overlap between the FVG and OB zones.
    """
    return fvg_bottom <= ob.high and fvg_top >= ob.low
