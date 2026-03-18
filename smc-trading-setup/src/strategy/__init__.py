"""
Strategy Module — public API.

Multi-timeframe coordination, signal generation, and risk management.

Note: Multi-TF and signals modules import structlog, so we use lazy
loading to avoid issues with type checkers that cannot resolve it.
"""

# Risk functions don't depend on external packages — import directly
from src.strategy.risk import (
    calculate_position_size,
    calculate_stop_loss,
    calculate_targets,
    calculate_risk_reward,
    meets_minimum_rr,
)

__all__ = [
    "analyze_htf",
    "check_ltf_confirmation",
    "generate_signals",
    "calculate_position_size",
    "calculate_stop_loss",
    "calculate_targets",
    "calculate_risk_reward",
    "meets_minimum_rr",
]


def __getattr__(name: str):
    """Lazy-load strategy functions that depend on structlog."""
    if name == "analyze_htf":
        from src.strategy.multi_tf import analyze_htf
        return analyze_htf
    if name == "check_ltf_confirmation":
        from src.strategy.multi_tf import check_ltf_confirmation
        return check_ltf_confirmation
    if name == "generate_signals":
        from src.strategy.signals import generate_signals
        return generate_signals
    raise AttributeError(f"module 'src.strategy' has no attribute {name!r}")
