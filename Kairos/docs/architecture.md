# Architecture — Kairos Scalping Environment Monitor

> This document explains the system design, data flow, and key decisions behind the Kairos data pipeline.

---

## System Overview

Kairos is a **market data ingestion pipeline** for Indian index options scalping. It solves one problem: getting clean, structured, real-time derivatives data into a queryable database as fast as the APIs allow.

```
┌──────────────────────────────────────────────────────────────────────┐
│                        KAIROS ARCHITECTURE                          │
│                                                                      │
│  ┌─────────┐     ┌──────────────────┐     ┌─────────────────────┐   │
│  │ DhanHQ  │────▶│  DhanDataFetcher  │────▶│   SupabaseClient    │   │
│  │  APIs   │     │ (market_data.py)  │     │   (database.py)     │   │
│  └─────────┘     └──────────────────┘     └────────┬────────────┘   │
│                                                      │               │
│                                                      ▼               │
│                                              ┌──────────────┐       │
│                                              │   Supabase    │       │
│                                              │  (PostgreSQL) │       │
│                                              └──────────────┘       │
└──────────────────────────────────────────────────────────────────────┘
```

---

## Component Details

### 1. DhanDataFetcher (`market_data.py`)

**Responsibility**: Fetch raw market data from DhanHQ and transform it into clean dictionaries matching our database schema.

**Key Design Decisions**:

- **Stateless per call**: Each `fetch_*()` method makes a fresh API call. No caching or state between calls. This keeps the class simple and leaves scheduling/caching decisions to the orchestration layer.

- **Schema-aligned output**: Every method returns data that maps 1:1 to a database table. No intermediate transformations needed before insertion.

- **IST timestamps everywhere**: Indian markets operate in IST. All timestamps are `datetime` objects with `tzinfo=IST` (UTC+05:30), serialised as ISO 8601 strings. This avoids timezone bugs in a pipeline that will never handle non-IST data.

- **ATM filtering on option chain**: DhanHQ returns the *entire* option chain (all strikes). For scalping, only strikes near ATM matter. We filter to ±10 strikes around the ATM price to reduce noise and database bloat. This is configurable via `ATM_STRIKE_RANGE`.

- **Symbol map pattern**: Rather than hardcoding security IDs throughout the code, `SYMBOL_MAP` provides a single lookup table. Adding a new index (e.g., BANKEX, FINNIFTY) is a one-line change.

#### Internal Flow — `fetch_options_chain()`

```
1. fetch_options_chain("NIFTY")
       │
       ▼
2. _get_nearest_weekly_expiry("NIFTY")
       │  → calls dhan.expiry_list(security_id=13, segment="IDX_I")
       │  → returns sorted list of expiry dates ["2026-03-26", "2026-04-02", ...]
       │  → picks the first one >= today → "2026-03-26"
       │
       ▼
3. dhan.option_chain(security_id=13, segment="IDX_I", expiry="2026-03-26")
       │  → returns full chain with all strikes
       │
       ▼
4. ATM Filtering
       │  → last_price = 25642.8
       │  → find strike closest to last_price → 25650.0
       │  → select strikes[ATM-10 : ATM+10]
       │
       ▼
5. Parse each strike's CE and PE contracts
       │  → extract: IV, delta, gamma, theta, vega, OI, volume, LTP, bid, ask
       │  → set oi_change = 0 (placeholder; pipeline computes the real value)
       │
       ▼
6. Return list[dict] (up to ~42 rows: 21 strikes × 2 option types)
```

#### Internal Flow — `fetch_ohlcv()`

```
1. fetch_ohlcv("NIFTY")
       │
       ▼
2. Compute time window: (now - 5 minutes) to now
       │  → "2026-03-21 14:25:00" to "2026-03-21 14:30:00"
       │
       ▼
3. dhan.intraday_minute_data(security_id="13", segment="IDX_I", ...)
       │  → returns parallel arrays: open[], high[], low[], close[], volume[], timestamp[]
       │
       ▼
4. Take the LAST element (index -1) from each array
       │  → this is the most recent completed 1-min candle
       │
       ▼
5. Convert epoch timestamp → IST datetime → ISO 8601 string
       │
       ▼
6. Return dict matching underlying_ohlcv schema
```

---

### 2. SupabaseClient (`database.py`)

**Responsibility**: Manage the Supabase connection and perform batch inserts into three tables.

**Key Design Decisions**:

- **Batch inserts only**: Each method accepts a list/batch of rows and inserts them in a single API call. No row-by-row inserts. This minimises network round-trips and is essential for high-frequency data.

