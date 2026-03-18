# ADR — TASK-003 Dhan OI Data Fetcher
**Task ID:** TASK-003
**Date:** 2026-03-18
**Status:** draft

## Problem Statement
The system must fetch Open Interest (OI) data for a selected underlying symbol from the Dhan v2 Option Chain API. The output must be printed to the CLI in a structured format so that OpenClaw can read it. It must refresh every 1 minute, use `.env` for credentials, and include robust error handling. Supabase storage is deferred for later.

## Decision Made and Rationale
We will build a procedural Python CLI script `src/data/dhan_oi_fetcher.py`.
It will use `python-dotenv` for loading credentials and `requests` for HTTP calls.
A `while True` loop with a 60-second `time.sleep()` will power the continuous fetching.
We will output JSON to `stdout` to ensure structural compatibility with OpenClaw.

We use standard `requests` instead of complex async frameworks because the 1-minute refresh rate and single-symbol requirement are trivial and do not benefit from async overhead. A simple procedural approach is most maintainable for a CLI utility.

## Alternatives Considered and Why Rejected
- **Asyncio/aiohttp**: Rejected. No need for high concurrency.
- **DhanHQ SDK**: Rejected for now. Direct REST call with `requests` provides full control over the exact endpoint payload and error handling, reducing external dependencies.

## Component Boundaries and File Assignments
- `src/data/dhan_oi_fetcher.py`: The single executable script.
  - `class DhanOIFetcher`: Contains methods `get_expiry_list()` and `get_option_chain()`.
  - `def main()`: Handles argument parsing for the symbol, the infinite loop, and the `time.sleep(60)` pacing.
- `.env`: Stores `DHAN_ACCESS_TOKEN` and `DHAN_CLIENT_ID`.

## API Contracts (Input/Output Types)
- **Input:** Execution via CLI: `python src/data/dhan_oi_fetcher.py --scrip 13 --segment IDX_I` (or abstracting sym mapping if necessary).
- **Core Method:** `DhanOIFetcher.get_option_chain(underlying_scrip: int, underlying_seg: str, expiry: str) -> dict`
- **Output:** JSON printed to `stdout`, containing standard output like `{"timestamp": "...", "status": "success", "data": {...}}`.

## Performance and Security Considerations
- **Rate Limit:** Dhan limits to 1 req/3s. We will run once a minute, comfortably within limits.
- **Error Handling:** Extensive `try...except` blocks around `requests.post()` catching `requests.RequestException` to prevent the continuous loop from crashing on temporary network blips.
- **Security:** `.env` handles credentials. No secrets in code.

## Definition of Done
- `dhan_oi_fetcher.py` can be executed from the command line.
- Connects to Dhan API and prints the OI data as JSON.
- Refreshes every 60 seconds without exiting.
- Recovers gracefully from network or API errors.
