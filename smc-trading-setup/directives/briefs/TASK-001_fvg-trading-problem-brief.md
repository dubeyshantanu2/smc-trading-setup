# Problem Brief — SMC Trading Setup

**Date:** 07-03-2026
**Status:** clarified

---

## Problem Statement (Original)

Build a **signal generation system** for Indian markets (NSE) using Smart Money Concepts (SMC) — specifically Fair Value Gaps (FVG), Order Blocks, Break of Structure, Change of Character, and Liquidity detection — across two timeframe pairs, using the DhanHQ API.

## Problem Statement (Simplified)

> **Build a pattern detection engine that finds institutional price imbalances (FVGs) on higher timeframes, confirms entries on lower timeframes, and outputs trade signals with R:R — no auto-execution.**

---

## Issue Tree (Atomic Decomposition)

```mermaid
graph TD
    A["FVG Signal System"] --> B["Data Layer"]
    A --> C["Detection Engine"]
    A --> D["Strategy Logic"]
    A --> E["Signal Output"]

    B --> B1["DhanHQ API integration"]
    B --> B2["Multi-TF OHLC data fetch"]
    B --> B3["Data normalization & storage"]

    C --> C1["Market Structure<br/>HH/HL/LL/LH detection"]
    C --> C2["FVG Detection<br/>3-candle gap rule"]
    C --> C3["Order Block Detection"]
    C --> C4["BOS / CHoCH Detection"]
    C --> C5["Liquidity Detection"]

    D --> D1["HTF Bias<br/>Direction + zones"]
    D --> D2["LTF Confirmation<br/>Entry trigger"]
    D --> D3["FVG Scoring<br/>Confluence filters"]
    D --> D4["Multi-TF Alignment<br/>1H→5m, 15m→1m"]

    E --> E1["Signal alerts<br/>with R:R"]
    E --> E2["Backtesting<br/>Historical validation"]
```

---

## What We Know

### SMC Concepts Defined
| Concept | Definition | Detection Rule |
|---|---|---|
| **FVG (Bullish)** | Untraded zone between 3 candles | `Low[candle3] > High[candle1]` |
| **FVG (Bearish)** | Downside imbalance | `High[candle3] < Low[candle1]` |
| **Order Block** | Last opposite candle before strong impulse | Bearish candle → strong bullish move (or vice versa) |
| **BOS** | Break of previous swing H/L confirming trend | Close breaks previous swing high/low |
| **CHoCH** | First break of structure in opposite direction | Break of HL in uptrend or LH in downtrend |
| **Liquidity** | Stop-loss clusters at equal H/L | Equal highs/lows within tolerance |
| **Liquidity Sweep** | Price takes stops then reverses | Wick beyond level, close back inside |

### Strategy Framework (Confirmed by User)

| TF Pair | HTF | LTF | Usage |
|---|---|---|---|
| **Pair A** | 1H | 5m | Primary intraday setup |
| **Pair B** | 15m | 1m | Scalping setup |

### Key Rules (User-Confirmed)
- **Signal-only system** — generates trade signals with R:R, does NOT auto-execute trades
- **Intraday only** — no overnight positions, no session gap handling needed
- **Single-use FVGs** — once a setup is completed (signal generated with R:R), discard that FVG and find the next one
- **No-trade window:** 11:30 AM – 1:00 PM IST (low volume)
- **Separate project** from `alpha-echo-trade` — no TypeScript dependency
- **Language flexible** — Python, Rust, Go, or any DhanHQ-compatible language

### Target Instruments
- **Primary:** NIFTY 50, BANK NIFTY
- **Secondary:** FINNIFTY, Reliance, ICICI Bank, Axis Bank, HDFC Bank, Tata Motors

### Risk Rules
- Risk per trade: **0.5–1%** of account
- Minimum R:R — **1:2**, target **1:3**
- Scale out: breakeven at 1R → 50% at 2R → close at 3R

---

## Resolved Assumptions ✅

| # | Original Assumption | Resolution |
|---|---|---|
| 1 | DhanHQ provides sufficient data for 1H timeframes | ✅ Yes — 60m candles available, 5yr history |
| 2 | Language choice | ✅ Python recommended (ADR-001 approved), user is flexible |
| 3 | Backtesting first vs live signals | ✅ Signal-only system — backtesting for validation |
| 4 | Session gaps handling | ✅ Not needed — intraday only |
| 5 | F&O vs equity | ⚠️ Still open — but irrelevant for signal generation |
| 6 | Project relationship to alpha-echo-trade | ✅ Separate project |

---

## Edge Cases Identified

| # | Edge Case | Handling |
|---|---|---|
| 1 | **Gap-up / Gap-down opens** | Filter: first candle of session treated separately |
| 2 | **Market open volatility** (9:15–9:30) | Weight reduction on FVGs formed in first 15 min |
| 3 | **Multiple overlapping FVGs** | Use only the nearest unfilled FVG; discard used ones |
| 4 | **Partially filled FVGs** | FVG remains valid until fully filled or expired |
| 5 | **Low volume periods** (11:30–13:00) | **No signals generated** during this window (user confirmed) |
| 6 | **News events** | Flag but still generate signals — user decides manually |
| 7 | **Dividend / corporate action days** | Filter via adjusted OHLC data |

---

## ChatGPT Code — Reference Only

> [!NOTE]
> User confirmed the ChatGPT code snippets are **reference only**. All detection logic will be architected from scratch with proper ATR-relative thresholds, fractal swing detection, and session handling.

---

## Remaining Questions

All original clarifying questions have been answered by the user. No blockers remain.

---

## Recommended Next Step

| Step | Agent | Action |
|---|---|---|
| 1 | **Architect Agent** | ✅ ADR-002 system architecture (completed) |
| 2 | **Code Generator** | Implement detection engine with proper architecture |
| 3 | **QA Agent** | Backtest against known historical setups |
