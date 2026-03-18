# Sprint Plan — Phase 1, Session #1

**Date:** 07-03-2026
**Goal:** Bootstrap project and implement live FVG signal engine for NIFTY 50

---

## Sprint Scope

### Sprint 1A — Foundation (this session)
> Bootstrap project, implement core models, utils, and data layer

| Order | Task | Dependencies | Est. Effort |
|---|---|---|---|
| 1 | TASK-002: Project bootstrap | None | Small |
| 2 | TASK-003: Core models | TASK-002 | Small |
| 3 | TASK-004: Config | TASK-002 | Small |
| 4 | TASK-005: Session utils | TASK-003 | Small |
| 5 | TASK-006: Indicator utils | TASK-003 | Small |
| 6 | TASK-007: DhanHQ client | TASK-003, TASK-004 | Medium |
| 7 | TASK-008: Supabase store | TASK-003, TASK-004 | Medium |

### Sprint 1B — Detection Engine (next session)
> Implement all pattern detection modules

| Order | Task | Dependencies | Est. Effort |
|---|---|---|---|
| 8 | TASK-009: Swing detection | TASK-005, TASK-006 | Medium |
| 9 | TASK-010: FVG detection | TASK-006, TASK-009 | Medium |
| 10 | TASK-011: Market structure | TASK-009 | Medium |
| 11 | TASK-012: Order blocks | TASK-011 | Medium |
| 12 | TASK-013: Liquidity | TASK-009 | Medium |

### Sprint 1C — Strategy & Live Runner (following session)
> Wire strategy modules, build live runner, deploy to VPS

| Order | Task | Dependencies | Est. Effort |
|---|---|---|---|
| 13 | TASK-014: FVG scorer | TASK-010, TASK-011, TASK-012, TASK-013 | Medium |
| 14 | TASK-015: Multi-TF coordinator | TASK-014 | Large |
| 15 | TASK-016: Signal generation | TASK-015 | Medium |
| 16 | TASK-017: Risk management | TASK-016 | Small |
| 17 | TASK-018: Live runner | TASK-016, TASK-017 | Large |
| 18 | TASK-019: Signal output | TASK-018 | Medium |
| 19 | TASK-020: Logging & error handling | TASK-018 | Medium |
| 20 | TASK-021: Integration test | All above | Large |

---

## Definition of Done (Phase 1)
- [ ] All detection modules produce correct output on live NIFTY 50 data
- [ ] FVG scoring produces different scores for high vs low quality setups
- [ ] Live runner scans on each new candle close during market hours
- [ ] No signals during 11:30–13:00 IST no-trade window
- [ ] Signals written to Supabase + JSON output for OpenClaw
- [ ] System handles API errors, retries, and graceful shutdown
- [ ] Code pushed to GitHub, running on Hostinger VPS

---

## Deployment Notes
- **Repository:** GitHub
- **Execution:** Hostinger VPS (pulled via git, run as systemd service or screen)
- **Discord Updates:** OpenClaw agent reads signals from Supabase/JSON
- **Database:** Supabase (cloud PostgreSQL)
- **Backtesting:** User validates strategy in TradingView (not in code)
