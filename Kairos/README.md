# Kairos — Scalping Environment Monitor

> **Phase 1 · Data Pipeline Foundation**
>
> A real-time market data pipeline that ingests Indian derivatives data (Options Chain, OHLCV, India VIX) from DhanHQ APIs and stores it in Supabase for downstream scalping analytics.

---

## Table of Contents

- [Overview](#overview)
- [Project Structure](#project-structure)
- [Prerequisites](#prerequisites)
- [Quick Start](#quick-start)
- [Environment Variables](#environment-variables)
- [Database Schema](#database-schema)
- [Modules](#modules)
  - [pipeline.py — Orchestrator](#pipelinepy--orchestrator)
  - [market_data.py — DhanDataFetcher](#market_datapy--dhandatafetcher)
  - [database.py — SupabaseClient](#databasepy--supabaseclient)
- [Data Flow](#data-flow)
- [DhanHQ API Reference](#dhanhq-api-reference)
- [Rate Limits & Error Handling](#rate-limits--error-handling)
- [Configuration Constants](#configuration-constants)
- [Roadmap](#roadmap)

---

## Overview

**Kairos** is a scalping environment monitor designed for Indian index options (NIFTY, SENSEX). It continuously fetches:

| Data Type | Source | Frequency | Purpose |
|---|---|---|---|
| **Options Chain** | DhanHQ Option Chain API | Every ~3 seconds (API limit) | IV surface, Greeks, OI analysis |
| **Underlying OHLCV** | DhanHQ Intraday Minute Data API | Every 1 minute | Price action of the underlying index |
| **India VIX** | DhanHQ Ticker Data API | Real-time snapshots | Volatility regime detection |

The pipeline stores everything in **Supabase** (PostgreSQL) for real-time querying and historical analysis.

---

## Project Structure

```
Kairos/
├── .env.example        # Template for environment variables (copy to .env)
├── requirements.txt    # Python dependencies
├── pipeline.py         # Main entry point — scheduler & orchestration
├── market_data.py      # DhanDataFetcher — DhanHQ API data fetching
├── database.py         # SupabaseClient — database connection & batch inserts
└── docs/
    ├── architecture.md # System architecture & data flow diagrams
    └── api_reference.md# Detailed API & method reference
```

---

## Prerequisites

| Requirement | Details |
|---|---|
| **Python** | 3.10+ |
| **Dhan Account** | [dhan.co](https://dhan.co) — need Client ID & Access Token from [DhanHQ Developer Portal](https://dhanhq.co) |
| **Supabase Project** | [supabase.com](https://supabase.com) — need Project URL & API Key (anon or service role) |
| **Data API Subscription** | DhanHQ Data APIs must be subscribed on your Dhan account |

---

## Quick Start

### 1. Clone & Install

```bash
cd Kairos
python -m venv venv
source venv/bin/activate        # macOS/Linux
pip install -r requirements.txt
```

### 2. Configure Environment

```bash
cp .env.example .env
# Edit .env and fill in your actual credentials
```

### 3. Create Database Tables

Run the following SQL in your Supabase SQL Editor:

```sql
-- Options chain data (IV, Greeks, OI, Volume, Bid/Ask)
CREATE TABLE options_chain (
    id          BIGSERIAL PRIMARY KEY,
    timestamp   TIMESTAMPTZ NOT NULL,
    symbol      TEXT NOT NULL,
    expiry      DATE NOT NULL,
    strike      NUMERIC NOT NULL,
    option_type TEXT NOT NULL CHECK (option_type IN ('CE', 'PE')),
    iv          DOUBLE PRECISION,
    delta       DOUBLE PRECISION,
    gamma       DOUBLE PRECISION,
    theta       DOUBLE PRECISION,
    vega        DOUBLE PRECISION,
    oi          BIGINT,
    oi_change   BIGINT,
    volume      BIGINT,
    ltp         DOUBLE PRECISION,
    bid         DOUBLE PRECISION,
    ask         DOUBLE PRECISION
);

-- Underlying index OHLCV (1-minute candles)
CREATE TABLE underlying_ohlcv (
    id        BIGSERIAL PRIMARY KEY,
    timestamp TIMESTAMPTZ NOT NULL,
    symbol    TEXT NOT NULL,
    open      DOUBLE PRECISION,
    high      DOUBLE PRECISION,
    low       DOUBLE PRECISION,
    close     DOUBLE PRECISION,
    volume    BIGINT
);

-- India VIX snapshots
CREATE TABLE vix_data (
    id        BIGSERIAL PRIMARY KEY,
    timestamp TIMESTAMPTZ NOT NULL,
    vix_value DOUBLE PRECISION NOT NULL
);

-- Recommended indexes for query performance
CREATE INDEX idx_options_chain_ts ON options_chain (timestamp DESC);
CREATE INDEX idx_options_chain_symbol_expiry ON options_chain (symbol, expiry, strike);
CREATE INDEX idx_ohlcv_ts ON underlying_ohlcv (timestamp DESC);
CREATE INDEX idx_ohlcv_symbol ON underlying_ohlcv (symbol, timestamp DESC);
CREATE INDEX idx_vix_ts ON vix_data (timestamp DESC);
```

### 4. Verify Setup

```python
from database import SupabaseClient
from market_data import DhanDataFetcher

db = SupabaseClient()       # Should log: "Supabase client initialised successfully"
fetcher = DhanDataFetcher() # Should log: "DhanHQ client initialised successfully"

# Fetch a VIX snapshot
vix = fetcher.fetch_vix()
print(vix)  # {'timestamp': '2026-03-21T14:30:00+05:30', 'vix_value': 13.45}

# Store it
db.insert_vix_data([vix])
```

### 5. Run the Pipeline

```bash
python pipeline.py
```

The pipeline will:
- Run `main_job()` immediately on startup
- Then schedule it to execute at the top of every minute (`:00` seconds)
- Automatically skip fetches when the market is closed (outside 09:15–15:30 IST, Mon–Fri)

---

## Environment Variables

| Variable | Description | Where to get it |
|---|---|---|
| `SUPABASE_URL` | Your Supabase project URL (e.g. `https://xyz.supabase.co`) | Supabase Dashboard → Settings → API |
| `SUPABASE_KEY` | Supabase anon key or service-role key | Supabase Dashboard → Settings → API |
| `DHAN_CLIENT_ID` | Your Dhan Client ID (numeric) | [DhanHQ Developer Portal](https://dhanhq.co) |
| `DHAN_ACCESS_TOKEN` | JWT access token generated via Dhan | DhanHQ → My API → Generate Token |

> **Security Note**: Never commit `.env` to version control. The `.env.example` file contains safe placeholder values.

---

## Database Schema

### `options_chain`

Stores per-strike, per-option-type snapshots from the DhanHQ Option Chain API.

| Column | Type | Description |
|---|---|---|
| `timestamp` | `TIMESTAMPTZ` | When the snapshot was taken (IST, timezone-aware) |
| `symbol` | `TEXT` | Underlying index — `"NIFTY"` or `"SENSEX"` |
| `expiry` | `DATE` | Expiry date of the option series (`YYYY-MM-DD`) |
| `strike` | `NUMERIC` | Strike price |
| `option_type` | `TEXT` | `"CE"` (Call) or `"PE"` (Put) |
| `iv` | `DOUBLE PRECISION` | Implied Volatility |
| `delta` | `DOUBLE PRECISION` | Option Delta (rate of change of premium per ₹1 move in underlying) |
| `gamma` | `DOUBLE PRECISION` | Rate of change of Delta |
| `theta` | `DOUBLE PRECISION` | Time decay per day |
| `vega` | `DOUBLE PRECISION` | Sensitivity to 1% change in IV |
| `oi` | `BIGINT` | Current Open Interest |
| `oi_change` | `BIGINT` | Minute-over-minute change in OI (`current_oi - previous_snapshot_oi`; `0` on first run of day) |
| `volume` | `BIGINT` | Day volume for this strike |
| `ltp` | `DOUBLE PRECISION` | Last Traded Price |
| `bid` | `DOUBLE PRECISION` | Best bid price |
| `ask` | `DOUBLE PRECISION` | Best ask price |

### `underlying_ohlcv`

Stores 1-minute OHLCV candles for the underlying index.

| Column | Type | Description |
|---|---|---|
| `timestamp` | `TIMESTAMPTZ` | Candle timestamp (IST) |
| `symbol` | `TEXT` | `"NIFTY"` or `"SENSEX"` |
| `open` | `DOUBLE PRECISION` | Open price |
| `high` | `DOUBLE PRECISION` | High price |
| `low` | `DOUBLE PRECISION` | Low price |
| `close` | `DOUBLE PRECISION` | Close price |
| `volume` | `BIGINT` | Volume traded in this candle |

### `vix_data`

Stores India VIX snapshots.

| Column | Type | Description |
|---|---|---|
| `timestamp` | `TIMESTAMPTZ` | When VIX was sampled (IST) |
| `vix_value` | `DOUBLE PRECISION` | India VIX value |

---

## Modules

### `pipeline.py` — Orchestrator

The main entry point that ties everything together. Runs on a 1-minute schedule during market hours.

```bash
python pipeline.py
```

#### `is_market_open() -> bool`

Returns `True` only if the current IST time falls within **09:15–15:30 on a weekday** (Monday–Friday).

```python
from pipeline import is_market_open
is_market_open()  # True during market hours, False otherwise
```

#### `main_job()`

A single pipeline tick. Called every minute by the scheduler.

1. Checks `is_market_open()` — if `False`, logs `"Market closed, skipping..."` and returns
2. For each symbol (`NIFTY`, `SENSEX`):
   - Fetches the latest 1-minute OHLCV candle → inserts into `underlying_ohlcv`
   - Fetches the near-ATM options chain (with `oi_change=0` defaults)
   - Queries Supabase for the previous snapshot’s OI per strike via `get_latest_oi()`
   - Computes real `oi_change = current_oi - previous_oi` (or `0` on first run)
   - Inserts into `options_chain`
3. Fetches India VIX → inserts into `vix_data`
4. Each fetch/insert is wrapped in its own `try/except` — a failure in one does **not** block the others

#### Scheduling

Uses the `schedule` library to run `main_job()` at `:00` seconds of every minute:

```python
schedule.every(1).minutes.at(":00").do(main_job)
```

The `__main__` block also runs `main_job()` immediately on startup, then enters an infinite loop polling `schedule.run_pending()` every second.

---

### `market_data.py` — DhanDataFetcher

Handles all communication with DhanHQ APIs. Initialised with credentials from `.env`.

```python
from market_data import DhanDataFetcher

fetcher = DhanDataFetcher()
```

#### `fetch_ohlcv(symbol: str) -> dict`

Fetches the **last completed 1-minute candle** for an index.

- **API used**: `POST /v2/charts/intraday` (via `dhan.intraday_minute_data()`)
- **How it works**: Requests a 5-minute window ending at current IST time, then takes the last candle from the response arrays.
- **Supported symbols**: `"NIFTY"`, `"SENSEX"`

```python
candle = fetcher.fetch_ohlcv("NIFTY")
# Returns:
# {
#     "timestamp": "2026-03-21T14:30:00+05:30",
#     "symbol": "NIFTY",
#     "open": 25640.5,
#     "high": 25658.3,
#     "low": 25635.1,
#     "close": 25650.8,
#     "volume": 142350
# }
```

#### `fetch_vix() -> dict`

Fetches the **real-time India VIX** value.

- **API used**: `POST /v2/marketfeed/ltp` (via `dhan.ticker_data()`)
- **Security ID**: `26` (India VIX on `IDX_I` segment)

```python
vix = fetcher.fetch_vix()
# Returns:
# {
#     "timestamp": "2026-03-21T14:30:00+05:30",
#     "vix_value": 13.45
# }
```

#### `fetch_options_chain(symbol: str) -> list[dict]`

Fetches the **option chain for the nearest weekly expiry**, filtered to strikes near ATM.

- **APIs used**:
  1. `POST /v2/optionchain/expirylist` (via `dhan.expiry_list()`) — finds the nearest expiry ≥ today
  2. `POST /v2/optionchain` (via `dhan.option_chain()`) — fetches full chain for that expiry
- **ATM filtering**: Finds the strike closest to `last_price`, then includes ±10 strikes around it (configurable via `ATM_STRIKE_RANGE`)
- **Fields extracted per contract**: IV, Delta, Gamma, Theta, Vega, OI, OI Change, Volume, LTP, Bid, Ask

```python
chain = fetcher.fetch_options_chain("NIFTY")
# Returns list of dicts, e.g.:
# [
#     {
#         "timestamp": "2026-03-21T14:30:00+05:30",
#         "symbol": "NIFTY",
#         "expiry": "2026-03-26",
#         "strike": 25600.0,
#         "option_type": "CE",
#         "iv": 11.23,
#         "delta": 0.62,
#         "gamma": 0.0014,
#         "theta": -18.5,
#         "vega": 10.8,
#         "oi": 3500000,
#         "oi_change": 125000,
#         "volume": 85000000,
#         "ltp": 180.5,
#         "bid": 180.0,
#         "ask": 181.0
#     },
#     ...  # Both CE and PE for each strike
# ]
```

---

### `database.py` — SupabaseClient

Handles the Supabase (PostgreSQL) connection and all batch inserts.

```python
from database import SupabaseClient

db = SupabaseClient()
```

#### `insert_options_chain(symbol, expiry, option_chain_response)`

Parses a **raw DhanHQ option chain API response** and batch-inserts all CE/PE rows.

- **Input**: The full JSON response from `POST /v2/optionchain` — this method handles the parsing internally.
- **Inserts**: One row per strike per option type (CE/PE).

```python
# Typically used with the raw API response (not the parsed list from DhanDataFetcher)
raw_response = dhan.option_chain(under_security_id=13, under_exchange_segment="IDX_I", expiry="2026-03-26")
db.insert_options_chain("NIFTY", "2026-03-26", raw_response)
```

#### `insert_options_chain_rows(rows: list[dict])`

Batch-inserts **pre-parsed** option chain rows (e.g. the output of `DhanDataFetcher.fetch_options_chain()`).

```python
chain_rows = fetcher.fetch_options_chain("NIFTY")
db.insert_options_chain_rows(chain_rows)
```

> **Which to use?** The pipeline uses `insert_options_chain_rows()` because `DhanDataFetcher.fetch_options_chain()` already returns schema-aligned dicts with ATM filtering applied. Use `insert_options_chain()` only if you want to store the full unfiltered chain from a raw API response.

#### `insert_underlying_ohlcv(rows: list[dict])`

Batch-inserts OHLCV candle data.

```python
candle = fetcher.fetch_ohlcv("NIFTY")
db.insert_underlying_ohlcv([candle])
```

#### `insert_vix_data(rows: list[dict])`

Batch-inserts VIX snapshots.

```python
vix = fetcher.fetch_vix()
db.insert_vix_data([vix])
```

> **All three methods**: Log success/failure with row counts, raise exceptions after logging so callers can handle errors upstream.

---

## Data Flow

```
    ┌──────────────────────────────────────────────────────────────────┐
    │                     pipeline.py (entry point)                    │
    │                                                                  │
    │  schedule: every 1 min at :00  ──→  main_job()                  │
    │                                       │                          │
    │            is_market_open()?           │                          │
    │            09:15–15:30 IST Mon–Fri     │                          │
    │                  │ No → skip           │                          │
    │                  │ Yes ↓               │                          │
    └──────────────────┼────────────────────────────────────────────────┘
                       │
                       ▼
        ┌──────────────────────────────────┐
        │  For each symbol (NIFTY, SENSEX) │
        │  ┌───────────────────────────┐   │
        │  │ fetch_ohlcv(symbol)       │───┼──→ insert_underlying_ohlcv()
        │  │ fetch_options_chain(symbol)│───┼──→ insert_options_chain_rows()
        │  └───────────────────────────┘   │
        │  ┌───────────────────────────┐   │
        │  │ fetch_vix()               │───┼──→ insert_vix_data()
        │  └───────────────────────────┘   │
        └──────────────┬───────────────────┘
                       │
        ┌──────────────┼──────────────────────────┐
        │  DhanHQ APIs │                          │
        │              ▼                          │
        │  POST /v2/charts/intraday     → OHLCV   │
        │  POST /v2/marketfeed/ltp      → VIX LTP │
        │  POST /v2/optionchain/expirylist         │
        │  POST /v2/optionchain         → Chain   │
        └─────────────────────────────────────────┘
                       │
                       ▼
        ┌─────────────────────────┐
        │     Supabase            │
        │    (PostgreSQL)         │
        │                         │
        │  ┌───────────────────┐  │
        │  │ options_chain     │  │
        │  │ underlying_ohlcv  │  │
        │  │ vix_data          │  │
        │  └───────────────────┘  │
        └─────────────────────────┘
```

---

## DhanHQ API Reference

Quick reference for the DhanHQ endpoints used in this project.

| Endpoint | SDK Method | Purpose | Rate Limit |
|---|---|---|---|
| `POST /v2/charts/intraday` | `dhan.intraday_minute_data()` | 1/5/15/25/60-min OHLCV candles | Standard |
| `POST /v2/marketfeed/ltp` | `dhan.ticker_data()` | Real-time LTP for up to 1000 instruments | 1 req/sec |
| `POST /v2/optionchain` | `dhan.option_chain()` | Full option chain (IV, Greeks, OI, Volume, Bid/Ask) | 1 unique req / 3 sec |
| `POST /v2/optionchain/expirylist` | `dhan.expiry_list()` | List of active expiry dates | 1 unique req / 3 sec |

### Security IDs Used

| Symbol | Security ID | Exchange Segment | Description |
|---|---|---|---|
| NIFTY 50 | `13` | `IDX_I` | NSE Nifty 50 Index |
| SENSEX | `51` | `IDX_I` | BSE Sensex Index |
| India VIX | `26` | `IDX_I` | India Volatility Index |

### DhanHQ Option Chain Response Structure

```json
{
    "data": {
        "last_price": 25642.8,
        "oc": {
            "25650.000000": {
                "ce": {
                    "average_price": 146.99,
                    "greeks": {
                        "delta": 0.53871,
                        "theta": -15.1539,
                        "gamma": 0.00132,
                        "vega": 12.18593
                    },
                    "implied_volatility": 9.789,
                    "last_price": 134,
                    "oi": 3786445,
                    "previous_oi": 402220,
                    "volume": 117567970,
                    "top_bid_price": 133.55,
                    "top_ask_price": 134,
                    "security_id": 42528
                },
                "pe": { "...same structure..." }
            }
        }
    },
    "status": "success"
}
```

### DhanHQ Intraday Response Structure

```json
{
    "open":    [25640, 25645, ...],
    "high":    [25658, 25650, ...],
    "low":     [25635, 25640, ...],
    "close":   [25650, 25648, ...],
    "volume":  [142350, 98200, ...],
    "timestamp": [1711012200, 1711012260, ...]
}
```

> Timestamps are Unix epoch seconds. The SDK returns parallel arrays — index `i` across all arrays = one candle.

---

## Rate Limits & Error Handling

### Rate Limits

| API | Limit | Notes |
|---|---|---|
| Option Chain | 1 unique request per 3 seconds | Can fetch different underlyings/expiries concurrently |
| Market Quote (LTP/OHLC/Quote) | 1 request per second, up to 1000 instruments | Batch multiple security IDs in one call |
| Intraday Historical | Standard | Max 90 days per request |

### Error Codes Detected

| Code | Meaning | Our Handling |
|---|---|---|
| `DH-904` | Rate limit exceeded | Logged as warning, `RuntimeError` raised |
| `805` | Too many requests / connections | Logged as warning, `RuntimeError` raised |
| `DH-901` | Invalid authentication | Exception propagates with full traceback |
| `DH-907` | Data error (bad params / no data) | Exception propagates with full traceback |

### Logging

All modules use Python's `logging` module:

```python
import logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
```

- **INFO**: Successful fetches, successful inserts (with row counts)
- **WARNING**: Empty data returned, rate-limit detected
- **ERROR**: Full traceback on any exception (via `logger.exception()`)

---

## Configuration Constants

Defined at the top of `market_data.py` — modify these to adjust behaviour:

| Constant | Default | Description |
|---|---|---|
| `SYMBOL_MAP` | NIFTY, SENSEX | Supported indices with their Dhan security IDs and segments |
| `VIX_CONFIG` | security_id=26 | India VIX configuration |
| `ATM_STRIKE_RANGE` | `10` | Number of strikes above/below ATM to include in option chain |
| `_RATE_LIMIT_CODES` | `{"DH-904", "805"}` | API error codes that trigger rate-limit handling |
| `IST` | `UTC+05:30` | All timestamps are in IST |

Defined at the top of `pipeline.py`:

| Constant | Default | Description |
|---|---|---|
| `MARKET_OPEN` | `(9, 15)` | Market opens at 09:15 IST |
| `MARKET_CLOSE` | `(15, 30)` | Market closes at 15:30 IST |
| `SYMBOLS` | `["NIFTY", "SENSEX"]` | Indices to fetch data for each tick |

---

## Roadmap

### Phase 1 — Data Pipeline Foundation ✅
- [x] Project setup (requirements, env config)
- [x] Supabase database client with batch inserts
- [x] DhanHQ data fetcher (OHLCV, VIX, Options Chain)
- [x] Pipeline orchestrator with minute-level scheduling
- [x] Market hours gating (09:15–15:30 IST, weekdays only)
- [x] Documentation

### Phase 2 — Resilience & Monitoring (Next)
- [ ] Retry logic with exponential backoff for rate limits
- [ ] Health-check / heartbeat monitoring
- [ ] Graceful shutdown handling

### Phase 3 — Analytics & Signals
- [ ] OI change analysis & unusual activity detection
- [ ] IV surface construction
- [ ] VIX regime classification
- [ ] Real-time alerts

### Phase 4 — Dashboard & Visualization
- [ ] Supabase Realtime subscriptions
- [ ] Live dashboard for scalping signals

---

## License

Private — Antigravity / Kairos

---

*Last updated: 2026-03-21 · Phase 1 complete*
