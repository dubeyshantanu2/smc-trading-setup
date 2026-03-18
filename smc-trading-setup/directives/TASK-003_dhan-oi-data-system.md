# TASK-003 Dhan OI Data System
**Date:** 2026-03-18
**Status:** ready

## Goal
Build a Python CLI system to fetch and display Open Interest (OI) data for a user-selected underlying symbol using the Dhan Option Chain API, refreshing every 1 minute.

## Inputs
- `DHAN_ACCESS_TOKEN` and `DHAN_CLIENT_ID` from `.env`.
- User input: Underlying symbol.
- Dhan API Documentation: `https://dhanhq.co/docs/v2/option-chain/`.

## Tools / Scripts to Use
- Python `requests` library.
- `python-dotenv` for environment variable loading.

## Expected Output
- A Python CLI script in `src/data/` that continuously runs, fetching data every 60 seconds.
- Raw or formatted JSON output to stdout so OpenClaw can read it.

## Acceptance Criteria
- Script initializes by reading `.env`.
- Script runs in a continuous loop, fetching the latest OI data every 1 minute.
- Robust error handling prevents the script from crashing on intermittent network issues or API failures.
- CLI output format is parseable by other agents/systems (e.g., standard JSON or structured logging).
- Supabase integration is currently OUT OF SCOPE.

## Edge Cases
- Network disconnects during the 1-minute interval.
- Invalid or expired authorization token in `.env`.
- API returns 500 Internal Server Error or 429 Rate Limit error.
