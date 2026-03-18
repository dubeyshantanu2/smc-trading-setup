"""
Live signal scanner — main entry point.

Runs during market hours (9:15–15:30 IST) on the Hostinger VPS.
Scans for FVG setups on each LTF (5m) candle close.
Gracefully handles shutdown, API errors, and VPS restarts.

Usage:
    python -m src.runner.live
"""

import signal as signal_mod
import sys
import time
from datetime import datetime, timedelta

import logging
import structlog

from src.config import V1_CONFIG, LOG_LEVEL
from src.data.client import DhanClient
from src.data.store import SupabaseStore
from src.strategy.signals import generate_signals
from src.runner.output import SignalOutput
from src.utils.session import (
    IST,
    is_market_open,
    is_trading_day,
    now_ist,
    seconds_until_market_open,
    next_candle_close_time,
)

# ---------------------------------------------------------------------------
# Configure structured logging
# ---------------------------------------------------------------------------
structlog.configure(
    processors=[
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.add_log_level,
        structlog.dev.ConsoleRenderer(),
    ],
    wrapper_class=structlog.make_filtering_bound_logger(
        getattr(logging, LOG_LEVEL, logging.INFO)
    ),
)

logger = structlog.get_logger("fvg_runner")


class LiveRunner:
    """
    Live FVG scanner that runs during market hours.

    Lifecycle:
    1. On startup: fetch historical data to warm up detection.
    2. During market hours: scan every LTF candle close.
    3. After market close: sleep until next trading day.
    4. On SIGTERM/SIGINT: graceful shutdown.
    """

    def __init__(self):
        """Initialize all components."""
        self._running = False

        # Initialize components
        logger.info("initializing_components")
        self._dhan = DhanClient()
        self._store = SupabaseStore()
        self._output = SignalOutput(store=self._store)

        # Register signal handlers for graceful shutdown
        signal_mod.signal(signal_mod.SIGTERM, self._handle_shutdown)
        signal_mod.signal(signal_mod.SIGINT, self._handle_shutdown)

        logger.info("live_runner_initialized", instrument=V1_CONFIG["instrument"])

    def run(self):
        """
        Main loop: scan during market hours, sleep otherwise.

        This is the top-level entry point. It runs indefinitely
        until a shutdown signal is received.
        """
        self._running = True
        logger.info("live_runner_started")

        while self._running:
            try:
                if not is_trading_day():
                    wait = seconds_until_market_open()
                    logger.info("weekend_detected", sleeping_seconds=wait)
                    self._sleep(min(wait, 3600))  # Check hourly
                    continue

                if not is_market_open():
                    wait = seconds_until_market_open()
                    logger.info(
                        "market_closed",
                        next_open_in_seconds=wait,
                    )
                    self._sleep(min(wait, 60))  # Check every minute near open
                    continue

                # Market is open — run scan cycle
                self._scan_cycle()

                # Wait until next LTF candle close
                ltf_interval = int(V1_CONFIG["ltf_interval"])
                next_close = next_candle_close_time(ltf_interval)
                wait = (next_close - now_ist()).total_seconds()

                if wait > 0:
                    logger.info(
                        "waiting_for_next_candle",
                        interval=f"{ltf_interval}m",
                        next_close=next_close.strftime("%H:%M"),
                        wait_seconds=round(wait),
                    )
                    self._sleep(wait)

            except KeyboardInterrupt:
                self._handle_shutdown(None, None)
            except Exception as e:
                logger.error("scan_cycle_error", error=str(e), exc_info=True)
                self._sleep(30)  # Brief pause before retry

        logger.info("live_runner_stopped")

    def _scan_cycle(self):
        """
        Execute one scan cycle: fetch latest data, run detection, generate signals.
        """
        logger.info("scan_cycle_started", time=now_ist().strftime("%H:%M"))

        try:
            # 1. Fetch latest HTF data
            htf_interval = V1_CONFIG["htf_interval"]
            ltf_interval = V1_CONFIG["ltf_interval"]
            security_id = V1_CONFIG["security_id"]

            df_htf = self._fetch_latest_data(security_id, htf_interval)
            df_ltf = self._fetch_latest_data(security_id, ltf_interval)

            if df_htf.empty or df_ltf.empty:
                logger.warning("insufficient_data")
                return

            # 2. Generate signals
            signals = generate_signals(df_htf, df_ltf)

            # 3. Output signals
            if signals:
                emitted = self._output.emit_batch(signals)
                logger.info(
                    "scan_cycle_complete",
                    signals_generated=len(signals),
                    signals_emitted=emitted,
                )
            else:
                logger.info("scan_cycle_complete", signals_generated=0)

        except Exception as e:
            logger.error("scan_cycle_failed", error=str(e), exc_info=True)

    def _fetch_latest_data(
        self,
        security_id: str,
        interval: str,
    ):
        """
        Fetch the latest candle data, using Supabase cache when possible.

        Strategy:
        1. Check Supabase for the most recent cached timestamp.
        2. Fetch only new data from DhanHQ (incremental update).
        3. Cache the new data to Supabase.
        4. Return the combined dataset.
        """
        import pandas as pd

        buffer = V1_CONFIG["candle_buffer"]

        # Check cache
        latest_cached = self._store.get_latest_timestamp(security_id, interval)

        if latest_cached:
            # Fetch only new data since last cache
            from_date = latest_cached + timedelta(minutes=1)
            new_data = self._dhan.fetch_ohlc(
                security_id=security_id,
                interval=interval,
                from_date=from_date,
            )

            if not new_data.empty:
                self._store.save_candles(new_data, security_id, interval)

            # Load full buffer from cache
            df = self._store.load_candles(
                security_id=security_id,
                interval=interval,
                limit=buffer,
            )
        else:
            # Cold start: fetch full history
            logger.info(
                "cold_start_fetch",
                security_id=security_id,
                interval=interval,
                days=V1_CONFIG["history_days"],
            )
            df = self._dhan.fetch_ohlc(
                security_id=security_id,
                interval=interval,
            )
            if not df.empty:
                self._store.save_candles(df, security_id, interval)

        return df

    def _sleep(self, seconds: float):
        """Interruptible sleep — checks self._running periodically."""
        end_time = time.time() + seconds
        while time.time() < end_time and self._running:
            time.sleep(min(1.0, end_time - time.time()))

    def _handle_shutdown(self, signum, frame):
        """Graceful shutdown on SIGTERM/SIGINT."""
        logger.info("shutdown_requested", signal=signum)
        self._running = False


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    """Main entry point for the live scanner."""
    logger.info(
        "fvg_trading_setup",
        phase=1,
        instrument=V1_CONFIG["instrument"],
        htf=f"{V1_CONFIG['htf_interval']}m",
        ltf=f"{V1_CONFIG['ltf_interval']}m",
    )

    runner = LiveRunner()
    runner.run()


if __name__ == "__main__":
    main()
