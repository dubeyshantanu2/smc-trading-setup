# API Reference — Kairos Scalping Environment Monitor

> Complete reference for every class, method, constant, and configuration in the project.

---

## Table of Contents

- [pipeline.py](#pipelinepy)
  - [Constants](#pipeline-constants)
  - [Functions](#pipeline-functions)
- [market_data.py](#market_datapy)
  - [Constants](#constants)
  - [DhanDataFetcher](#class-dhandatafetcher)
- [database.py](#databasepy)
  - [SupabaseClient](#class-supabaseclient)

---

## `pipeline.py`

The main entry point and orchestrator. Run with `python pipeline.py`.

### Pipeline Constants

#### `IST`

```python
IST = timezone(timedelta(hours=5, minutes=30))
```

Same IST timezone used in `market_data.py`.

---

#### `MARKET_OPEN` / `MARKET_CLOSE`

```python
MARKET_OPEN = (9, 15)    # 09:15 IST
MARKET_CLOSE = (15, 30)  # 15:30 IST
```

Tuple of `(hour, minute)` defining the market session window. Used by `is_market_open()` for tuple comparison.

---

#### `SYMBOLS`

```python
SYMBOLS = ["NIFTY", "SENSEX"]
```

List of indices to fetch OHLCV and options chain data for in each pipeline tick. Add new indices here after adding them to `SYMBOL_MAP` in `market_data.py`.

---

### Pipeline Functions

#### `is_market_open() -> bool`

Returns `True` if:
1. Current day is Monday–Friday (`weekday() <= 4`)
2. Current IST time is between 09:15 (inclusive) and 15:30 (exclusive)

```python
from pipeline import is_market_open
is_market_open()  # True/False
```

**Note**: Does not account for market holidays (Diwali, Republic Day, etc.). A holiday calendar can be added in a future phase.

---

#### `main_job() -> None`

Executes one complete data collection cycle:

1. **Gate check**: `is_market_open()` — if `False`, logs `"Market closed, skipping..."` and returns
2. **Instantiates** `DhanDataFetcher` and `SupabaseClient`
3. **For each symbol** in `SYMBOLS`:
   - `fetch_ohlcv(symbol)` → `insert_underlying_ohlcv()`
4. **For each symbol** in `SYMBOLS`:
   - `fetch_options_chain(symbol)` → returns rows with `oi_change=0`
   - `db.get_latest_oi(symbol, expiry)` → previous OI lookup
   - `_apply_oi_change(rows, prev_oi)` → compute real `oi_change` in-place
   - `insert_options_chain_rows(rows)`
5. **Once**: `fetch_vix()` → `insert_vix_data()`
6. Logs `"Pipeline tick complete"`

**Error isolation**: Each step is in its own `try/except`. A failure in one (e.g. NIFTY OHLCV) does not prevent the others from running.

---

#### `_apply_oi_change(chain_rows, prev_oi) -> None`

Mutates `chain_rows` in-place, setting `oi_change = current_oi - previous_oi` for each row.

**Parameters**:

| Name | Type | Description |
|---|---|---|
| `chain_rows` | `list[dict]` | Output of `fetch_options_chain()` (with `oi_change=0` defaults) |
| `prev_oi` | `dict[tuple[float, str], int]` | Output of `db.get_latest_oi()` |

**Logic**:
- For each row, look up `(strike, option_type)` in `prev_oi`
- If found: `oi_change = current_oi - prev_oi`
- If not found (first run of the day): `oi_change` stays `0`

---

#### `__main__` block

```python
if __name__ == "__main__":
    schedule.every(1).minutes.at(":00").do(main_job)
    main_job()  # immediate first run
    while True:
        schedule.run_pending()
        time.sleep(1)
```

- Registers `main_job` to run at `:00` of every minute
- Runs once immediately on startup
- Enters an infinite loop, polling for pending jobs every second
- To stop: `Ctrl+C`

---

## `market_data.py`

### Constants

#### `IST`

```python
IST = timezone(timedelta(hours=5, minutes=30))
```

Python `timezone` object for Indian Standard Time (UTC+05:30). Used for all timestamp generation.

---

#### `SYMBOL_MAP`

```python
SYMBOL_MAP = {
    "NIFTY": {
        "security_id": "13",
        "exchange_segment": "IDX_I",
        "instrument_type": "INDEX",
    },
    "SENSEX": {
        "security_id": "51",
        "exchange_segment": "IDX_I",
        "instrument_type": "INDEX",
    },
}
```

Maps human-readable index names to DhanHQ API parameters.

| Key | Value | Dhan Docs Reference |
|---|---|---|
| `security_id` | Exchange-standard numeric ID | [Instrument List](https://dhanhq.co/docs/v2/instruments/) |
| `exchange_segment` | `"IDX_I"` for indices | [Annexure → Exchange Segment](https://dhanhq.co/docs/v2/annexure/#exchange-segment) |
| `instrument_type` | `"INDEX"` | [Annexure → Instrument](https://dhanhq.co/docs/v2/annexure/#instrument) |

---

#### `VIX_CONFIG`

```python
VIX_CONFIG = {
    "security_id": "26",
    "exchange_segment": "IDX_I",
}
```

Configuration for India VIX. Security ID `26` represents India VIX on the IDX_I (Index) segment.

---

#### `ATM_STRIKE_RANGE`

```python
ATM_STRIKE_RANGE = 10
```

Number of strikes to include on **each side** of the ATM strike when fetching options chain. With a value of `10`, you get up to 21 strikes × 2 (CE + PE) = up to 42 rows per fetch.

---

#### `_RATE_LIMIT_CODES`

```python
_RATE_LIMIT_CODES = {"DH-904", "805"}
```

DhanHQ error/status codes indicating rate-limit exceeded. Checked after every API call.

| Code | Source | Meaning |
|---|---|---|
| `DH-904` | Trading API error | Too many requests breaching rate limits |
| `805` | Data API error | Too many requests or connections |

---

### Class: `DhanDataFetcher`

#### `__init__()`

```python
fetcher = DhanDataFetcher()
```

**Reads from environment**:
- `DHAN_CLIENT_ID` — Your Dhan numeric client ID
- `DHAN_ACCESS_TOKEN` — JWT access token

**Raises**: `ValueError` if either variable is missing.

**Internally creates**:
- `DhanContext(client_id, access_token)` — shared credential context
- `dhanhq(context)` — the main API client instance stored as `self.dhan`

---

#### `_now_ist() -> datetime` (static)

Returns `datetime.now()` in IST. All timestamps in the pipeline originate from this method for consistency.

---

#### `_check_rate_limit(response: dict) -> None` (static)

Inspects an API response for rate-limit error codes. Called after every DhanHQ API call.

**Raises**: `RuntimeError` with the combined status/remarks if a rate-limit code is found.

**Logs**: `WARNING` level with the full response body.

---

#### `fetch_ohlcv(symbol: str) -> dict`

Fetch the most recent completed 1-minute OHLCV candle.

**Parameters**:

| Name | Type | Description |
|---|---|---|
| `symbol` | `str` | `"NIFTY"` or `"SENSEX"` (case-insensitive) |

**Returns**: `dict` matching the `underlying_ohlcv` schema, or empty `dict` if no data.

```python
{
    "timestamp": "2026-03-21T14:30:00+05:30",  # IST, ISO 8601
    "symbol": "NIFTY",
    "open": 25640.5,
    "high": 25658.3,
    "low": 25635.1,
    "close": 25650.8,
    "volume": 142350
}
```

**DhanHQ API call**:

```python
self.dhan.intraday_minute_data(
    security_id="13",
    exchange_segment="IDX_I",
    instrument_type="INDEX",
    from_date="2026-03-21 14:25:00",  # now - 5 min
    to_date="2026-03-21 14:30:00",    # now
)
```

**Response format** (parallel arrays):

```json
{
    "open": [25640.5, 25645.2, 25648.0, 25640.1, 25650.3],
    "high": [25658.3, 25650.0, ...],
    "low":  [25635.1, 25640.0, ...],
    "close":[25650.8, 25648.0, ...],
    "volume":[142350, 98200, ...],
    "timestamp":[1711012200, 1711012260, ...]
}
```

We take index `[-1]` (last candle).

**Raises**: `ValueError` for unsupported symbol. Re-raises any API error after logging.

---

#### `fetch_vix() -> dict`

Fetch the current India VIX value.

**Parameters**: None.

**Returns**: `dict` matching the `vix_data` schema, or empty `dict` if VIX not found.

```python
{
    "timestamp": "2026-03-21T14:30:00+05:30",
    "vix_value": 13.45
}
```

**DhanHQ API call**:

```python
self.dhan.ticker_data(
    securities={"IDX_I": [26]}
)
```

**Response format**:

```json
{
    "data": {
        "IDX_I": {
            "26": {
                "last_price": 13.45
            }
        }
    },
    "status": "success"
}
```

**Note**: The API may return the security ID as either a string `"26"` or integer `26`. The method checks both.

---

#### `_get_nearest_weekly_expiry(symbol: str) -> str` (private)

Find the nearest active expiry date for an underlying.

**Returns**: Date string in `"YYYY-MM-DD"` format.

**DhanHQ API call**:

```python
self.dhan.expiry_list(
    under_security_id=13,
    under_exchange_segment="IDX_I"
)
```

**Response format**:

```json
{
    "data": ["2026-03-26", "2026-04-02", "2026-04-09", ...],
    "status": "success"
}
```

**Logic**: Sorts expiries, returns the first one ≥ today's date.

**Raises**: `RuntimeError` if no expiries returned or none are ≥ today.

---

#### `fetch_options_chain(symbol: str) -> list[dict]`

Fetch the near-ATM option chain for the nearest weekly expiry.

**Parameters**:

| Name | Type | Description |
|---|---|---|
| `symbol` | `str` | `"NIFTY"` or `"SENSEX"` (case-insensitive) |

**Returns**: `list[dict]`, each matching `options_chain` schema. Empty list if no data.

```python
[
    {
        "timestamp": "2026-03-21T14:30:00+05:30",
        "symbol": "NIFTY",
        "expiry": "2026-03-26",
        "strike": 25600.0,
        "option_type": "CE",
        "iv": 11.23,
        "delta": 0.62,
        "gamma": 0.0014,
        "theta": -18.5,
        "vega": 10.8,
        "oi": 3500000,
        "oi_change": 125000,
        "volume": 85000000,
        "ltp": 180.5,
        "bid": 180.0,
        "ask": 181.0
    },
    # ... more rows for each strike × CE/PE
]
```

**DhanHQ API calls** (two sequential):

1. `expiry_list()` → get nearest expiry
2. `option_chain()` → get full chain

**Field mapping from DhanHQ response to our schema**:

| Our Field | DhanHQ Field | Notes |
|---|---|---|
| `timestamp` | — | Generated at fetch time via `_now_ist()` |
| `symbol` | — | Passed as parameter |
| `expiry` | — | From `_get_nearest_weekly_expiry()` |
| `strike` | Dict key (e.g. `"25650.000000"`) | Parsed to `float` |
| `option_type` | Dict key `"ce"` / `"pe"` | Mapped to `"CE"` / `"PE"` |
| `iv` | `implied_volatility` | Direct mapping |
| `delta` | `greeks.delta` | Direct mapping |
| `gamma` | `greeks.gamma` | Direct mapping |
| `theta` | `greeks.theta` | Direct mapping |
| `vega` | `greeks.vega` | Direct mapping |
| `oi` | `oi` | Direct mapping |
| `oi_change` | — | Default `0`; pipeline computes `current_oi - prev_snapshot_oi` via `_apply_oi_change()` |
| `volume` | `volume` | Direct mapping |
| `ltp` | `last_price` | Direct mapping |
| `bid` | `top_bid_price` | Direct mapping |
| `ask` | `top_ask_price` | Direct mapping |

**ATM Filtering Logic**:

```
1. Collect all strikes → sort ascending
2. ATM = strike with min(abs(strike - last_price))
3. Find ATM index in sorted list
4. Slice: [ATM_index - 10 : ATM_index + 11]
5. Include both CE and PE for each strike in the slice
```

---

## `database.py`

### Class: `SupabaseClient`

#### `__init__()`

```python
db = SupabaseClient()
```

**Reads from environment**:
- `SUPABASE_URL` — Project URL (e.g. `https://xyz.supabase.co`)
- `SUPABASE_KEY` — API key (anon or service_role)

**Raises**: `ValueError` if either variable is missing.

**Internally creates**: `supabase.create_client(url, key)` stored as `self.client`.

**Also configures**: Root-level `logging.basicConfig()` with INFO level and timestamped format.

---

#### `get_latest_oi(symbol: str, expiry: str) -> dict[tuple[float, str], int]`

Query the most recent OI for every `(strike, option_type)` pair from the `options_chain` table. Used by the pipeline to compute minute-over-minute `oi_change`.

**Parameters**:

| Name | Type | Description |
|---|---|---|
| `symbol` | `str` | e.g. `"NIFTY"` |
| `expiry` | `str` | e.g. `"2026-03-26"` |

**Returns**: `dict` mapping `(strike, option_type)` → `oi`. Empty dict on error or if no previous data.

**Query**: Single Supabase call — `SELECT strike, option_type, oi FROM options_chain WHERE symbol=… AND expiry=… ORDER BY timestamp DESC LIMIT 200`. Deduplicates by keeping only the first (newest) row per `(strike, option_type)`.

**Performance**: One round-trip, ~200 rows max (covers ±10 strikes × 2 × a small buffer). The `idx_options_chain_symbol_expiry` index makes this fast.

```python
prev_oi = db.get_latest_oi("NIFTY", "2026-03-26")
# {(25600.0, "CE"): 3500000, (25600.0, "PE"): 2800000, ...}
```

---

#### `insert_options_chain(symbol, expiry, option_chain_response)`

Parse a raw DhanHQ option chain response and batch-insert into `options_chain`.

**Parameters**:

| Name | Type | Description |
|---|---|---|
| `symbol` | `str` | e.g. `"NIFTY"` |
| `expiry` | `str` | e.g. `"2026-03-26"` |
| `option_chain_response` | `dict` | Raw JSON from `POST /v2/optionchain` |

**Inserts**: One row per strike per option type.

**Timestamp**: `datetime.now(UTC)` — generated at insertion time.

**Logs**: `INFO` with row count on success, `ERROR` with traceback on failure.

**Raises**: Re-raises the original exception after logging.

> **Note**: This method parses the *raw API response* and inserts *all* strikes. This is different from `DhanDataFetcher.fetch_options_chain()` which pre-filters to ATM strikes and returns a `list[dict]`.

---

#### `insert_options_chain_rows(rows: list[dict])`

Batch-insert pre-parsed option chain rows (e.g. output of `DhanDataFetcher.fetch_options_chain()`).

**Parameters**:

| Name | Type | Description |
|---|---|---|
| `rows` | `list[dict]` | Each dict matches the `options_chain` schema |

**Usage**:

```python
chain_rows = fetcher.fetch_options_chain("NIFTY")
db.insert_options_chain_rows(chain_rows)
```

**Guard**: Logs warning and returns early if `rows` is empty.

**When to use which?**
- `insert_options_chain()` — when you have the raw DhanHQ API response and want to store *all* strikes
- `insert_options_chain_rows()` — when you have pre-parsed, ATM-filtered rows from `DhanDataFetcher` (this is what the pipeline uses)

---

#### `insert_underlying_ohlcv(rows: list[dict])`

Batch-insert OHLCV candle data.

**Parameters**:

| Name | Type | Description |
|---|---|---|
| `rows` | `list[dict]` | Each dict has: `timestamp`, `symbol`, `open`, `high`, `low`, `close`, `volume` |

**Usage**:

```python
candle = fetcher.fetch_ohlcv("NIFTY")
db.insert_underlying_ohlcv([candle])
```

**Guard**: Logs warning and returns early if `rows` is empty.

**Logs**: `INFO` with row count on success.

---

#### `insert_vix_data(rows: list[dict])`

Batch-insert VIX snapshots.

**Parameters**:

| Name | Type | Description |
|---|---|---|
| `rows` | `list[dict]` | Each dict has: `timestamp`, `vix_value` |

**Usage**:

```python
vix = fetcher.fetch_vix()
db.insert_vix_data([vix])
```

**Guard**: Logs warning and returns early if `rows` is empty.

**Logs**: `INFO` with row count on success.

---

## Common Patterns

### Typical Fetch → Store Loop

```python
from market_data import DhanDataFetcher
from database import SupabaseClient

fetcher = DhanDataFetcher()
db = SupabaseClient()

# 1. Fetch and store OHLCV
candle = fetcher.fetch_ohlcv("NIFTY")
if candle:
    db.insert_underlying_ohlcv([candle])

# 2. Fetch and store VIX
vix = fetcher.fetch_vix()
if vix:
    db.insert_vix_data([vix])

# 3. Fetch and store options chain (pre-filtered ATM rows)
chain_rows = fetcher.fetch_options_chain("NIFTY")
if chain_rows:
    db.insert_options_chain_rows(chain_rows)
```

> **Tip**: This is exactly what `pipeline.py`'s `main_job()` does for both NIFTY and SENSEX, with per-step error isolation.

### Error Handling Pattern

```python
import time
import logging

logger = logging.getLogger(__name__)

def safe_fetch_with_retry(fetch_fn, *args, max_retries=3, backoff=5):
    """Retry a fetch function with exponential backoff on rate-limit errors."""
    for attempt in range(1, max_retries + 1):
        try:
            return fetch_fn(*args)
        except RuntimeError as e:
            if "rate limit" in str(e).lower() and attempt < max_retries:
                wait = backoff * attempt
                logger.warning("Rate limit hit, retrying in %ds (attempt %d/%d)", wait, attempt, max_retries)
                time.sleep(wait)
            else:
                raise
```

---

*Last updated: 2026-03-21 · Phase 1 complete*
