"""
Tests for src/detection/order_block.py — Order Block detection.
"""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from src.detection.swings import detect_swings
from src.detection.structure import detect_structure_breaks
from src.detection.order_block import (
    detect_order_blocks,
    is_price_in_ob,
    fvg_overlaps_ob,
)
from src.models import Direction, OrderBlock, StructureBreak, StructureType

IST = ZoneInfo("Asia/Kolkata")


class TestDetectOrderBlocks:
    """Order Block detection tests."""

    def test_returns_list(self, sample_df):
        swings = detect_swings(sample_df, lookback=3)
        breaks = detect_structure_breaks(sample_df, swings)
        obs = detect_order_blocks(sample_df, breaks)
        assert isinstance(obs, list)

    def test_all_obs_are_confirmed(self, sample_df):
        swings = detect_swings(sample_df, lookback=3)
        breaks = detect_structure_breaks(sample_df, swings)
        obs = detect_order_blocks(sample_df, breaks)
        for ob in obs:
            assert ob.confirmed is True

    def test_empty_bos_returns_empty(self, sample_df):
        obs = detect_order_blocks(sample_df, [])
        assert obs == []

    def test_empty_df_returns_empty(self):
        import pandas as pd
        df = pd.DataFrame()
        bos = [StructureBreak(
            type=StructureType.BOS,
            direction=Direction.BULLISH,
            level=22000,
            index=10,
            timestamp=datetime(2026, 3, 5, tzinfo=IST),
        )]
        obs = detect_order_blocks(df, bos)
        assert obs == []

    def test_ob_has_valid_boundaries(self, sample_df):
        swings = detect_swings(sample_df, lookback=3)
        breaks = detect_structure_breaks(sample_df, swings)
        obs = detect_order_blocks(sample_df, breaks)
        for ob in obs:
            assert ob.high >= ob.low

    def test_sorted_by_index(self, sample_df):
        swings = detect_swings(sample_df, lookback=3)
        breaks = detect_structure_breaks(sample_df, swings)
        obs = detect_order_blocks(sample_df, breaks)
        indices = [ob.index for ob in obs]
        assert indices == sorted(indices)


class TestIsPriceInOB:
    """Price-in-OB zone check."""

    def test_price_inside_ob(self):
        ob = OrderBlock(
            direction=Direction.BULLISH,
            high=22050, low=22000,
            index=5,
            timestamp=datetime(2026, 3, 5, tzinfo=IST),
            confirmed=True,
        )
        assert is_price_in_ob(22025, ob) is True

    def test_price_outside_ob(self):
        ob = OrderBlock(
            direction=Direction.BULLISH,
            high=22050, low=22000,
            index=5,
            timestamp=datetime(2026, 3, 5, tzinfo=IST),
            confirmed=True,
        )
        assert is_price_in_ob(22100, ob) is False

    def test_price_at_boundary(self):
        ob = OrderBlock(
            direction=Direction.BULLISH,
            high=22050, low=22000,
            index=5,
            timestamp=datetime(2026, 3, 5, tzinfo=IST),
            confirmed=True,
        )
        assert is_price_in_ob(22050, ob) is True
        assert is_price_in_ob(22000, ob) is True


class TestFVGOverlapsOB:
    """FVG-OB overlap detection."""

    def test_overlapping_zones(self):
        ob = OrderBlock(
            direction=Direction.BULLISH,
            high=22060, low=22040,
            index=5,
            timestamp=datetime(2026, 3, 5, tzinfo=IST),
        )
        assert fvg_overlaps_ob(22070, 22050, ob) is True

    def test_non_overlapping_zones(self):
        ob = OrderBlock(
            direction=Direction.BULLISH,
            high=22060, low=22040,
            index=5,
            timestamp=datetime(2026, 3, 5, tzinfo=IST),
        )
        assert fvg_overlaps_ob(22100, 22080, ob) is False

    def test_exactly_touching_zones(self):
        ob = OrderBlock(
            direction=Direction.BULLISH,
            high=22060, low=22040,
            index=5,
            timestamp=datetime(2026, 3, 5, tzinfo=IST),
        )
        # FVG bottom touches OB high
        assert fvg_overlaps_ob(22080, 22060, ob) is True
