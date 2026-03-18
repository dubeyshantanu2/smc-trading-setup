"""
Runner Module — public API.

Live scanner and signal output.

Note: Imports are inlined to avoid pulling heavy external dependencies
(structlog, dhanhq, supabase) at module initialisation.
"""

__all__ = [
    "LiveRunner",
    "main",
    "SignalOutput",
]


def __getattr__(name: str):
    """Lazy-load runner classes to avoid import-time side effects."""
    if name == "LiveRunner":
        from src.runner.live import LiveRunner
        return LiveRunner
    if name == "main":
        from src.runner.live import main
        return main
    if name == "SignalOutput":
        from src.runner.output import SignalOutput
        return SignalOutput
    raise AttributeError(f"module 'src.runner' has no attribute {name!r}")
