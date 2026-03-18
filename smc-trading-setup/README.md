# SMC Trading Setup

> **Smart Money Concepts (SMC) live signal engine for Indian markets (NSE)**
> Detects Fair Value Gaps, Order Blocks, Market Structure, and Liquidity — outputs trade signals with R:R targets in real-time.

---

## 🎯 Project Status

| Attribute | Value |
|---|---|
| **Phase** | 1 — Live Signals |
| **Language** | Python 3.11+ |
| **Instrument** | NIFTY 50 |
| **Timeframe** | 1H (HTF) → 5m (LTF) |
| **Output** | Live trade signals with R:R (no auto-execution) |
| **Database** | Supabase (cloud PostgreSQL) |
| **Data Source** | DhanHQ API |
| **Deployment** | Hostinger VPS |
| **Discord** | OpenClaw agent (separate system) |

---

## 📖 What It Does

This system runs during market hours (9:15–15:30 IST) on a VPS, detects institutional price imbalances (Fair Value Gaps) on the 1H timeframe, confirms entries on the 5m timeframe using Smart Money Concepts, and generates trade signals with risk-reward ratios. Signals are written to Supabase for OpenClaw to deliver via Discord.

### Core Features
- **FVG Detection** — 3-candle gap identification with displacement validation
- **Market Structure** — Break of Structure (BOS) + Change of Character (CHoCH)
- **Order Block Detection** — Last opposite candle before strong impulse
- **Liquidity Analysis** — Equal highs/lows + sweep detection
- **Multi-Timeframe** — HTF (1H) bias → LTF (5m) entry confirmation
- **FVG Quality Scoring** — 0–8 confluence-based scoring
- **Signal Generation** — Entry, SL, TP1/TP2/TP3 with R:R ratio
- **Live Runner** — Scheduled scan on each candle close during market hours

### Strategy Rules
- **Risk:** 0.5–1% per trade
- **Minimum R:R:** 1:2, target 1:3
- **Scale-out:** Breakeven at 1R → 50% at 2R → close at 3R
- **No-trade window:** 11:30–13:00 IST (low volume)
- **Single-use FVGs:** Discarded after signal generation

---

## 🏗️ Architecture

```
smc-trading-setup/
├── directives/                    # Architecture docs & decisions
│   ├── adr/                       # Architecture Decision Records
│   ├── briefs/                    # Problem briefs
│   └── research/                  # Research notes
├── src/
│   ├── config.py                  # Settings, constants, timeframes
│   ├── models.py                  # Core data models (Candle, FVG, OB, etc.)
│   ├── data/
│   │   ├── client.py              # DhanHQ API wrapper
│   │   └── store.py               # Supabase storage for OHLC + signals
│   ├── detection/
│   │   ├── swings.py              # Fractal-based swing H/L detection
│   │   ├── structure.py           # BOS + CHoCH detection
│   │   ├── fvg.py                 # FVG detection + displacement validation
│   │   ├── order_block.py         # Order Block detection
│   │   ├── liquidity.py           # Equal H/L + sweep detection
│   │   └── scorer.py              # FVG quality scoring (confluence)
│   ├── strategy/
│   │   ├── multi_tf.py            # HTF→LTF coordinator
│   │   ├── signals.py             # Trade signal generation
│   │   └── risk.py                # Position sizing, SL/TP, scale-out
│   ├── runner/
│   │   ├── live.py                # Live scan loop + scheduler
│   │   └── output.py              # Signal output (Supabase + JSON)
│   └── utils/
│       ├── session.py             # IST market hours, session filtering
│       └── indicators.py          # ATR, EMA, volume helpers
├── tests/                         # Unit + integration tests
├── tasks/                         # Backlog & sprint plans
├── .env.example
├── requirements.txt
├── pyproject.toml
└── README.md
```

---

## 🚀 Quick Start

### Prerequisites
- Python 3.11+
- DhanHQ API credentials
- Supabase project (URL + service key)

### Setup

```bash
# Clone the repository
git clone <repo-url>
cd smc-trading-setup

# Create virtual environment
python -m venv venv
source venv/bin/activate  # macOS/Linux

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env with your API keys
```

### Run Live Scanner

```bash
python -m src.runner.live
```

---

## 🔑 Environment Variables

| Variable | Description | Required |
|---|---|---|
| `DHAN_CLIENT_ID` | DhanHQ client ID | ✅ |
| `DHAN_ACCESS_TOKEN` | DhanHQ access token | ✅ |
| `SUPABASE_URL` | Supabase project URL | ✅ |
| `SUPABASE_KEY` | Supabase service role key | ✅ |

---

## 🚢 Deployment

- **Repository:** GitHub
- **Execution:** Hostinger VPS (run as systemd service or screen/tmux)
- **Discord Updates:** OpenClaw agent reads signals from Supabase
- **Database:** Supabase (cloud PostgreSQL — no local DB needed)
- **Backtesting:** User validates strategy manually in TradingView

---

## 📋 Phase Roadmap

| Phase | Stack | Scope | Goal |
|---|---|---|---|
| **1 (current)** | Python | 1 instrument, 1 TF pair, live signals | Validate live detection |
| 2 | Python | Multiple instruments, 2 TF pairs | Scale detection |
| 3 | Python | OpenClaw Discord integration | Automated alerts |
| 4 | **Python + Go** | Go for DhanHQ I/O, Python for detection | Concurrent multi-instrument scanning |
| 5 | Python + Go | ML-based FVG scoring | Probabilistic signal quality |

> **Why Go (not Rust)?** DhanHQ has an official Go SDK. Go goroutines handle concurrent API I/O naturally. Python stays for detection math (pandas/numpy).

---

## 📖 Data Quality

DhanHQ API responses are automatically sanitized:
- NaN/null OHLCV values → dropped
- Zero-price candles → dropped (holiday filler/API glitch)
- Corrupt candles (high < low, O/C outside H-L range) → dropped
- Negative volumes → dropped
- Duplicate timestamps → deduplicated
- Logs all cleaning with counts via structured logger

---

## 📚 Documentation

- [ADR-001: Language Selection](directives/adr/ADR-001_language-selection.md) — Python + Go hybrid roadmap
- [ADR-002: System Architecture](directives/adr/ADR-002_system-architecture.md) — ✅
- [Problem Brief](directives/briefs/TASK-001_fvg-trading-problem-brief.md)
- [Phase 1 Directive](directives/TASK-002_phase1-backtesting.md)
- [Task Backlog](tasks/BACKLOG.md)
- [Sprint Plan](tasks/SPRINT_PLAN.md)
- [**OpenClaw VPS Setup**](OPENCLAW_SETUP.md) — Full deployment guide with Supabase SQL schema

