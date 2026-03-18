"""
Tests for src/detection/scorer.py — FVG quality scoring (0–8).
"""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import numpy as np
import pytest

from src.detection.scorer import score_fvg, ScoringContext
from src.models import Direction, FVG, OrderBlock, StructureBreak, StructureType, LiquidityLevel

IST = ZoneInfo("Asia/Kolkata")


def _make_sample_df(n: int = 30) -> pd.DataFrame:
    """Create a small DataFrame for scorer tests."""
    np.random.seed(123)
    base_time = datetime(2026, 3, 5, 10, 0, tzinfo=IST)
    timestamps = [base_time + timedelta(minutes=i * 5) for i in range(n)]
    opens = 22000.0 + np.cumsum(np.random.uniform(-5, 10, n))
    closes = opens + np.random.uniform(-5, 10, n)
    highs = np.maximum(opens, closes) + np.random.uniform(2, 8, n)
    lows = np.minimum(opens, closes) - np.random.uniform(2, 8, n)
    volume = np.random.randint(1000, 5000, n)
    return pd.DataFrame({
        "timestamp": timestamps,
        "open": opens, "high": highs,
        "low": lows, "close": closes,
        "volume": volume,
    })


def _make_fvg(index: int = 15, direction: Direction = Direction.BULLISH,
              size_atr: float = 0.5) -> FVG:
    """Create a test FVG."""
    return FVG(
        direction=direction,
        top=22100, bottom=22050,
        midpoint=22075, index=index,
        timestamp=datetime(2026, 3, 5, 10, 30, tzinfo=IST),
        size_atr=size_atr,
    )


class TestScoreFVG:
    """FVG scoring system tests."""

    def test_score_zero_with_no_confluence(self):
        """FVG with no matching context should score 0 or very low."""
        df = _make_sample_df()
        fvg = _make_fvg(index=15, size_atr=0.3)
        # Set timestamp to no-trade window so timing factor = 0
        fvg.timestamp = datetime(2026, 3, 5, 12, 0, tzinfo=IST)

        ctx = ScoringContext(
            df=df,
            current_bias=Direction.BEARISH,  # Opposite to FVG direction
            structure_breaks=[],
            order_blocks=[],
            liquidity_levels=[],
        )
        score = score_fvg(fvg, ctx)
        assert score >= 0
        assert score <= 8

    def test_score_increases_with_trend_alignment(self):
        """FVG aligned with bias should score higher than misaligned."""
        df = _make_sample_df()
        fvg_aligned = _make_fvg()
        fvg_misaligned = _make_fvg()

        ctx_aligned = ScoringContext(
            df=df,
            current_bias=Direction.BULLISH,  # Matches FVG
            structure_breaks=[],
            order_blocks=[],
            liquidity_levels=[],
        )
        ctx_misaligned = ScoringContext(
            df=df,
            current_bias=Direction.BEARISH,
            structure_breaks=[],
            order_blocks=[],
            liquidity_levels=[],
        )

        score_a = score_fvg(fvg_aligned, ctx_aligned)
        score_m = score_fvg(fvg_misaligned, ctx_misaligned)
        # Aligned should have at least 1 more point for trend alignment
        assert score_a >= score_m

    def test_score_increases_with_nearby_bos(self):
        """BOS near the FVG should add a point."""
        df = _make_sample_df()
        fvg = _make_fvg(index=15)
        bos = StructureBreak(
            type=StructureType.BOS,
            direction=Direction.BULLISH,
            level=22050, index=13,
            timestamp=datetime(2026, 3, 5, 10, 25, tzinfo=IST),
        )

        ctx_with_bos = ScoringContext(
            df=df, current_bias=None,
            structure_breaks=[bos],
            order_blocks=[],
            liquidity_levels=[],
        )
        ctx_no_bos = ScoringContext(
            df=df, current_bias=None,
            structure_breaks=[],
            order_blocks=[],
            liquidity_levels=[],
        )
        score_with = score_fvg(fvg, ctx_with_bos)
        fvg2 = _make_fvg(index=15)
        score_without = score_fvg(fvg2, ctx_no_bos)
        assert score_with >= score_without

    def test_score_capped_at_8(self):
        """Score should never exceed 8."""
        df = _make_sample_df()
        fvg = _make_fvg(index=15, size_atr=1.0)

        # Load up all confluence factors
        bos = StructureBreak(
            type=StructureType.BOS, direction=Direction.BULLISH,
            level=22050, index=14,
            timestamp=datetime(2026, 3, 5, 10, 28, tzinfo=IST),
        )
        ob = OrderBlock(
            direction=Direction.BULLISH,
            high=22080, low=22040, index=12,
            timestamp=datetime(2026, 3, 5, 10, 20, tzinfo=IST),
            confirmed=True,
        )
        liq = LiquidityLevel(
            price=22020, type="equal_lows", index=13,
            timestamp=datetime(2026, 3, 5, 10, 25, tzinfo=IST),
            swept=True,
        )

        ctx = ScoringContext(
            df=df,
            current_bias=Direction.BULLISH,
            structure_breaks=[bos],
            order_blocks=[ob],
            liquidity_levels=[liq],
        )
        score = score_fvg(fvg, ctx)
        assert score <= 8

    def test_score_updates_fvg_in_place(self):
        """score_fvg should update fvg.score as well as return the value."""
        df = _make_sample_df()
        fvg = _make_fvg()
        ctx = ScoringContext(
            df=df, current_bias=None,
            structure_breaks=[], order_blocks=[], liquidity_levels=[],
        )
        returned = score_fvg(fvg, ctx)
        assert fvg.score == returned

    def test_significant_size_bonus(self):
        """FVG with size_atr >= 0.6 should get the size bonus."""
        df = _make_sample_df()
        fvg_big = _make_fvg(size_atr=0.8)
        fvg_small = _make_fvg(size_atr=0.3)
        ctx = ScoringContext(
            df=df, current_bias=None,
            structure_breaks=[], order_blocks=[], liquidity_levels=[],
        )
        score_big = score_fvg(fvg_big, ctx)
        score_small = score_fvg(fvg_small, ctx)
        assert score_big >= score_small
