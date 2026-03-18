"""
Signal output: writes trade signals to Supabase and/or JSON file.

This is the output layer that OpenClaw reads from.
Supports: Supabase table, JSON file, or both.
"""

import json
import os
from datetime import datetime
from pathlib import Path

import structlog

from src.models import Signal, SignalStatus
from src.config import V1_CONFIG
from src.data.store import SupabaseStore

logger = structlog.get_logger(__name__)


class SignalOutput:
    """
    Emit trade signals to configured output destinations.

    Supports:
    - Supabase: writes to trade_signals table
    - JSON: appends to a local JSON file
    - Both: writes to both destinations
    """

    def __init__(
        self,
        store: SupabaseStore | None = None,
        output_mode: str = V1_CONFIG["output_mode"],
        json_path: str = V1_CONFIG["signal_json_path"],
    ):
        """
        Initialize signal output.

        Args:
            store: SupabaseStore instance (required for supabase/both modes).
            output_mode: "supabase", "json", or "both".
            json_path: Path for JSON file output.
        """
        self._store = store
        self._output_mode = output_mode
        self._json_path = Path(json_path)

        # Ensure JSON output directory exists
        self._json_path.parent.mkdir(parents=True, exist_ok=True)

    def emit(self, signal: Signal) -> bool:
        """
        Emit a signal to all configured destinations.

        Args:
            signal: The Signal to output.

        Returns:
            True if at least one output succeeded.
        """
        success = False

        if self._output_mode in ("supabase", "both"):
            success = self._emit_supabase(signal) or success

        if self._output_mode in ("json", "both"):
            success = self._emit_json(signal) or success

        if success:
            signal.status = SignalStatus.ACTIVE
            logger.info(
                "signal_emitted",
                direction=signal.direction.value,
                entry=signal.entry,
                score=signal.score,
                output_mode=self._output_mode,
            )

        return success

    def emit_batch(self, signals: list[Signal]) -> int:
        """
        Emit multiple signals.

        Args:
            signals: List of signals to output.

        Returns:
            Count of successfully emitted signals.
        """
        count = 0
        for signal in signals:
            if self.emit(signal):
                count += 1
        return count

    def _emit_supabase(self, signal: Signal) -> bool:
        """Write signal to Supabase trade_signals table."""
        if self._store is None:
            logger.error("supabase_store_not_configured")
            return False

        try:
            signal_id = self._store.save_signal(signal)
            if signal_id:
                signal.id = signal_id
                return True
        except Exception as e:
            logger.error("supabase_emit_failed", error=str(e))

        return False

    def _emit_json(self, signal: Signal) -> bool:
        """Append signal to a local JSON file for OpenClaw to read."""
        try:
            signal_dict = _signal_to_dict(signal)

            # Read existing signals
            existing = []
            if self._json_path.exists():
                with open(self._json_path, "r") as f:
                    try:
                        existing = json.load(f)
                    except json.JSONDecodeError:
                        existing = []

            existing.append(signal_dict)

            # Write back
            with open(self._json_path, "w") as f:
                json.dump(existing, f, indent=2, default=str)

            logger.info("signal_written_to_json", path=str(self._json_path))
            return True

        except Exception as e:
            logger.error("json_emit_failed", error=str(e))
            return False


def _signal_to_dict(signal: Signal) -> dict:
    """Convert a Signal to a JSON-serializable dict."""
    return {
        "direction": signal.direction.value,
        "entry": signal.entry,
        "stop_loss": signal.stop_loss,
        "tp1": signal.tp1,
        "tp2": signal.tp2,
        "tp3": signal.tp3,
        "risk_reward": signal.risk_reward,
        "score": signal.score,
        "instrument": signal.instrument,
        "tf_pair": signal.tf_pair,
        "status": signal.status.value,
        "timestamp": signal.timestamp.isoformat() if signal.timestamp else None,
        "fvg": {
            "direction": signal.htf_fvg.direction.value,
            "top": signal.htf_fvg.top,
            "bottom": signal.htf_fvg.bottom,
            "midpoint": signal.htf_fvg.midpoint,
            "score": signal.htf_fvg.score,
        },
        "trigger": {
            "type": signal.ltf_trigger.type.value,
            "direction": signal.ltf_trigger.direction.value,
            "level": signal.ltf_trigger.level,
        },
    }
