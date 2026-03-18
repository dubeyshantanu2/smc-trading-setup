"""
Detection Module — public API.

Exposes all pattern detection functions for the SMC trading engine:
swing points, FVGs, market structure, order blocks, liquidity, and scoring.
"""

from src.detection.swings import (
    detect_swings,
    get_swing_highs,
    get_swing_lows,
    get_latest_swing,
)
from src.detection.fvg import (
    detect_fvg,
    filter_unfilled_fvgs,
    get_active_fvgs,
)
from src.detection.structure import (
    detect_structure_breaks,
    detect_bos,
    detect_choch,
    get_current_bias,
)
from src.detection.order_block import (
    detect_order_blocks,
    is_price_in_ob,
    fvg_overlaps_ob,
)
from src.detection.liquidity import (
    detect_liquidity_levels,
    detect_sweeps,
    was_liquidity_swept_before_fvg,
)
from src.detection.scorer import (
    score_fvg,
    ScoringContext,
)

__all__ = [
    # Swings
    "detect_swings",
    "get_swing_highs",
    "get_swing_lows",
    "get_latest_swing",
    # FVG
    "detect_fvg",
    "filter_unfilled_fvgs",
    "get_active_fvgs",
    # Structure
    "detect_structure_breaks",
    "detect_bos",
    "detect_choch",
    "get_current_bias",
    # Order Block
    "detect_order_blocks",
    "is_price_in_ob",
    "fvg_overlaps_ob",
    # Liquidity
    "detect_liquidity_levels",
    "detect_sweeps",
    "was_liquidity_swept_before_fvg",
    # Scorer
    "score_fvg",
    "ScoringContext",
]
