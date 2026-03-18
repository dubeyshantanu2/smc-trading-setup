"""
Data Module — public API.

DhanHQ API client and Supabase storage layer.

Runtime imports are lazy-loaded via ``__getattr__`` to avoid pulling heavy
external dependencies (dhanhq, supabase) at module initialisation.
The ``TYPE_CHECKING`` block gives Pyre / mypy the real type information.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.data.client import DhanClient as DhanClient
    from src.data.store import SupabaseStore as SupabaseStore

__all__ = [
    "DhanClient",
    "SupabaseStore",
]


def __getattr__(name: str):
    """Lazy-load data classes to avoid import-time side effects."""
    if name == "DhanClient":
        from src.data.client import DhanClient
        return DhanClient
    if name == "SupabaseStore":
        from src.data.store import SupabaseStore
        return SupabaseStore
    raise AttributeError(f"module 'src.data' has no attribute {name!r}")
