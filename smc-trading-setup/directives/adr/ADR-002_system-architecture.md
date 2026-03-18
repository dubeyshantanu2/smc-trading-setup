# ADR-002: System Architecture — SMC Trading Engine

**Task ID:** ADR-002
**Date:** 07-03-2026
**Status:** approved

---

## Design Decisions Made (from approved ADR-001 + Problem Brief)

| Decision | Value | Rationale |
|---|---|---|
| Language | Python 3.11+ | Approved via ADR-001 |
| TF Pair A | **1H → 5m** | Primary intraday setup (user confirmed) |
| TF Pair B | **15m → 1m** | Scalping setup (user confirmed) |
| FVG boundaries | Wicks (High/Low) | Standard ICT definition from source material |
| System output | **Signals only** | No auto-execution — user trades manually |
| FVG lifecycle | **Single-use** | Once setup completes with R:R, discard FVG |
| No-trade window | **11:30–13:00 IST** | Low volume period (user confirmed) |
| Scope | Intraday only | No overnight positions, no session gap handling |
| Cloud storage | Supabase (PostgreSQL) | Cache historical data, accessible from VPS + local dev |

---

## Project Structure

```
smc-trading-setup/
├── directives/                    # Architecture docs
│   ├── briefs/
│   └── adr/
├── src/
│   ├── __init__.py
│   ├── config.py                  # Settings, constants, timeframes
│   ├── models.py                  # Core data models (Candle, FVG, OB, etc.)
│   ├── data/
│   │   ├── __init__.py
│   │   ├── client.py              # DhanHQ API wrapper
│   │   └── store.py               # Supabase storage for OHLC cache
│   ├── detection/
│   │   ├── __init__.py
│   │   ├── swings.py              # Fractal-based swing H/L detection
│   │   ├── structure.py           # BOS + CHoCH detection
│   │   ├── fvg.py                 # FVG detection + displacement validation
│   │   ├── order_block.py         # Order Block detection
│   │   ├── liquidity.py           # Equal H/L + sweep detection
│   │   └── scorer.py              # FVG quality scoring (confluence)
│   ├── strategy/
│   │   ├── __init__.py
│   │   ├── multi_tf.py            # HTF→LTF coordinator
│   │   ├── signals.py             # Trade signal generation
│   │   └── risk.py                # Position sizing, SL/TP, scale-out
│   ├── runner/
│   │   ├── __init__.py
│   │   ├── live.py                # Live scan loop + scheduler
│   │   └── output.py              # Signal output (Supabase + JSON)
│   └── utils/
│       ├── __init__.py
│       ├── session.py             # IST market hours, session filtering
│       └── indicators.py          # ATR, EMA, volume helpers
├── tests/
│   ├── test_fvg.py
│   ├── test_structure.py
│   └── test_runner.py
├── data/                          # Local CSVs for development
├── notebooks/                     # Jupyter notebooks for exploration
├── .env.example
├── requirements.txt
├── pyproject.toml
└── README.md
```

---

## Data Flow Pipeline

```
DhanHQ API
    │
    ▼
┌──────────┐                      ┌──────────────┐
│  client   │─────────────────────▶│    store     │
│ (fetch)   │                      │ (Supabase)   │
└──────────┘                      └──────┬───────┘
                                         │
                                    DataFrame
                                         │
                    ┌────────────────────┼────────────────────┐
                    ▼                    ▼                    ▼
             ┌──────────┐        ┌──────────┐        ┌──────────┐
             │  swings   │        │   fvg     │        │liquidity │
             │ (fractal) │        │(3-candle) │        │(equal HL)│
             └─────┬────┘        └─────┬────┘        └─────┬────┘
                   │                   │                    │
                   ▼                   ▼                    ▼
             ┌──────────┐        ┌──────────┐        ┌──────────┐
             │structure  │        │  scorer   │        │  sweep   │
             │(BOS/CHoCH)│        │(confluence)│       │detection │
             └─────┬────┘        └─────┬────┘        └─────┬────┘
                   │                   │                    │
                   └───────────────────┼────────────────────┘
                                       ▼
                                ┌──────────────┐
                                │  multi_tf    │
                                │ (HTF + LTF)  │
                                └──────┬───────┘
                                       ▼
                                ┌──────────────┐
                                │   signals    │
                                │ (R:R output) │
                                └──────┬───────┘
                                       ▼
                              ┌────────┴────────┐
                              ▼                  ▼
                       ┌──────────┐       ┌──────────┐
                       │  live    │       │  signal   │
                       │ engine   │       │  output   │
                       └──────────┘       └──────────┘
```

---

## Core Data Models (`models.py`)

```python
from dataclasses import dataclass
from enum import Enum
from typing import Optional

class Direction(Enum):
    BULLISH = "bullish"
    BEARISH = "bearish"

class StructureType(Enum):
    BOS = "bos"
    CHOCH = "choch"

@dataclass
class Candle:
    timestamp: str          # ISO format, IST
    open: float
    high: float
    low: float
    close: float
    volume: int

@dataclass
class SwingPoint:
    index: int
    price: float
    type: str               # "high" or "low"

@dataclass
class FVG:
    direction: Direction
    top: float              # upper boundary (wick)
    bottom: float           # lower boundary (wick)
    midpoint: float         # 50% level (common entry)
    index: int              # candle index where FVG formed
    size_atr: float         # gap size as ATR multiple
    score: int              # quality score 0-8
    used: bool = False      # single-use: True once signal generated
    filled: bool = False    # whether price has returned

@dataclass
class OrderBlock:
    direction: Direction
    high: float
    low: float
    index: int
    confirmed: bool = False # BOS happened after

@dataclass
class StructureBreak:
    type: StructureType
    direction: Direction
    level: float
    index: int

@dataclass
class LiquidityLevel:
    price: float
    type: str               # "equal_highs", "equal_lows", "swing"
    swept: bool = False

@dataclass
class Signal:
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
    timestamp: str
```

