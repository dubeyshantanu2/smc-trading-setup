"""
Multi-timeframe coordinator.

Implements the core ICT strategy:
1. Analyze HTF (1H) to determine market bias and identify FVG zones.
2. When price reaches an HTF FVG, drop to LTF (5m) for entry confirmation.
3. LTF confirmation requires a CHoCH or BOS in the FVG direction.
"""

from typing import Optional

import pandas as pd
import structlog

from src.models import (
    Direction,
    FVG,
    Signal,
    StructureBreak,
    StructureType,
)
from src.detection.swings import detect_swings
from src.detection.fvg import detect_fvg, filter_unfilled_fvgs, get_active_fvgs
from src.detection.structure import detect_structure_breaks, get_current_bias
from src.detection.order_block import detect_order_blocks
from src.detection.liquidity import detect_liquidity_levels, detect_sweeps
from src.detection.scorer import ScoringContext, score_fvg
from src.strategy.risk import calculate_targets

logger = structlog.get_logger(__name__)


def analyze_htf(df_htf: pd.DataFrame) -> dict:
    """
    Run the full detection pipeline on higher-timeframe data.

    Returns a dict with all detected structures:
    - bias: current market direction
    - fvgs: list of active (unfilled, unused) FVGs
    - swings: detected swing points
    - breaks: BOS/CHoCH events
    - order_blocks: confirmed OBs
    - liquidity_levels: equal H/L + sweeps

    Args:
        df_htf: HTF OHLCV DataFrame (e.g., 1H candles).

    Returns:
        Dict with all detection outputs.
    """
    # Run detection pipeline
    swings = detect_swings(df_htf)
    breaks = detect_structure_breaks(df_htf, swings)
    fvgs = detect_fvg(df_htf)
    order_blocks = detect_order_blocks(df_htf, breaks)
    liquidity = detect_liquidity_levels(df_htf, swings)
    liquidity = detect_sweeps(df_htf, liquidity)

    # Mark filled FVGs
    fvgs = filter_unfilled_fvgs(fvgs, df_htf)
    active_fvgs = get_active_fvgs(fvgs)

    # Score each active FVG
    bias = get_current_bias(breaks)
    scoring_ctx = ScoringContext(
        df=df_htf,
        current_bias=bias,
        structure_breaks=breaks,
        order_blocks=order_blocks,
        liquidity_levels=liquidity,
    )

    for fvg in active_fvgs:
        score_fvg(fvg, scoring_ctx)

    logger.info(
        "htf_analysis_complete",
        bias=bias.value if bias else "unknown",
        active_fvgs=len(active_fvgs),
        structure_breaks=len(breaks),
        order_blocks=len(order_blocks),
    )

    return {
        "bias": bias,
        "fvgs": active_fvgs,
        "all_fvgs": fvgs,
        "swings": swings,
        "breaks": breaks,
        "order_blocks": order_blocks,
        "liquidity_levels": liquidity,
    }


def check_ltf_confirmation(
    df_ltf: pd.DataFrame,
    htf_fvg: FVG,
    htf_bias: Optional[Direction],
    min_score: int = 4,
) -> Optional[dict]:
    """
    Check if LTF price action confirms an entry at an HTF FVG.

    Confirmation requires:
    1. Current LTF price is within the HTF FVG zone.
    2. LTF shows a CHoCH or BOS in the same direction as the FVG.
    3. FVG quality score meets the minimum threshold.

    Args:
        df_ltf: LTF OHLCV DataFrame (e.g., 5m candles).
        htf_fvg: The HTF FVG zone to check.
        htf_bias: Current HTF market direction.
        min_score: Minimum FVG score to generate a signal (default 4/8).

    Returns:
        Dict with confirmation details if confirmed, None otherwise.
        Includes the confirming structure break for signal generation.
    """
    if htf_fvg.used or htf_fvg.filled:
        return None

    if htf_fvg.score < min_score:
        logger.debug(
            "fvg_score_too_low",
            score=htf_fvg.score,
            min_score=min_score,
        )
        return None

    if df_ltf.empty:
        return None

    # Check if current price is in the FVG zone
    latest_close = df_ltf["close"].iloc[-1]
    latest_low = df_ltf["low"].iloc[-1]
    latest_high = df_ltf["high"].iloc[-1]

    price_in_zone = False
    if htf_fvg.direction == Direction.BULLISH:
        # For bullish FVG: price should have tapped down into the zone
        price_in_zone = latest_low <= htf_fvg.top and latest_close >= htf_fvg.bottom
    else:
        # For bearish FVG: price should have risen into the zone
        price_in_zone = latest_high >= htf_fvg.bottom and latest_close <= htf_fvg.top

    if not price_in_zone:
        return None

    # Run LTF detection for structure confirmation
    ltf_swings = detect_swings(df_ltf, lookback=3)  # Tighter lookback for LTF
    ltf_breaks = detect_structure_breaks(df_ltf, ltf_swings)

    # Look for a confirming break in the FVG direction (recent candles only)
    recent_window = min(20, len(df_ltf))  # Last 20 LTF candles
    confirming_break = None

    for b in reversed(ltf_breaks):
        if b.index < len(df_ltf) - recent_window:
            break

        if b.direction == htf_fvg.direction:
            confirming_break = b
            break

    if confirming_break is None:
        return None

    logger.info(
        "ltf_confirmation_found",
        fvg_direction=htf_fvg.direction.value,
        fvg_score=htf_fvg.score,
        break_type=confirming_break.type.value,
        break_level=confirming_break.level,
    )

    return {
        "htf_fvg": htf_fvg,
        "ltf_trigger": confirming_break,
        "entry_price": latest_close,
        "fvg_midpoint": htf_fvg.midpoint,
    }
