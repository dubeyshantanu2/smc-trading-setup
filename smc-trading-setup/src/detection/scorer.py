"""
FVG quality scoring system (0–8 confluence score).

Each factor contributes 1 point. Higher score = higher confidence trade.
The scorer combines all detection outputs to rate each FVG.

Score breakdown:
1. Trend alignment — HTF direction matches FVG direction
2. BOS confirmation — structure break in FVG direction nearby
3. Order Block overlap — OB zone overlaps the FVG zone
4. Liquidity sweep — liquidity was taken before FVG formed
5. Displacement strength — impulse candle body is exceptionally large
6. Volume confirmation — above-average volume on the impulse
7. Session timing — not in opening volatility or no-trade window
8. FVG size — gap is significantly larger than the minimum threshold
"""

from dataclasses import dataclass
from typing import Optional

import pandas as pd

from src.models import Direction, FVG, OrderBlock, StructureBreak, LiquidityLevel
from src.config import V1_CONFIG
from src.utils.indicators import calculate_atr, calculate_body_size, calculate_average_body, calculate_volume_ratio
from src.utils.session import is_opening_volatility, is_no_trade_window
from src.detection.order_block import fvg_overlaps_ob
from src.detection.liquidity import was_liquidity_swept_before_fvg


@dataclass
class ScoringContext:
    """
    All detection outputs needed for scoring a single FVG.

    Collect these from the detection pipeline and pass to score_fvg().
    """
    df: pd.DataFrame                        # OHLCV data
    current_bias: Optional[Direction]       # HTF market direction
    structure_breaks: list[StructureBreak]  # BOS/CHoCH events
    order_blocks: list[OrderBlock]          # Detected OBs
    liquidity_levels: list[LiquidityLevel]  # Detected liquidity


def score_fvg(fvg: FVG, context: ScoringContext) -> int:
    """
    Score an FVG from 0 to 8 based on confluence factors.

    Each factor adds exactly 1 point. The score determines if a signal
    should be generated — only FVGs scoring above a threshold proceed.

    Args:
        fvg: The FVG to score.
        context: ScoringContext with all detection pipeline outputs.

    Returns:
        Integer score from 0 to 8. Updates fvg.score in place.
    """
    score = 0
    df = context.df

    # 1. Trend alignment
    if context.current_bias and context.current_bias == fvg.direction:
        score += 1

    # 2. BOS confirmation nearby
    if _has_nearby_bos(fvg, context.structure_breaks, lookback=10):
        score += 1

    # 3. Order Block overlap
    if _has_ob_overlap(fvg, context.order_blocks):
        score += 1

    # 4. Liquidity sweep before FVG
    if was_liquidity_swept_before_fvg(context.liquidity_levels, fvg.index):
        score += 1

    # 5. Displacement strength (exceptionally strong impulse)
    if _has_strong_displacement(fvg, df):
        score += 1

    # 6. Volume confirmation
    if _has_volume_confirmation(fvg, df):
        score += 1

    # 7. Good session timing
    if _has_good_timing(fvg):
        score += 1

    # 8. Significant FVG size
    if _has_significant_size(fvg):
        score += 1

    fvg.score = score
    return score


# ---------------------------------------------------------------------------
# Scoring Factor Functions
# ---------------------------------------------------------------------------

def _has_nearby_bos(
    fvg: FVG,
    breaks: list[StructureBreak],
    lookback: int = 10,
) -> bool:
    """Check if a BOS in the FVG's direction occurred within lookback candles."""
    for b in breaks:
        if (
            b.direction == fvg.direction
            and abs(b.index - fvg.index) <= lookback
        ):
            return True
    return False


def _has_ob_overlap(fvg: FVG, order_blocks: list[OrderBlock]) -> bool:
    """Check if any Order Block overlaps with the FVG zone."""
    for ob in order_blocks:
        if ob.direction == fvg.direction:
            if fvg_overlaps_ob(fvg.top, fvg.bottom, ob):
                return True
    return False


def _has_strong_displacement(fvg: FVG, df: pd.DataFrame) -> bool:
    """
    Check if the FVG's impulse candle has exceptionally strong displacement.

    We already filter for 2x average body in FVG detection.
    This bonus point is for 3x+ displacement — truly aggressive moves.
    """
    body_sizes = calculate_body_size(df)
    avg_body = calculate_average_body(df)

    if fvg.index >= len(df):
        return False

    impulse_body = body_sizes.iloc[fvg.index]
    avg = avg_body.iloc[fvg.index]

    if pd.isna(avg) or avg == 0:
        return False

    return impulse_body >= 3.0 * avg


def _has_volume_confirmation(fvg: FVG, df: pd.DataFrame) -> bool:
    """Check if the impulse candle had above-average volume (>1.5x)."""
    vol_ratio = calculate_volume_ratio(df)

    if fvg.index >= len(df):
        return False

    ratio = vol_ratio.iloc[fvg.index]
    return not pd.isna(ratio) and ratio > 1.5


def _has_good_timing(fvg: FVG) -> bool:
    """
    Check if the FVG formed during a favorable session window.

    FVGs formed during opening volatility (9:15–9:30) or the
    no-trade window (11:30–13:00) do NOT get this point.
    """
    if fvg.timestamp is None:
        return True  # Can't determine — give benefit of doubt

    if is_opening_volatility(fvg.timestamp):
        return False
    if is_no_trade_window(fvg.timestamp):
        return False

    return True


def _has_significant_size(fvg: FVG) -> bool:
    """
    Check if the FVG is significantly larger than the minimum threshold.

    Minimum threshold is 0.3 ATR. This bonus is for FVGs that are
    0.6+ ATR — meaningfully large gaps that indicate strong imbalance.
    """
    return fvg.size_atr >= 0.6
