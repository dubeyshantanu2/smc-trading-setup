"""
Trade signal generation.

Combines multi-TF analysis with risk management to produce
complete trade signals with entry, SL, and TP1/TP2/TP3.
"""

from datetime import datetime

import pandas as pd
import structlog

from src.models import Direction, FVG, Signal, SignalStatus
from src.config import V1_CONFIG
from src.strategy.multi_tf import analyze_htf, check_ltf_confirmation
from src.strategy.risk import (
    calculate_stop_loss,
    calculate_targets,
    calculate_risk_reward,
    meets_minimum_rr,
)
from src.utils.session import is_no_trade_window, now_ist

logger = structlog.get_logger(__name__)


def generate_signals(
    df_htf: pd.DataFrame,
    df_ltf: pd.DataFrame,
    min_score: int = 4,
) -> list[Signal]:
    """
    Run the complete signal generation pipeline.

    Steps:
    1. Analyze HTF for bias, FVGs, structure, liquidity.
    2. Score each active FVG.
    3. Check LTF for entry confirmation on each qualifying FVG.
    4. Calculate SL and targets.
    5. Filter by minimum R:R.
    6. Output complete Signal objects.

    Args:
        df_htf: Higher timeframe OHLCV data (e.g., 1H).
        df_ltf: Lower timeframe OHLCV data (e.g., 5m).
        min_score: Minimum FVG quality score (default 4/8).

    Returns:
        List of generated Signal objects (may be empty if no setups qualify).
    """
    # Check no-trade window
    current_time = now_ist()
    if is_no_trade_window(current_time):
        logger.info("in_no_trade_window", time=current_time.isoformat())
        return []

    # Step 1: HTF analysis
    htf_result = analyze_htf(df_htf)
    active_fvgs = htf_result["fvgs"]
    htf_bias = htf_result["bias"]

    if not active_fvgs:
        logger.info("no_active_fvgs")
        return []

    signals: list[Signal] = []

    # Step 2-3: Check each FVG for LTF confirmation
    for fvg in active_fvgs:
        if fvg.used or fvg.score < min_score:
            continue

        confirmation = check_ltf_confirmation(
            df_ltf=df_ltf,
            htf_fvg=fvg,
            htf_bias=htf_bias,
            min_score=min_score,
        )

        if confirmation is None:
            continue

        # Step 4: Calculate risk levels
        entry = confirmation["entry_price"]
        sl = calculate_stop_loss(
            fvg_top=fvg.top,
            fvg_bottom=fvg.bottom,
            direction=fvg.direction,
        )

        # Step 5: Check minimum R:R
        if not meets_minimum_rr(entry, sl, fvg.direction):
            logger.debug(
                "rr_below_minimum",
                entry=entry,
                sl=sl,
                direction=fvg.direction.value,
            )
            continue

        tp1, tp2, tp3 = calculate_targets(entry, sl, fvg.direction)
        rr = calculate_risk_reward(entry, sl, tp3)

        # Step 6: Create signal
        signal = Signal(
            direction=fvg.direction,
            entry=entry,
            stop_loss=sl,
            tp1=tp1,
            tp2=tp2,
            tp3=tp3,
            risk_reward=rr,
            score=fvg.score,
            htf_fvg=fvg,
            ltf_trigger=confirmation["ltf_trigger"],
            timestamp=current_time,
            instrument=V1_CONFIG["instrument"],
            tf_pair=f"{V1_CONFIG['htf_interval']}m→{V1_CONFIG['ltf_interval']}m",
            status=SignalStatus.PENDING,
        )

        signals.append(signal)

        # Mark FVG as used (single-use lifecycle)
        if V1_CONFIG["fvg_single_use"]:
            fvg.used = True

        logger.info(
            "signal_generated",
            direction=signal.direction.value,
            entry=signal.entry,
            sl=signal.stop_loss,
            tp1=signal.tp1,
            tp2=signal.tp2,
            tp3=signal.tp3,
            rr=signal.risk_reward,
            score=signal.score,
        )

    return signals
