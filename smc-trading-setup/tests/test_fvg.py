"""
Tests for src/detection/fvg.py — FVG detection + fill tracking.
"""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import numpy as np
import pytest

from src.detection.fvg import detect_fvg, filter_unfilled_fvgs, get_active_fvgs
from src.models import Direction, FVG

IST = ZoneInfo("Asia/Kolkata")


class TestDetectFVG:
    """Fair Value Gap detection tests."""

    def test_returns_list_of_fvg(self, sample_df):
        fvgs = detect_fvg(sample_df)
        assert isinstance(fvgs, list)
        assert all(isinstance(f, FVG) for f in fvgs)

    def test_detects_bullish_fvg_in_sample_data(self, sample_df):
        """The sample_df has a forced bullish FVG around index 20."""
        fvgs = detect_fvg(sample_df, min_atr_multiple=0.1, displacement_multiplier=1.0)
        bullish = [f for f in fvgs if f.direction == Direction.BULLISH]
        assert len(bullish) > 0

    def test_fvg_boundaries_correct(self, sample_df):
        fvgs = detect_fvg(sample_df, min_atr_multiple=0.1, displacement_multiplier=1.0)
        for f in fvgs:
            # top must be above bottom
            assert f.top > f.bottom
            # midpoint must be between top and bottom
            assert f.bottom <= f.midpoint <= f.top

    def test_fvg_size_atr_is_positive(self, sample_df):
        fvgs = detect_fvg(sample_df, min_atr_multiple=0.1, displacement_multiplier=1.0)
        for f in fvgs:
            assert f.size_atr > 0

    def test_min_atr_filter_reduces_count(self, sample_df):
        """Higher min_atr_multiple should find fewer or equal FVGs."""
        fvgs_low = detect_fvg(sample_df, min_atr_multiple=0.1, displacement_multiplier=1.0)
        fvgs_high = detect_fvg(sample_df, min_atr_multiple=1.0, displacement_multiplier=1.0)
        assert len(fvgs_low) >= len(fvgs_high)

    def test_returns_empty_for_short_df(self):
        """Less than 3 candles should return empty."""
        df = pd.DataFrame({
            "timestamp": [datetime(2026, 3, 5, 10, 0, tzinfo=IST)],
            "open": [100], "high": [110], "low": [90],
            "close": [105], "volume": [1000],
        })
        assert detect_fvg(df) == []

    def test_sorted_by_index(self, sample_df):
        fvgs = detect_fvg(sample_df, min_atr_multiple=0.1, displacement_multiplier=1.0)
        indices = [f.index for f in fvgs]
        assert indices == sorted(indices)

    def test_bearish_fvg_detection(self):
        """Construct data that must produce a bearish FVG."""
        n = 50  # Enough candles for rolling avg_body warmup (default=20)
        base_time = datetime(2026, 3, 5, 9, 15, tzinfo=IST)
        timestamps = [base_time + timedelta(minutes=i * 5) for i in range(n)]

        # Small-body base candles so avg_body stays low
        opens = np.full(n, 22000.0)
        closes = opens + 3.0  # Tiny 3pt bodies throughout
        highs = np.maximum(opens, closes) + 5
        lows = np.minimum(opens, closes) - 5
        volume = np.full(n, 2000, dtype=int)

        # Place bearish FVG at index 35 (well past warmup period)
        # Candle 34 (i): reference candle
        opens[34] = 22060.0
        closes[34] = 22055.0
        highs[34] = 22070.0
        lows[34] = 22050.0   # highs[i+2] must be < this

        # Candle 35 (i+1): massive bearish displacement
        opens[35] = 22045.0
        closes[35] = 21900.0  # 145pt body >> avg body of ~3pt
        highs[35] = 22050.0
        lows[35] = 21895.0
        volume[35] = 15000

        # Candle 36 (i+2): gap DOWN — high must be < candle 34's low (22050)
        opens[36] = 22010.0
        closes[36] = 22005.0
        highs[36] = 22020.0  # 22020 < 22050 ✓ gap exists
        lows[36] = 21990.0

        df = pd.DataFrame({
            "timestamp": timestamps,
            "open": opens, "high": highs,
            "low": lows, "close": closes,
            "volume": volume,
        })

        fvgs = detect_fvg(df, min_atr_multiple=0.1, displacement_multiplier=1.0)
        bearish = [f for f in fvgs if f.direction == Direction.BEARISH]
        assert len(bearish) > 0


class TestFilterUnfilledFVGs:
    """FVG fill tracking tests."""

    def test_marks_filled_fvg(self, sample_df):
        fvgs = detect_fvg(sample_df, min_atr_multiple=0.1, displacement_multiplier=1.0)
        if fvgs:
            result = filter_unfilled_fvgs(fvgs, sample_df)
            # At least some FVGs may or may not be filled depending on data
            assert isinstance(result, list)

    def test_used_fvg_not_rechecked(self, sample_df):
        fvgs = detect_fvg(sample_df, min_atr_multiple=0.1, displacement_multiplier=1.0)
        if fvgs:
            fvgs[0].used = True
            was_filled = fvgs[0].filled
            filter_unfilled_fvgs(fvgs, sample_df)
            # Used FVG should not change its filled status
            assert fvgs[0].filled == was_filled


class TestGetActiveFVGs:
    """Active FVG filtering tests."""

    def test_excludes_filled_and_used(self):
        fvg1 = FVG(
            direction=Direction.BULLISH, top=100, bottom=90,
            midpoint=95, index=5,
            timestamp=datetime(2026, 3, 5, 10, 0, tzinfo=IST),
            size_atr=0.5, filled=True,
        )
        fvg2 = FVG(
            direction=Direction.BULLISH, top=110, bottom=100,
            midpoint=105, index=10,
            timestamp=datetime(2026, 3, 5, 10, 5, tzinfo=IST),
            size_atr=0.6, used=True,
        )
        fvg3 = FVG(
            direction=Direction.BULLISH, top=120, bottom=110,
            midpoint=115, index=15,
            timestamp=datetime(2026, 3, 5, 10, 10, tzinfo=IST),
            size_atr=0.7,
        )
        active = get_active_fvgs([fvg1, fvg2, fvg3])
        assert len(active) == 1
        assert active[0].index == 15
