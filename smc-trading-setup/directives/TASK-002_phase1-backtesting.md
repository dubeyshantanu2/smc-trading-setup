# TASK-002 Phase 1: FVG Live Signal Engine

**Date:** 07-03-2026
**Status:** ready

## Goal
Build a live FVG detection + signal generation pipeline for NIFTY 50 using the 1H → 5m timeframe pair. The system runs during market hours on a Hostinger VPS, detects setups in real-time, and outputs signals that OpenClaw picks up for Discord alerts.

## Inputs
- DhanHQ API credentials (API key + access token)
- Supabase project URL + service key
- NIFTY 50 security ID: `13` (DhanHQ)
- Live 1H and 5m OHLCV data from DhanHQ API
- Strategy parameters from ADR-002 `V1_CONFIG`

## Tools / Scripts to Use
- `dhanhq` Python SDK — OHLC data fetching
- `supabase-py` — Cloud PostgreSQL for OHLC caching + signal storage
- `pandas` — DataFrame operations for detection
- `ta` or manual — ATR, EMA calculations
- `schedule` or `APScheduler` — Market hours scheduling
- `python-dotenv` — Environment configuration

## Expected Output
1. **Detection engine** producing FVGs, BOS/CHoCH, OBs, liquidity levels from live candle data
2. **Signal generator** outputting trade signals with entry, SL, TP1-TP3, and R:R ratio
3. **Signal output** written to Supabase `signals` table + JSON file for OpenClaw consumption
4. **Live runner** that scans on each new candle close during market hours (9:15–15:30 IST)
5. **All code** pushed to GitHub, running on Hostinger VPS

## Acceptance Criteria
- [ ] System starts automatically and scans during market hours (9:15–15:30 IST)
- [ ] FVG detection correctly identifies gaps matching manual chart analysis
- [ ] BOS/CHoCH detection aligns with visual market structure
- [ ] No signals generated during 11:30–13:00 IST no-trade window
- [ ] FVGs are single-use (discarded after signal generation)
- [ ] Minimum 2:1 R:R filter applied to all signals
- [ ] Signals written to Supabase + output file for OpenClaw
- [ ] System handles API errors gracefully with retry + logging
- [ ] Clean shutdown on SIGTERM (VPS restart safe)

## Edge Cases
- Gap-up/gap-down opens — first candle weighted differently
- Opening volatility (9:15–9:30) — reduced FVG weight
- Multiple overlapping FVGs — use nearest unfilled only
- Partially filled FVGs — remain valid until fully filled
- Low volume 11:30–13:00 — no signal generation
- API rate limits on DhanHQ — implement retry with backoff
- VPS restart mid-session — resume from last known state via Supabase
- Weekend/holiday handling — no scans outside trading days

## Phase 1 Constraints
- **1 instrument only:** NIFTY 50
- **1 TF pair only:** 1H (HTF) → 5m (LTF)
- **Live signals only:** No backtesting (user validates in TradingView)
- **Supabase:** Cloud database for OHLC caching + signal storage
- **Discord delivery:** OpenClaw handles this — we just write signals to DB/file
