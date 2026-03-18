"""
Tests for src/utils/indicators.py — ATR, EMA, SMA, body size, volume ratio.
"""

import pandas as pd
import numpy as np
import pytest

from src.utils.indicators import (
    calculate_atr,
    calculate_ema,
    calculate_sma,
    calculate_body_size,
    calculate_average_body,
    calculate_volume_ratio,
    is_bullish_candle,
    is_bearish_candle,
)


class TestCalculateATR:
    """ATR calculation tests."""

    def test_atr_returns_series_of_correct_length(self, sample_df):
        atr = calculate_atr(sample_df)
        assert isinstance(atr, pd.Series)
        assert len(atr) == len(sample_df)

    def test_atr_warmup_period_produces_nan(self, minimal_df):
        """First (period-1) values should be NaN with default period=14."""
        atr = calculate_atr(minimal_df, period=14)
        # With only 3 rows and period=14, all should be NaN
        assert atr.isna().all()

    def test_atr_is_positive(self, sample_df):
        atr = calculate_atr(sample_df)
        valid = atr.dropna()
        assert (valid > 0).all()

    def test_atr_custom_period(self, sample_df):
        atr_5 = calculate_atr(sample_df, period=5)
        atr_14 = calculate_atr(sample_df, period=14)
        # Both should be valid but may differ
        assert not atr_5.equals(atr_14)


class TestCalculateEMA:
    """EMA tests."""

    def test_ema_returns_series(self, sample_df):
        ema = calculate_ema(sample_df["close"], period=10)
        assert isinstance(ema, pd.Series)
        assert len(ema) == len(sample_df)

    def test_ema_converges_toward_mean(self, sample_df):
        """EMA should be somewhat close to SMA for large periods."""
        ema_20 = calculate_ema(sample_df["close"], period=20)
        sma_20 = calculate_sma(sample_df["close"], period=20)
        # At the last value, EMA and SMA should be in the same ballpark
        valid_ema = ema_20.dropna().iloc[-1]
        valid_sma = sma_20.dropna().iloc[-1]
        # Within 5% of each other
        assert abs(valid_ema - valid_sma) / valid_sma < 0.05


class TestCalculateSMA:
    """SMA tests."""

    def test_sma_matches_manual(self):
        series = pd.Series([10.0, 20.0, 30.0, 40.0, 50.0])
        sma_3 = calculate_sma(series, period=3)
        # SMA(3) at index 2 = (10+20+30)/3 = 20
        assert sma_3.iloc[2] == pytest.approx(20.0)
        # SMA(3) at index 4 = (30+40+50)/3 = 40
        assert sma_3.iloc[4] == pytest.approx(40.0)


class TestBodySize:
    """Body size and average body tests."""

    def test_body_size_is_absolute(self, sample_df):
        body = calculate_body_size(sample_df)
        assert (body >= 0).all()

    def test_body_size_equals_abs_close_minus_open(self, minimal_df):
        body = calculate_body_size(minimal_df)
        expected = (minimal_df["close"] - minimal_df["open"]).abs()
        pd.testing.assert_series_equal(body, expected)

    def test_average_body_is_rolling_mean(self, sample_df):
        avg = calculate_average_body(sample_df, period=5)
        body = calculate_body_size(sample_df)
        expected = body.rolling(window=5).mean()
        pd.testing.assert_series_equal(avg, expected)


class TestVolumeRatio:
    """Volume ratio tests."""

    def test_ratio_above_one_for_high_volume(self, sample_df):
        ratio = calculate_volume_ratio(sample_df, period=20)
        # The impulse candle (index 20) has volume=15000, should be > 1.0
        impulse_ratio = ratio.iloc[20]
        if not pd.isna(impulse_ratio):
            assert impulse_ratio > 1.0


class TestCandleDirection:
    """Bullish/bearish candle tests."""

    def test_bullish_when_close_above_open(self):
        df = pd.DataFrame({
            "open": [100.0, 110.0],
            "close": [110.0, 105.0],
        })
        result = is_bullish_candle(df)
        assert result.iloc[0] is np.True_
        assert result.iloc[1] is np.False_

    def test_bearish_when_close_below_open(self):
        df = pd.DataFrame({
            "open": [100.0, 110.0],
            "close": [95.0, 115.0],
        })
        result = is_bearish_candle(df)
        assert result.iloc[0] is np.True_
        assert result.iloc[1] is np.False_
