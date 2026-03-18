# Task Backlog — SMC Trading Setup

**Last Updated:** 07-03-2026
**Phase:** 1 (Live Signals)
**Scope:** NIFTY 50 · 1H → 5m · Python · Hostinger VPS

---

## Priority Legend
- 🔴 **P0** — Blocking everything else
- 🟠 **P1** — Required for core pipeline
- 🟡 **P2** — Detection engine (core value)
- 🟢 **P3** — Strategy + scoring
- 🔵 **P4** — Live runner + signal output

---

## Phase 1 Tasks

### 🔴 P0 — Foundation

| Task | Description | Status | Assigned To |
|---|---|---|---|
| TASK-002 | Project bootstrap: `pyproject.toml`, `requirements.txt`, `.env.example`, directory scaffold | `ready` | Code Generator |
| TASK-003 | Core data models: `models.py` (Candle, FVG, OB, Signal dataclasses) | `ready` | Code Generator |
| TASK-004 | Configuration: `config.py` with Phase 1 defaults (NIFTY 50, 1H→5m only) | `ready` | Code Generator |

### 🟠 P1 — Utilities & Data Layer

| Task | Description | Status | Assigned To |
|---|---|---|---|
| TASK-005 | Session utils: `utils/session.py` (IST market hours, no-trade window, session filter) | `ready` | Code Generator |
| TASK-006 | Indicator utils: `utils/indicators.py` (ATR, EMA, volume helpers) | `ready` | Code Generator |
| TASK-007 | DhanHQ API client: `data/client.py` (fetch OHLC candles, handle pagination) | `ready` | Code Generator |
| TASK-008 | Supabase store: `data/store.py` (OHLC cache + signals table, read/write) | `ready` | Code Generator |

### 🟡 P2 — Detection Engine

| Task | Description | Status | Assigned To |
|---|---|---|---|
| TASK-009 | Swing detection: `detection/swings.py` (fractal-based ±5 candles) | `ready` | Code Generator |
| TASK-010 | FVG detection: `detection/fvg.py` (3-candle gap + displacement validation) | `ready` | Code Generator |
| TASK-011 | Market structure: `detection/structure.py` (BOS + CHoCH detection) | `ready` | Code Generator |
| TASK-012 | Order blocks: `detection/order_block.py` (last opposite candle before impulse) | `ready` | Code Generator |
| TASK-013 | Liquidity: `detection/liquidity.py` (equal H/L + sweep detection) | `ready` | Code Generator |

### 🟢 P3 — Scoring & Strategy

| Task | Description | Status | Assigned To |
|---|---|---|---|
| TASK-014 | FVG scorer: `detection/scorer.py` (0–8 confluence score) | `ready` | Code Generator |
| TASK-015 | Multi-TF coordinator: `strategy/multi_tf.py` (HTF bias → LTF confirmation) | `ready` | Code Generator |
| TASK-016 | Signal generation: `strategy/signals.py` (entry/SL/TP with R:R) | `ready` | Code Generator |
| TASK-017 | Risk management: `strategy/risk.py` (position sizing, scale-out rules) | `ready` | Code Generator |

### 🔵 P4 — Live Runner & Output

| Task | Description | Status | Assigned To |
|---|---|---|---|
| TASK-018 | Live runner: `runner.py` (scheduler, scan loop, market hours awareness) | `ready` | Code Generator |
| TASK-019 | Signal output: Write signals to Supabase `signals` table + JSON for OpenClaw | `ready` | Code Generator |
| TASK-020 | Logging & error handling: Structured logging, retry logic, graceful shutdown | `ready` | Code Generator |
| TASK-021 | Integration test: Full pipeline test with live NIFTY data on VPS | `ready` | QA Agent |

---

## Out of Scope (Phase 2+)
- Backtesting engine (user validates in TradingView)
- Multiple instruments (BANKNIFTY, FINNIFTY, stocks)
- Second TF pair (15m → 1m)
- Discord integration code (OpenClaw handles this)
- Auto-execution / broker integration
- Rust/performance optimization
