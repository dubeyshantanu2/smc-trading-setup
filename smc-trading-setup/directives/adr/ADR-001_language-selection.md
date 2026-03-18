# ADR-001: Language Selection

**Date:** 07-03-2026 | **Status:** ✅ approved

**Decision:** Python 3.11+ (Phase 1–2), graduate to **Python + Go hybrid** when scaling beyond 100 instruments.

## Why Go (not Rust)?

| Factor | Go | Rust |
|---|---|---|
| **DhanHQ SDK** | ✅ Official Go SDK available | ❌ No official SDK |
| **Learning curve** | Moderate (1–2 weeks productive) | Steep (months to proficient) |
| **Concurrency** | Goroutines — perfect for multi-instrument scanning | Excellent but complex ownership model |
| **Build** | Single binary, fast compilation | Single binary, slow compilation |
| **Deployment** | Simple — drop binary on VPS | Same, but more complex toolchain |

## Hybrid Architecture (Phase 4+)

```
┌─────────────────────────────────────────────────┐
│                   Python Layer                   │
│   Detection Engine · Strategy · Scoring · ML     │
│   (pandas, numpy — hard to replace)              │
└─────────────────────┬───────────────────────────┘
                      │ gRPC / subprocess
┌─────────────────────▼───────────────────────────┐
│                    Go Layer                      │
│   DhanHQ API client · Multi-instrument scanner   │
│   WebSocket feeds · Concurrency orchestration    │
└─────────────────────────────────────────────────┘
```

**When to switch:** When Python's GIL becomes a bottleneck scanning 100+ instruments concurrently. The Go layer handles I/O-bound API calls; Python keeps the math-heavy detection.

**Full analysis:** See brain artifact `implementation_plan.md`.
