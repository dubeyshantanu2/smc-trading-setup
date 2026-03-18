"""
DhanHQ API client for fetching OHLCV candle data.

Handles:
- Fetching historical candles for any supported interval.
- Pagination across DhanHQ's 90-day batch limit.
- Retry with exponential backoff on transient failures.
- Normalizing API response into a clean pandas DataFrame.
"""

import time as time_mod
from datetime import datetime, timedelta
from typing import Optional

import pandas as pd
import structlog

from dhanhq import dhanhq

from src.config import (
    DHAN_ACCESS_TOKEN,
    DHAN_CLIENT_ID,
    V1_CONFIG,
)
from src.utils.session import IST

logger = structlog.get_logger(__name__)

# DhanHQ batch limit for historical data
MAX_DAYS_PER_REQUEST = 90

# Retry configuration
MAX_RETRIES = 3
RETRY_BASE_DELAY = 2.0  # seconds


class DhanClient:
    """
    Wrapper around the DhanHQ SDK for fetching OHLCV data.

    Usage:
        client = DhanClient()
        df = client.fetch_ohlc("13", "5", days_back=30)

    The client automatically:
    - Splits long date ranges into 90-day chunks.
    - Retries on transient API errors.
    - Returns a normalized DataFrame with columns:
      [timestamp, open, high, low, close, volume]
    """

    def __init__(
        self,
        client_id: str = DHAN_CLIENT_ID,
        access_token: str = DHAN_ACCESS_TOKEN,
    ):
        """
        Initialize the DhanHQ client.

        Args:
            client_id: DhanHQ client ID.
            access_token: DhanHQ access token.

        Raises:
            ValueError: If credentials are missing.
        """
        if not client_id or not access_token:
            raise ValueError(
                "DhanHQ credentials missing. "
                "Set DHAN_CLIENT_ID and DHAN_ACCESS_TOKEN in your .env file."
            )

        self._dhan = dhanhq(client_id, access_token)
        logger.info("dhan_client_initialized", client_id=client_id[:4] + "***")

    def fetch_ohlc(
        self,
        security_id: str = V1_CONFIG["security_id"],
        interval: str = V1_CONFIG["ltf_interval"],
        from_date: Optional[datetime] = None,
        to_date: Optional[datetime] = None,
        days_back: int = V1_CONFIG["history_days"],
        exchange_segment: str = V1_CONFIG["exchange_segment"],
    ) -> pd.DataFrame:
        """
        Fetch OHLCV candle data from DhanHQ.

        Automatically paginates if the date range exceeds 90 days.

        Args:
            security_id: DhanHQ security ID (e.g., "13" for NIFTY 50).
            interval: Candle interval ("1", "5", "15", "25", "60").
            from_date: Start date. Defaults to (today - days_back).
            to_date: End date. Defaults to today.
            days_back: Days of history if from_date not specified.
            exchange_segment: DhanHQ exchange segment.

        Returns:
            DataFrame with columns: [timestamp, open, high, low, close, volume]
            sorted chronologically (oldest first).

        Raises:
            RuntimeError: If all retry attempts fail.
        """
        if to_date is None:
            to_date = datetime.now(IST)
        if from_date is None:
            from_date = to_date - timedelta(days=days_back)

        logger.info(
            "fetching_ohlc",
            security_id=security_id,
            interval=interval,
            from_date=from_date.strftime("%Y-%m-%d"),
            to_date=to_date.strftime("%Y-%m-%d"),
        )

        # Split into 90-day chunks if needed
        all_candles = []
        chunk_start = from_date

        while chunk_start < to_date:
            chunk_end = min(
                chunk_start + timedelta(days=MAX_DAYS_PER_REQUEST),
                to_date,
            )

            chunk_df = self._fetch_chunk(
                security_id=security_id,
                exchange_segment=exchange_segment,
                interval=interval,
                from_date=chunk_start,
                to_date=chunk_end,
            )

            if chunk_df is not None and not chunk_df.empty:
                all_candles.append(chunk_df)

            chunk_start = chunk_end + timedelta(days=1)

        if not all_candles:
            logger.warning("no_candles_fetched", security_id=security_id)
            return pd.DataFrame(
                columns=["timestamp", "open", "high", "low", "close", "volume"]
            )

        result = pd.concat(all_candles, ignore_index=True)
        result = result.drop_duplicates(subset=["timestamp"]).sort_values(
            "timestamp"
        ).reset_index(drop=True)

        logger.info("ohlc_fetched", candle_count=len(result))
        return result

    def _fetch_chunk(
        self,
        security_id: str,
        exchange_segment: str,
        interval: str,
        from_date: datetime,
        to_date: datetime,
    ) -> Optional[pd.DataFrame]:
        """
        Fetch a single chunk of OHLCV data with retry logic.

        Args:
            security_id: DhanHQ security ID.
            exchange_segment: Exchange segment string.
            interval: Candle interval.
            from_date: Chunk start date.
            to_date: Chunk end date.

        Returns:
            DataFrame or None if the chunk failed after all retries.
        """
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                response = self._dhan.intraday_minute_data(
                    security_id=security_id,
                    exchange_segment=exchange_segment,
                    instrument_type="INDEX",
                    from_date=from_date.strftime("%Y-%m-%d"),
                    to_date=to_date.strftime("%Y-%m-%d"),
                    interval=int(interval)
                )

                if response and response.get("status") == "success":
                    return self._normalize_response(response, interval)
                elif response:
                    logger.warning(
                        "api_non_success",
                        status=response.get("status"),
                        remarks=response.get("remarks", ""),
                        attempt=attempt,
                    )
                else:
                    logger.warning("api_empty_response", attempt=attempt)

            except Exception as e:
                logger.error(
                    "api_error",
                    error=str(e),
                    attempt=attempt,
                    max_retries=MAX_RETRIES,
                )

            if attempt < MAX_RETRIES:
                delay = RETRY_BASE_DELAY ** attempt
                logger.info("retrying", delay_seconds=delay)
                time_mod.sleep(delay)

        logger.error(
            "chunk_fetch_failed",
            from_date=from_date.strftime("%Y-%m-%d"),
            to_date=to_date.strftime("%Y-%m-%d"),
        )
        return None

    @staticmethod
    def _normalize_response(
        response: dict,
        interval: str,
    ) -> pd.DataFrame:
        """
        Normalize DhanHQ API response into a clean DataFrame.

        The DhanHQ historical data response contains:
        - open, high, low, close as lists
        - start_Time as a list of ISO timestamps
        - volume as a list

        This method also sanitizes the data by removing:
        - Rows with NaN/null values in OHLCV fields
        - Zero-price candles (API junk)
        - Candles with high < low (corrupt data)
        - Candles with open/close outside high-low range
        - Negative volumes
        - Duplicate timestamps

        Args:
            response: Raw DhanHQ API response dict.
            interval: Candle interval (for logging).

        Returns:
            Validated, normalized DataFrame with proper column names and datetime types.
        """
        data = response.get("data", {})

        if not data or not data.get("open"):
            return pd.DataFrame(
                columns=["timestamp", "open", "high", "low", "close", "volume"]
            )

        df = pd.DataFrame({
            "timestamp": pd.to_datetime(data["start_Time"]),
            "open": data["open"],
            "high": data["high"],
            "low": data["low"],
            "close": data["close"],
            "volume": data.get("volume", [0] * len(data["open"])),
        })

        # Ensure IST timezone
        if df["timestamp"].dt.tz is None:
            df["timestamp"] = df["timestamp"].dt.tz_localize(IST)

        # --- Data Sanitization ---
        raw_count = len(df)
        df = DhanClient._validate_ohlc(df)
        cleaned_count = raw_count - len(df)

        if cleaned_count > 0:
            logger.warning(
                "junk_data_removed",
                raw_rows=raw_count,
                removed=cleaned_count,
                remaining=len(df),
                interval=interval,
            )

        return df

    @staticmethod
    def _validate_ohlc(df: pd.DataFrame) -> pd.DataFrame:
        """
        Validate and sanitize OHLCV data — removes junk rows.

        DhanHQ API can return corrupted data in several forms:
        - NaN/null in OHLCV columns (partial API failures)
        - Zero prices (holiday filler or API glitch)
        - High < Low (corrupt candle)
        - Open/Close outside High-Low range (bad aggregation)
        - Negative volume (should never happen, but defensive)

        Args:
            df: Raw OHLCV DataFrame.

        Returns:
            Cleaned DataFrame with only valid candles.
        """
        if df.empty:
            return df

        ohlcv_cols = ["open", "high", "low", "close"]

        # 1. Drop rows with any NaN in OHLCV
        df = df.dropna(subset=ohlcv_cols)

        # 2. Convert to numeric (coerce errors to NaN, then drop)
        for col in ohlcv_cols:
            df[col] = pd.to_numeric(df[col], errors="coerce")
        df["volume"] = pd.to_numeric(df["volume"], errors="coerce").fillna(0).astype(int)
        df = df.dropna(subset=ohlcv_cols)

        # 3. Remove zero-price candles
        price_mask = (
            (df["open"] > 0) &
            (df["high"] > 0) &
            (df["low"] > 0) &
            (df["close"] > 0)
        )
        df = df[price_mask]

        # 4. Remove candles where high < low (corrupt)
        df = df[df["high"] >= df["low"]]

        # 5. Ensure open and close are within high-low range
        df = df[
            (df["open"] >= df["low"]) & (df["open"] <= df["high"]) &
            (df["close"] >= df["low"]) & (df["close"] <= df["high"])
        ]

        # 6. Remove negative volumes
        df = df[df["volume"] >= 0]

        # 7. Remove duplicate timestamps (keep first)
        df = df.drop_duplicates(subset=["timestamp"], keep="first")

        return df.reset_index(drop=True)

