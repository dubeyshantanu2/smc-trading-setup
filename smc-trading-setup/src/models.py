"""
Core data models for the SMC Trading Setup.

All dataclasses representing market structures, patterns, and trade signals.
These types are used throughout the detection, strategy, and runner modules.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class Direction(Enum):
    """Market direction — bullish or bearish."""
    BULLISH = "bullish"
    BEARISH = "bearish"


class StructureType(Enum):
    """Type of market structure break."""
    BOS = "bos"      # Break of Structure — trend continuation
    CHOCH = "choch"  # Change of Character — first reversal signal


class SignalStatus(Enum):
    """Lifecycle status of a trade signal."""
    PENDING = "pending"    # Signal generated, not yet acted upon
    ACTIVE = "active"      # Signal sent to output
    EXPIRED = "expired"    # Signal expired (session ended / price moved away)
    FILLED = "filled"      # Entry price was hit


# ---------------------------------------------------------------------------
# Market Data
# ---------------------------------------------------------------------------

@dataclass
class Candle:
    """
    Single OHLCV candle bar.

    Attributes:
        timestamp: Candle open time in IST (timezone-aware).
        open: Opening price.
        high: Highest price during the candle.
        low: Lowest price during the candle.
        close: Closing price.
        volume: Number of contracts/shares traded.
    """
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: int


# ---------------------------------------------------------------------------
# Market Structure
# ---------------------------------------------------------------------------

@dataclass
class SwingPoint:
    """
    A fractal-based swing high or swing low.

    Detected when a candle's high (or low) is the extreme
    within ±lookback candles.

    Attributes:
        index: Position in the DataFrame where the swing was found.
        price: The price level of the swing point.
        type: Either "high" or "low".
        timestamp: When the swing point occurred.
    """
    index: int
    price: float
    type: str               # "high" or "low"
    timestamp: datetime


@dataclass
class StructureBreak:
    """
    A Break of Structure (BOS) or Change of Character (CHoCH).

    BOS confirms the current trend direction.
    CHoCH signals a potential reversal (first break against the trend).

    Attributes:
        type: BOS or CHoCH.
        direction: The direction of the break (bullish = upward break).
        level: The price level that was broken.
        index: DataFrame index where the break occurred.
        timestamp: When the break happened.
    """
    type: StructureType
    direction: Direction
    level: float
    index: int
    timestamp: datetime


# ---------------------------------------------------------------------------
# Patterns
# ---------------------------------------------------------------------------

@dataclass
class FVG:
    """
    Fair Value Gap — an untraded price zone between 3 candles.

    Bullish FVG: candle[i+2].low > candle[i].high (gap up)
    Bearish FVG: candle[i+2].high < candle[i].low (gap down)

    Boundaries use wicks (High/Low), not bodies — per standard ICT definition.

    Attributes:
        direction: Bullish or bearish.
        top: Upper boundary of the gap (wick level).
        bottom: Lower boundary of the gap (wick level).
        midpoint: 50% level — common entry point.
        index: Candle index where the FVG formed (middle candle).
        timestamp: When the FVG formed.
        size_atr: Gap size as a multiple of ATR (for significance filtering).
        score: Quality score 0–8 based on confluence factors.
        used: True once a signal has been generated from this FVG (single-use).
        filled: True if price has returned and fully closed the gap.
    """
    direction: Direction
    top: float
    bottom: float
    midpoint: float
    index: int
    timestamp: datetime
    size_atr: float
    score: int = 0
    used: bool = False
    filled: bool = False


@dataclass
class OrderBlock:
    """
    Order Block — the last opposite-direction candle before a strong impulse.

    A bullish OB is the last bearish candle before a strong bullish BOS.
    A bearish OB is the last bullish candle before a strong bearish BOS.

    Attributes:
        direction: The expected reaction direction (bullish OB = expect bounce up).
        high: Upper boundary of the OB candle.
        low: Lower boundary of the OB candle.
        index: DataFrame index of the OB candle.
        timestamp: When the OB formed.
        confirmed: True if a BOS occurred after this candle.
    """
    direction: Direction
    high: float
    low: float
    index: int
    timestamp: datetime
    confirmed: bool = False


@dataclass
class LiquidityLevel:
    """
    A liquidity level — stop-loss clusters at equal highs or equal lows.

    Equal highs/lows are detected when multiple swing points rest at
    approximately the same price (within ATR-relative tolerance).

    Attributes:
        price: The liquidity level price.
        type: "equal_highs", "equal_lows", or "swing".
        index: DataFrame index of the most recent touch.
        timestamp: When this level was last formed/touched.
        swept: True if price has taken out this level (wick beyond, close inside).
    """
    price: float
    type: str               # "equal_highs", "equal_lows", "swing"
    index: int
    timestamp: datetime
    swept: bool = False


# ---------------------------------------------------------------------------
# Trade Signals
# ---------------------------------------------------------------------------

@dataclass
class Signal:
    """
    A generated trade signal with full R:R target structure.

    Signals are the final output of the detection + strategy pipeline.
    Written to Supabase for OpenClaw to pick up and send to Discord.

    Attributes:
        direction: Long (bullish) or short (bearish).
        entry: Suggested entry price.
        stop_loss: Stop loss price (below/above the FVG + buffer).
        tp1: Take profit 1 at 1:1 R:R.
        tp2: Take profit 2 at 1:2 R:R.
        tp3: Take profit 3 at 1:3 R:R.
        risk_reward: Effective R:R ratio at TP3.
        score: FVG quality score (0–8).
        htf_fvg: The higher-timeframe FVG that triggered this signal.
        ltf_trigger: The lower-timeframe structure break that confirmed entry.
        timestamp: When the signal was generated (IST).
        instrument: Security name (e.g., "NIFTY 50").
        tf_pair: Timeframe pair used (e.g., "1H→5m").
        status: Lifecycle status of the signal.
    """
    direction: Direction
    entry: float
    stop_loss: float
    tp1: float
    tp2: float
    tp3: float
    risk_reward: float
    score: int
    htf_fvg: FVG
    ltf_trigger: StructureBreak
    timestamp: datetime
    instrument: str = "NIFTY 50"
    tf_pair: str = "1H→5m"
    status: SignalStatus = SignalStatus.PENDING
    id: Optional[str] = None  # UUID assigned by Supabase on insert
