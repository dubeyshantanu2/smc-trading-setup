"""
Tests for src/detection/swings.py — fractal swing detection.
"""

import pandas as pd
import pytest

from src.detection.swings import (
    detect_swings,
    get_swing_highs,
    get_swing_lows,
    get_latest_swing,
)
from src.models import SwingPoint


class TestDetectSwings:
    """Fractal swing detection tests."""

    def test_returns_list_of_swing_points(self, sample_df):
        swings = detect_swings(sample_df, lookback=3)
        assert isinstance(swings, list)
        assert all(isinstance(s, SwingPoint) for s in swings)

    def test_detects_swing_highs_and_lows(self, sample_df):
        swings = detect_swings(sample_df, lookback=3)
        highs = [s for s in swings if s.type == "high"]
        lows = [s for s in swings if s.type == "low"]
        # Should find at least one of each in the synthetic data
        assert len(highs) > 0
        assert len(lows) > 0

    def test_sorted_by_index(self, sample_df):
        swings = detect_swings(sample_df, lookback=3)
        indices = [s.index for s in swings]
        assert indices == sorted(indices)

    def test_empty_for_short_df(self, minimal_df):
        """DataFrame shorter than 2*lookback+1 should return empty."""
        swings = detect_swings(minimal_df, lookback=5)
        assert swings == []

    def test_tighter_lookback_finds_more_swings(self, sample_df):
        swings_3 = detect_swings(sample_df, lookback=3)
        swings_5 = detect_swings(sample_df, lookback=5)
        # Tighter lookback should find at least as many swings
        assert len(swings_3) >= len(swings_5)

    def test_swing_high_is_local_maximum(self, sample_df):
        """Each detected swing high should be the max in its window."""
        swings = detect_swings(sample_df, lookback=3)
        highs_arr = sample_df["high"].values
        for s in swings:
            if s.type == "high":
                window = highs_arr[s.index - 3: s.index + 4]
                assert highs_arr[s.index] == window.max()


class TestSwingFilters:
    """Tests for swing filtering helpers."""

    def test_get_swing_highs(self, sample_df):
        swings = detect_swings(sample_df, lookback=3)
        highs = get_swing_highs(swings)
        assert all(s.type == "high" for s in highs)

    def test_get_swing_lows(self, sample_df):
        swings = detect_swings(sample_df, lookback=3)
        lows = get_swing_lows(swings)
        assert all(s.type == "low" for s in lows)

    def test_get_latest_swing_returns_most_recent(self, sample_df):
        swings = detect_swings(sample_df, lookback=3)
        highs = get_swing_highs(swings)
        if highs:
            latest = get_latest_swing(swings, "high")
            assert latest is not None
            assert latest.index == highs[-1].index

    def test_get_latest_swing_with_before_index(self, sample_df):
        swings = detect_swings(sample_df, lookback=3)
        latest = get_latest_swing(swings, "high", before_index=15)
        if latest:
            assert latest.index < 15

    def test_get_latest_swing_returns_none_if_empty(self):
        result = get_latest_swing([], "high")
        assert result is None
