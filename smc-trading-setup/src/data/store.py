"""
Supabase data store for OHLCV candles and trade signals.

Handles:
- Caching OHLCV candle data (avoid re-fetching from DhanHQ).
- Storing and retrieving trade signals.
- Tracking active FVG zones.
"""

from datetime import datetime
from typing import Optional

import pandas as pd
import structlog
from supabase import create_client, Client

from src.config import (
    SUPABASE_KEY,
    SUPABASE_URL,
    SUPABASE_TABLES,
)
from src.models import Direction, FVG, Signal, SignalStatus
from src.utils.session import IST

logger = structlog.get_logger(__name__)


class SupabaseStore:
    """
    Supabase client for reading/writing OHLCV data and trade signals.

    Usage:
        store = SupabaseStore()
        store.save_candles(df, security_id="13", interval="5")
        df = store.load_candles(security_id="13", interval="5", limit=500)
    """

    def __init__(
        self,
        url: str = SUPABASE_URL,
        key: str = SUPABASE_KEY,
    ):
        """
        Initialize Supabase client.

        Args:
            url: Supabase project URL.
            key: Supabase service role key.

        Raises:
            ValueError: If credentials are missing.
        """
        if not url or not key:
            raise ValueError(
                "Supabase credentials missing. "
                "Set SUPABASE_URL and SUPABASE_KEY in your .env file."
            )

        self._client: Client = create_client(url, key)
        logger.info("supabase_store_initialized")

    # ------------------------------------------------------------------
    # OHLCV Candles
    # ------------------------------------------------------------------

    def save_candles(
        self,
        df: pd.DataFrame,
        security_id: str,
        interval: str,
    ) -> int:
        """
        Save OHLCV candles to Supabase, upserting on (security_id, interval, timestamp).

        Args:
            df: DataFrame with columns [timestamp, open, high, low, close, volume].
            security_id: DhanHQ security ID.
            interval: Candle interval (e.g., "5", "60").

        Returns:
            Number of rows upserted.
        """
        if df.empty:
            return 0

        table = SUPABASE_TABLES["candles"]
        rows = []

        for _, row in df.iterrows():
            ts = row["timestamp"]
            if isinstance(ts, datetime):
                ts = ts.isoformat()
            elif isinstance(ts, pd.Timestamp):
                ts = ts.isoformat()

            rows.append({
                "security_id": security_id,
                "interval": interval,
                "timestamp": str(ts),
                "open": float(row["open"]),
                "high": float(row["high"]),
                "low": float(row["low"]),
                "close": float(row["close"]),
                "volume": int(row["volume"]),
            })

        # Upsert in batches of 500
        batch_size = 500
        total_upserted = 0

        for i in range(0, len(rows), batch_size):
            batch = rows[i : i + batch_size]
            try:
                self._client.table(table).upsert(
                    batch,
                    on_conflict="security_id,interval,timestamp",
                ).execute()
                total_upserted += len(batch)
            except Exception as e:
                logger.error(
                    "candle_upsert_failed",
                    batch_start=i,
                    error=str(e),
                )

        logger.info(
            "candles_saved",
            count=total_upserted,
            security_id=security_id,
            interval=interval,
        )
        return total_upserted

    def load_candles(
        self,
        security_id: str,
        interval: str,
        from_date: Optional[datetime] = None,
        to_date: Optional[datetime] = None,
        limit: int = 1000,
    ) -> pd.DataFrame:
        """
        Load OHLCV candles from Supabase.

        Args:
            security_id: DhanHQ security ID.
            interval: Candle interval.
            from_date: Optional start date filter.
            to_date: Optional end date filter.
            limit: Maximum rows to return.

        Returns:
            DataFrame with columns [timestamp, open, high, low, close, volume],
            sorted chronologically.
        """
        table = SUPABASE_TABLES["candles"]

        query = (
            self._client.table(table)
            .select("timestamp, open, high, low, close, volume")
            .eq("security_id", security_id)
            .eq("interval", interval)
            .order("timestamp", desc=False)
            .limit(limit)
        )

        if from_date:
            query = query.gte("timestamp", from_date.isoformat())
        if to_date:
            query = query.lte("timestamp", to_date.isoformat())

        try:
            response = query.execute()
            data = response.data
        except Exception as e:
            logger.error("candle_load_failed", error=str(e))
            return pd.DataFrame(
                columns=["timestamp", "open", "high", "low", "close", "volume"]
            )

        if not data:
            return pd.DataFrame(
                columns=["timestamp", "open", "high", "low", "close", "volume"]
            )

        df = pd.DataFrame(data)
        df["timestamp"] = pd.to_datetime(df["timestamp"])

        if df["timestamp"].dt.tz is None:
            df["timestamp"] = df["timestamp"].dt.tz_localize(IST)

        return df.sort_values("timestamp").reset_index(drop=True)

    def get_latest_timestamp(
        self,
        security_id: str,
        interval: str,
    ) -> Optional[datetime]:
        """
        Get the most recent candle timestamp from Supabase.

        Used to determine where to resume data fetching from.

        Args:
            security_id: DhanHQ security ID.
            interval: Candle interval.

        Returns:
            Latest timestamp or None if no data exists.
        """
        table = SUPABASE_TABLES["candles"]

        try:
            response = (
                self._client.table(table)
                .select("timestamp")
                .eq("security_id", security_id)
                .eq("interval", interval)
                .order("timestamp", desc=True)
                .limit(1)
                .execute()
            )

            if response.data:
                ts = pd.to_datetime(response.data[0]["timestamp"])
                if ts.tzinfo is None:
                    ts = ts.tz_localize(IST)
                return ts.to_pydatetime()

        except Exception as e:
            logger.error("latest_timestamp_failed", error=str(e))

        return None

    # ------------------------------------------------------------------
    # Trade Signals
    # ------------------------------------------------------------------

    def save_signal(self, signal: Signal) -> Optional[str]:
        """
        Save a trade signal to Supabase.

        Args:
            signal: Signal dataclass instance.

        Returns:
            The inserted row ID, or None on failure.
        """
        table = SUPABASE_TABLES["signals"]

        row = {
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
            "timestamp": signal.timestamp.isoformat(),
            "htf_fvg_top": signal.htf_fvg.top,
            "htf_fvg_bottom": signal.htf_fvg.bottom,
            "htf_fvg_direction": signal.htf_fvg.direction.value,
            "ltf_trigger_type": signal.ltf_trigger.type.value,
            "ltf_trigger_direction": signal.ltf_trigger.direction.value,
            "ltf_trigger_level": signal.ltf_trigger.level,
        }

        try:
            response = self._client.table(table).insert(row).execute()
            if response.data:
                signal_id = response.data[0].get("id")
                logger.info(
                    "signal_saved",
                    signal_id=signal_id,
                    direction=signal.direction.value,
                    entry=signal.entry,
                    score=signal.score,
                )
                return signal_id
        except Exception as e:
            logger.error("signal_save_failed", error=str(e))

        return None

    def get_recent_signals(
        self,
        limit: int = 10,
        status: Optional[SignalStatus] = None,
    ) -> list[dict]:
        """
        Get recently generated trade signals.

        Args:
            limit: Maximum signals to return.
            status: Optional filter by status.

        Returns:
            List of signal dicts from Supabase.
        """
        table = SUPABASE_TABLES["signals"]

        query = (
            self._client.table(table)
            .select("*")
            .order("timestamp", desc=True)
            .limit(limit)
        )

        if status:
            query = query.eq("status", status.value)

        try:
            response = query.execute()
            return response.data or []
        except Exception as e:
            logger.error("signals_load_failed", error=str(e))
            return []

    def update_signal_status(
        self,
        signal_id: str,
        new_status: SignalStatus,
    ) -> bool:
        """
        Update the status of an existing signal.

        Args:
            signal_id: Supabase row ID.
            new_status: New SignalStatus value.

        Returns:
            True if update succeeded.
        """
        table = SUPABASE_TABLES["signals"]

        try:
            self._client.table(table).update(
                {"status": new_status.value}
            ).eq("id", signal_id).execute()

            logger.info(
                "signal_status_updated",
                signal_id=signal_id,
                new_status=new_status.value,
            )
            return True
        except Exception as e:
            logger.error(
                "signal_status_update_failed",
                signal_id=signal_id,
                error=str(e),
            )
            return False
