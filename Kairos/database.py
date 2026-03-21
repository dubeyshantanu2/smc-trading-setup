import logging
import os
from datetime import datetime, timezone

from dotenv import load_dotenv
from supabase import create_client, Client

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


class SupabaseClient:
    """Manages the Supabase connection and batch inserts for the Scalping Environment Monitor."""

    def __init__(self) -> None:
        url = os.getenv("SUPABASE_URL")
        key = os.getenv("SUPABASE_KEY")

        if not url or not key:
            raise ValueError("SUPABASE_URL and SUPABASE_KEY must be set in the .env file")

        self.client: Client = create_client(url, key)
        logger.info("Supabase client initialised successfully")

    # ------------------------------------------------------------------
    # Batch insert: options_chain
    # ------------------------------------------------------------------
    def insert_options_chain(self, symbol: str, expiry: str, option_chain_response: dict) -> None:
        """Parse the DhanHQ Option Chain API response and batch-insert rows
        into the `options_chain` table.

        Parameters
        ----------
        symbol : str
            Underlying symbol (e.g. "NIFTY").
        expiry : str
            Expiry date string (YYYY-MM-DD).
        option_chain_response : dict
            Raw JSON response from ``POST /v2/optionchain``.
        """
        try:
            data = option_chain_response.get("data", {})
            oc = data.get("oc", {})
            now = datetime.now(timezone.utc).isoformat()

            rows: list[dict] = []

            for strike_str, option_types in oc.items():
                strike = float(strike_str)

                for opt_key, opt_label in (("ce", "CE"), ("pe", "PE")):
                    contract = option_types.get(opt_key)
                    if contract is None:
                        continue

                    greeks = contract.get("greeks", {})

                    rows.append(
                        {
                            "timestamp": now,
                            "symbol": symbol,
                            "expiry": expiry,
                            "strike": strike,
                            "option_type": opt_label,
                            "iv": contract.get("implied_volatility"),
                            "delta": greeks.get("delta"),
                            "gamma": greeks.get("gamma"),
                            "theta": greeks.get("theta"),
                            "vega": greeks.get("vega"),
                            "oi": contract.get("oi"),
                            "oi_change": (
                                (contract.get("oi") or 0)
                                - (contract.get("previous_oi") or 0)
                            ),
                            "volume": contract.get("volume"),
                            "ltp": contract.get("last_price"),
                            "bid": contract.get("top_bid_price"),
                            "ask": contract.get("top_ask_price"),
                        }
                    )

            if not rows:
                logger.warning("No options_chain rows to insert for %s expiry %s", symbol, expiry)
                return

            self.client.table("options_chain").insert(rows).execute()
            logger.info(
                "Inserted %d rows into options_chain for %s expiry %s",
                len(rows),
                symbol,
                expiry,
            )

        except Exception:
            logger.exception("Failed to insert into options_chain for %s expiry %s", symbol, expiry)
            raise

    # ------------------------------------------------------------------
    # Query: latest OI per strike/option_type for a symbol+expiry
    # ------------------------------------------------------------------
    def get_latest_oi(self, symbol: str, expiry: str) -> dict[tuple[float, str], int]:
        """Return the most recent OI for every (strike, option_type) pair.

        Executes a single query using a descending timestamp sort with
        a ``symbol`` + ``expiry`` filter, selecting only the columns we
        need.  Supabase returns rows newest-first; we keep only the
        first occurrence of each (strike, option_type) combination.

        Parameters
        ----------
        symbol : str
            e.g. ``"NIFTY"``.
        expiry : str
            e.g. ``"2026-03-26"``.

        Returns
        -------
        dict[tuple[float, str], int]
            Mapping of ``(strike, option_type) -> oi``.
        """
        try:
            response = (
                self.client.table("options_chain")
                .select("strike, option_type, oi")
                .eq("symbol", symbol)
                .eq("expiry", expiry)
                .order("timestamp", desc=True)
                .limit(200)
                .execute()
            )

            lookup: dict[tuple[float, str], int] = {}
            for row in response.data:
                key = (float(row["strike"]), row["option_type"])
                if key not in lookup:
                    lookup[key] = row["oi"] or 0

            logger.info(
                "Loaded previous OI for %d strike/type combos (%s %s)",
                len(lookup),
                symbol,
                expiry,
            )
            return lookup

        except Exception:
            logger.exception("Failed to query latest OI for %s %s", symbol, expiry)
            return {}

    # ------------------------------------------------------------------
    # Batch insert: options_chain (pre-parsed rows)
    # ------------------------------------------------------------------
    def insert_options_chain_rows(self, rows: list[dict]) -> None:
        """Batch-insert pre-parsed option chain rows into ``options_chain``.

        Parameters
        ----------
        rows : list[dict]
            Each dict must match the options_chain schema (e.g. output of
            ``DhanDataFetcher.fetch_options_chain()``).
        """
        try:
            if not rows:
                logger.warning("No options_chain rows to insert")
                return

            self.client.table("options_chain").insert(rows).execute()
            logger.info("Inserted %d rows into options_chain", len(rows))

        except Exception:
            logger.exception("Failed to insert pre-parsed options_chain rows")
            raise

    # ------------------------------------------------------------------
    # Batch insert: underlying_ohlcv
    # ------------------------------------------------------------------
    def insert_underlying_ohlcv(self, rows: list[dict]) -> None:
        """Batch-insert OHLCV candle data into the `underlying_ohlcv` table.

        Parameters
        ----------
        rows : list[dict]
            Each dict must contain: timestamp, symbol, open, high, low, close, volume.
        """
        try:
            if not rows:
                logger.warning("No underlying_ohlcv rows to insert")
                return

            payload = [
                {
                    "timestamp": r["timestamp"],
                    "symbol": r["symbol"],
                    "open": r["open"],
                    "high": r["high"],
                    "low": r["low"],
                    "close": r["close"],
                    "volume": r["volume"],
                }
                for r in rows
            ]

            self.client.table("underlying_ohlcv").insert(payload).execute()
            logger.info("Inserted %d rows into underlying_ohlcv", len(payload))

        except Exception:
            logger.exception("Failed to insert into underlying_ohlcv")
            raise

    # ------------------------------------------------------------------
    # Batch insert: vix_data
    # ------------------------------------------------------------------
    def insert_vix_data(self, rows: list[dict]) -> None:
        """Batch-insert VIX snapshots into the `vix_data` table.

        Parameters
        ----------
        rows : list[dict]
            Each dict must contain: timestamp, vix_value.
        """
        try:
            if not rows:
                logger.warning("No vix_data rows to insert")
                return

            payload = [
                {
                    "timestamp": r["timestamp"],
                    "vix_value": r["vix_value"],
                }
                for r in rows
            ]

            self.client.table("vix_data").insert(payload).execute()
            logger.info("Inserted %d rows into vix_data", len(payload))

        except Exception:
            logger.exception("Failed to insert into vix_data")
            raise
