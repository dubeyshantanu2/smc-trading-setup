"""
Configuration for the SMC Trading Setup.

Phase 1 defaults: NIFTY 50 only, 1H → 5m timeframe pair.
All parameters are centralized here to avoid magic numbers in detection/strategy code.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Load environment variables from .env file
# ---------------------------------------------------------------------------

# Walk up to find the project root .env file
_project_root = Path(__file__).resolve().parent.parent
load_dotenv(_project_root / ".env")


# ---------------------------------------------------------------------------
# API Credentials
# ---------------------------------------------------------------------------

DHAN_CLIENT_ID: str = os.getenv("DHAN_CLIENT_ID", "")
DHAN_ACCESS_TOKEN: str = os.getenv("DHAN_ACCESS_TOKEN", "")
SUPABASE_URL: str = os.getenv("SUPABASE_URL", "")
SUPABASE_KEY: str = os.getenv("SUPABASE_KEY", "")
LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")


# ---------------------------------------------------------------------------
# Phase 1 Strategy Configuration
# ---------------------------------------------------------------------------

V1_CONFIG = {
    # --- Instrument ---
    "instrument": "NIFTY 50",
    "security_id": "13",                # NIFTY 50 in DhanHQ
    "exchange_segment": "NSE_FNO",      # DhanHQ exchange segment

    # --- Timeframe Pair (Phase 1: single pair only) ---
    "htf_interval": "60",               # Higher timeframe: 1H (60 minutes)
    "ltf_interval": "5",                # Lower timeframe: 5m

    # --- Detection Parameters ---
    "swing_lookback": 5,                # ±5 candles for fractal swing detection
    "fvg_min_atr": 0.3,                # Minimum FVG gap size as ATR multiple
    "displacement_multiplier": 2.0,     # Candle body must be 2x avg for valid FVG
    "equal_hl_tolerance_atr": 0.1,      # ATR-relative tolerance for equal H/L
    "ob_confirmation_candles": 3,       # Candles to look back for OB before BOS

    # --- Scoring Weights (0–8 total) ---
    # Each factor contributes 1 point to the FVG quality score:
    # 1. Trend alignment (HTF direction matches FVG direction)
    # 2. BOS confirmation (structure break in FVG direction)
    # 3. Order Block overlap (OB zone overlaps FVG zone)
    # 4. Liquidity sweep (liquidity taken before FVG forms)
    # 5. Displacement strength (strong impulse candle)
    # 6. Volume confirmation (above-average volume on impulse)
    # 7. Session timing (not in first 15min or no-trade window)
    # 8. Distance from key level (near a significant swing level)

    # --- Risk Management ---
    "risk_per_trade": 0.01,             # 1% risk per trade
    "min_rr": 2.0,                      # Minimum risk-reward ratio for signals
    "target_rr": 3.0,                   # Target R:R (TP3)
    "scale_out": {
        "breakeven_at": 1.0,            # Move SL to breakeven at 1R
        "partial_close_at": 2.0,        # Close 50% at 2R
        "full_close_at": 3.0,           # Close remaining at 3R
    },

    # --- FVG Lifecycle ---
    "fvg_single_use": True,             # Discard FVG after signal is generated

    # --- Session Rules ---
    "no_trade_window": {
        "start_hour": 11,
        "start_minute": 30,
        "end_hour": 13,
        "end_minute": 0,
    },

    # --- Data Fetch ---
    "history_days": 5,                 # Days of historical data to fetch on startup
    "candle_buffer": 100,               # Minimum candles needed for detection

    # --- Output ---
    "output_mode": "supabase",          # "supabase", "json", or "both"
    "signal_json_path": str(_project_root / "data" / "signals.json"),
}


# ---------------------------------------------------------------------------
# Market Hours (IST)
# ---------------------------------------------------------------------------

MARKET_HOURS = {
    "pre_open_hour": 9,
    "pre_open_minute": 0,
    "market_open_hour": 9,
    "market_open_minute": 15,
    "market_close_hour": 15,
    "market_close_minute": 30,
}


# ---------------------------------------------------------------------------
# DhanHQ Interval Mapping
# ---------------------------------------------------------------------------

DHAN_INTERVALS = {
    "1": "1",       # 1 minute
    "5": "5",       # 5 minutes
    "15": "15",     # 15 minutes
    "25": "25",     # 25 minutes
    "60": "60",     # 1 hour
}


# ---------------------------------------------------------------------------
# Supabase Table Names
# ---------------------------------------------------------------------------

SUPABASE_TABLES = {
    "candles": "ohlc_candles",
    "signals": "trade_signals",
    "fvg_zones": "fvg_zones",        # Active FVG tracking
}