- **Fail-fast with logging**: On any database error, the full exception traceback is logged via `logger.exception()`, then the exception is re-raised. This ensures:
  1. The error is always recorded (even if the caller swallows it)
  2. The caller can decide whether to retry, skip, or abort

- **No ORM**: We use the Supabase Python client directly (`client.table("x").insert(rows).execute()`). An ORM would add complexity without benefit — our schema is fixed and our operations are simple inserts.

- **Two insertion patterns**:
  - `insert_underlying_ohlcv()` and `insert_vix_data()` accept pre-formatted rows (output of `DhanDataFetcher`)
  - `insert_options_chain()` accepts the *raw API response* and parses it internally — this was designed for scenarios where you want to store the full chain without ATM filtering
  - `insert_options_chain_rows()` accepts pre-parsed rows (output of `DhanDataFetcher.fetch_options_chain()`) — used by the pipeline for ATM-filtered data

---

## Database Design

### Why These Three Tables?

| Table | Captures | Scalping Use |
|---|---|---|
| `options_chain` | Strike-level derivatives data | OI buildup/unwinding, IV skew, Greek exposure |
| `underlying_ohlcv` | Price action of the index | Entry/exit timing, trend detection |
| `vix_data` | Market-wide fear gauge | Volatility regime (low/normal/high VIX affects premium decay) |

### Timestamp Strategy

All tables use `TIMESTAMPTZ` (PostgreSQL timestamp with timezone). Timestamps originate in IST from `market_data.py` and are stored with timezone information, so queries can work in any timezone without conversion errors.

### OI Change Calculation

`oi_change` represents the **minute-over-minute change in Open Interest**, computed in the pipeline layer:

```
pipeline.py  main_job()
    │
    ├── fetch_options_chain("NIFTY")      → rows with oi_change = 0
    ├── db.get_latest_oi("NIFTY", expiry) → {(strike, type): prev_oi}
    ├── _apply_oi_change(rows, prev_oi)   → mutate rows in-place
    │       oi_change = current_oi - previous_snapshot_oi
    │       (0 if no previous snapshot exists)
    └── db.insert_options_chain_rows(rows)
```

**Why not compute in `market_data.py`?** The fetcher is stateless — it has no database access and shouldn't. The pipeline is where fetch and storage meet, so it's the natural place for cross-snapshot comparisons.

**Efficiency**: `get_latest_oi()` executes a single Supabase query ordered by `timestamp DESC` with a `LIMIT 200`, filtered on `symbol` + `expiry`. It returns at most one OI value per `(strike, option_type)` pair by keeping only the first occurrence (newest). For ~42 active rows this completes in a single round-trip.

**First run of the day (09:15)**: No previous data exists → `get_latest_oi()` returns an empty dict → all `oi_change` values stay at `0`.

---

## Error Handling Strategy

```
API Call
   │
   ├── Success → log INFO → return data
   │
   ├── Rate Limit (DH-904, 805)
   │      → log WARNING with full response
   │      → raise RuntimeError
   │      → caller should implement backoff/retry
   │
   ├── Empty Data (no candles, no VIX, empty chain)
   │      → log WARNING
   │      → return empty dict/list
   │      → caller decides whether to retry
   │
   └── Any Other Exception
          → log ERROR with full traceback (logger.exception)
          → re-raise original exception
```

**Why re-raise instead of returning None?**

Silent failures in a data pipeline are dangerous — you might miss data gaps for hours before noticing. By re-raising, we force the orchestration layer to explicitly handle each failure mode.

---

## Security Considerations

1. **Credentials in `.env`**: Never committed to version control. `.env.example` has safe placeholders.
2. **Supabase Key scope**: Use the `service_role` key for server-side inserts (bypasses RLS). Use `anon` key only if RLS policies are configured.
3. **No user input in queries**: All table names and column names are hardcoded string literals. No SQL injection surface.

---

## Adding a New Index

To support a new underlying (e.g., BANKNIFTY):

1. Find the Dhan security ID from the [instruments list](https://dhanhq.co/docs/v2/instruments/)
2. Add an entry to `SYMBOL_MAP` in `market_data.py`:

```python
SYMBOL_MAP = {
    "NIFTY": { ... },
    "SENSEX": { ... },
    "BANKNIFTY": {
        "security_id": "25",
        "exchange_segment": "IDX_I",
        "instrument_type": "INDEX",
    },
}
```

3. That's it — all three `fetch_*()` methods and all DB insert methods automatically support the new symbol.
4. If you want the pipeline to fetch it automatically, add it to `SYMBOLS` in `pipeline.py`:

```python
SYMBOLS = ["NIFTY", "SENSEX", "BANKNIFTY"]
```

---

*Last updated: 2026-03-21 · Phase 1 complete*
