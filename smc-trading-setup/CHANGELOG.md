# CHANGELOG

All notable changes to this project will be documented in this file.

## [0.1.0] — 07-03-2026

### Added
- **Complete Phase 1 implementation** — 24 source files across 3 sprints
  - Core: `models.py` (9 dataclasses/enums), `config.py` (V1_CONFIG)
  - Utils: `session.py` (IST market hours), `indicators.py` (ATR/EMA/volume)
  - Data: `client.py` (DhanHQ + retry + data validation), `store.py` (Supabase OHLC + signals)
  - Detection: `swings.py`, `fvg.py`, `structure.py`, `order_block.py`, `liquidity.py`, `scorer.py`
  - Strategy: `multi_tf.py`, `signals.py`, `risk.py`
  - Runner: `live.py` (market-hours scanner), `output.py` (Supabase + JSON dual output)
- **DhanHQ data validation** — 7-rule sanitizer: NaN, zero-price, H<L, O/C range, negative volume, duplicates
- **OPENCLAW_SETUP.md** — VPS deployment guide with Supabase SQL schema + systemd service
- **ADR-001 updated** — Python + Go hybrid roadmap (not Rust)
- **Architecture Decision Records**
  - ADR-001: Language Selection — Python 3.11+ → Go hybrid at scale
  - ADR-002: System Architecture — Supabase + live runner
- **Problem Brief** (TASK-001)
- **Phase 1 Directive** (TASK-002) — live signal scope: NIFTY 50, 1H→5m
- **Task Backlog** — 20 tasks, **Sprint Plan** — 3 sub-sprints
- **README.md** — full project docs with data quality section

### Changed
- Database: **Supabase** replaces SQLite
- Scope: **Live signals** replace backtesting (user validates in TradingView)
- Phase 4 roadmap: **Go** replaces Rust (DhanHQ has official Go SDK)

### Removed
- `backtest/` module — replaced by `runner/`
- `data/aggregator.py` — DhanHQ provides 60m candles directly
- `vectorbt` dependency
