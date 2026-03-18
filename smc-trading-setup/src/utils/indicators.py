"""
Technical indicator utilities.

Thin wrappers providing ATR, EMA, and volume analysis.
Uses pandas for vectorized calculations.
"""

import pandas as pd
import numpy as np


def calculate_atr(
    df: pd.DataFrame,
    period: int = 14,
) -> pd.Series:
    """
    Calculate Average True Range (ATR).

    ATR measures market volatility. Used throughout the system for:
    - FVG size significance filtering (gap must be > 0.3 ATR)
    - Equal highs/lows tolerance (within 0.1 ATR)
    - Displacement validation

    Args:
        df: OHLCV DataFrame with 'high', 'low', 'close' columns.
        period: Lookback period for the moving average (default 14).

    Returns:
        Series of ATR values, same length as input.
    """
    high = df["high"]
    low = df["low"]
    close = df["close"]

    # True Range = max(H-L, |H-prevC|, |L-prevC|)
    prev_close = close.shift(1)
    tr1 = high - low
    tr2 = (high - prev_close).abs()
    tr3 = (low - prev_close).abs()
    true_range = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)

    # Wilder's smoothing (RMA) — same as EMA with alpha = 1/period
    atr = true_range.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()

    return atr


def calculate_ema(
    series: pd.Series,
    period: int,
) -> pd.Series:
    """
    Calculate Exponential Moving Average.

    Args:
        series: Price series (typically close prices).
        period: EMA period.

    Returns:
        Series of EMA values.
    """
    return series.ewm(span=period, adjust=False).mean()


def calculate_sma(
    series: pd.Series,
    period: int,
) -> pd.Series:
    """
    Calculate Simple Moving Average.

    Args:
        series: Price series.
        period: SMA period.

    Returns:
        Series of SMA values.
    """
    return series.rolling(window=period).mean()


def calculate_body_size(df: pd.DataFrame) -> pd.Series:
    """
    Calculate the absolute body size of each candle.

    Body size = |close - open|. Used for displacement validation —
    a valid FVG requires an impulse candle with body > 2x average body.

    Args:
        df: OHLCV DataFrame with 'open' and 'close' columns.

    Returns:
        Series of absolute body sizes.
    """
    return (df["close"] - df["open"]).abs()


def calculate_average_body(
    df: pd.DataFrame,
    period: int = 20,
) -> pd.Series:
    """
    Calculate the rolling average body size.

    Used as the baseline for displacement validation.

    Args:
        df: OHLCV DataFrame.
        period: Lookback period for the average.

    Returns:
        Series of average body sizes.
    """
    return calculate_body_size(df).rolling(window=period).mean()


def calculate_volume_ratio(
    df: pd.DataFrame,
    period: int = 20,
) -> pd.Series:
    """
    Calculate volume relative to its moving average.

    A ratio > 1.0 means above-average volume. Used in FVG scoring —
    FVGs formed with high volume are more significant.

    Args:
        df: OHLCV DataFrame with 'volume' column.
        period: Lookback period for average volume.

    Returns:
        Series of volume ratios (current / average).
    """
    avg_volume = df["volume"].rolling(window=period).mean()
    return df["volume"] / avg_volume


def is_bullish_candle(df: pd.DataFrame) -> pd.Series:
    """
    Check if each candle is bullish (close > open).

    Args:
        df: OHLCV DataFrame.

    Returns:
        Boolean Series — True for bullish candles.
    """
    return df["close"] > df["open"]


def is_bearish_candle(df: pd.DataFrame) -> pd.Series:
    """
    Check if each candle is bearish (close < open).

    Args:
        df: OHLCV DataFrame.

    Returns:
        Boolean Series — True for bearish candles.
    """
    return df["close"] < df["open"]