---

## Key API Contracts

### Detection Module

```python
# swings.py
def detect_swings(df: pd.DataFrame, lookback: int = 5) -> list[SwingPoint]:
    """Fractal-based swing detection. lookback=5 means ±5 candles."""

# structure.py
def detect_bos(df: pd.DataFrame, swings: list[SwingPoint]) -> list[StructureBreak]:
    """Detect Break of Structure from swing points."""

def detect_choch(df: pd.DataFrame, swings: list[SwingPoint]) -> list[StructureBreak]:
    """Detect Change of Character (first reversal signal)."""

# fvg.py
def detect_fvg(df: pd.DataFrame, min_atr_multiple: float = 0.3) -> list[FVG]:
    """Detect FVGs with displacement validation. Filters by ATR-relative size."""

# order_block.py
def detect_order_blocks(df: pd.DataFrame, bos_list: list[StructureBreak]) -> list[OrderBlock]:
    """Detect Order Blocks confirmed by subsequent BOS."""

# liquidity.py
def detect_liquidity_levels(df: pd.DataFrame, atr: pd.Series, tolerance_atr: float = 0.1) -> list[LiquidityLevel]:
    """Detect equal highs/lows using ATR-relative tolerance."""

def detect_sweeps(df: pd.DataFrame, levels: list[LiquidityLevel]) -> list[LiquidityLevel]:
    """Detect which liquidity levels have been swept."""

# scorer.py
def score_fvg(fvg: FVG, context: dict) -> int:
    """Score FVG quality 0-8 based on confluence factors."""
```

### Strategy Module

```python
# multi_tf.py
def analyze_htf(df_htf: pd.DataFrame) -> dict:
    """Returns HTF bias, FVGs, structure, liquidity levels."""

def check_ltf_confirmation(df_ltf: pd.DataFrame, htf_fvg: FVG) -> Optional[Signal]:
    """When price taps HTF FVG, check LTF for entry confirmation."""

# risk.py
def calculate_position_size(account: float, risk_pct: float, entry: float, sl: float) -> int:
    """Calculate position size based on % risk."""

def calculate_targets(entry: float, sl: float, direction: Direction) -> tuple[float, float, float]:
    """Calculate TP1 (1:1), TP2 (1:2), TP3 (1:3) from entry and SL."""
```

---

## Session Handling Rules

```python
# session.py
MARKET_OPEN = time(9, 15)    # IST
MARKET_CLOSE = time(15, 30)  # IST
PRE_OPEN = time(9, 0)        # IST
NO_TRADE_START = time(11, 30)  # IST — user confirmed
NO_TRADE_END = time(13, 0)     # IST — user confirmed

# Filter rules:
# 1. Exclude pre-open candles (9:00-9:15)
# 2. NO signals during 11:30-13:00 (low volume)
# 3. Intraday only — no session gap handling needed
# 4. Mark first candle of day as "opening" (different weight)
```

---

## Configuration (`config.py`)

```python
# Strategy parameters (v1 defaults)
V1_CONFIG = {
    "instrument": "NIFTY 50",
    "security_id": "13",           # NIFTY in DhanHQ
    "tf_pairs": [
        {"htf": "60", "ltf": "5"},   # 1H → 5m (primary)
        {"htf": "15", "ltf": "1"},   # 15m → 1m (scalping)
    ],
    "swing_lookback": 5,           # ±5 candles for fractal detection
    "fvg_min_atr": 0.3,           # minimum gap size as ATR multiple
    "equal_hl_tolerance_atr": 0.1, # ATR-relative tolerance for equal H/L
    "displacement_multiplier": 2.0,# body must be 2x avg for valid FVG
    "risk_per_trade": 0.01,        # 1% risk
    "min_rr": 2.0,                 # minimum risk-reward ratio
    "fvg_single_use": True,        # discard FVG after signal generated
    "no_trade_window": [(11, 30), (13, 0)],  # user confirmed
    "output": "signals",           # signal-only, no auto-execution
}
```

---

## Implementation Priority

| Priority | Module | Files | Why First |
|---|---|---|---|
| **P0** | Data models | `models.py` | Everything depends on these types |
| **P0** | Config + Utils | `config.py`, `utils/session.py`, `utils/indicators.py` | Shared by all modules |
| **P1** | Data layer | `data/client.py`, `data/store.py` | Need data before detection |
| **P2** | Detection core | `detection/swings.py`, `detection/fvg.py` | Core pattern detection |
| **P2** | Structure | `detection/structure.py` | BOS/CHoCH needed for scoring |
| **P3** | Scoring + OB | `detection/scorer.py`, `detection/order_block.py`, `detection/liquidity.py` | Confluence analysis |
| **P4** | Strategy | `strategy/multi_tf.py`, `strategy/signals.py`, `strategy/risk.py` | Combines everything |
| **P5** | Live Runner | `runner/live.py`, `runner/output.py` | Run during market hours, output signals |

---

## Definition of Done

- [ ] All detection modules produce correct output on live NIFTY data
- [ ] FVG scoring produces different scores for high vs low quality setups
- [ ] Live runner scans on each candle close during market hours
- [ ] Signals written to Supabase + JSON for OpenClaw
- [ ] All edge cases from Problem Brief are handled (session gaps, opening volatility, etc.)
- [ ] Tests pass for each detection module
