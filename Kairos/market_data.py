import logging
import os
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv
from dhanhq import DhanContext, dhanhq

load_dotenv()

logger = logging.getLogger(__name__)

# IST timezone (UTC+05:30)
IST = timezone(timedelta(hours=5, minutes=30))

# Dhan security-id & segment mapping for supported indices
SYMBOL_MAP = {
    "NIFTY": {
        "security_id": "13",
        "exchange_segment": "IDX_I",
        "instrument_type": "INDEX",
    },
    "SENSEX": {
        "security_id": "51",
        "exchange_segment": "IDX_I",
        "instrument_type": "INDEX",
    },
}

VIX_CONFIG = {
    "security_id": "26",
    "exchange_segment": "IDX_I",
}

# Number of strikes above & below ATM to include
ATM_STRIKE_RANGE = 10

# DhanHQ error codes that signal rate-limiting
_RATE_LIMIT_CODES = {"DH-904", "805"}


class DhanDataFetcher:
    """Fetches market data from DhanHQ APIs for the Scalping Environment Monitor."""

    def __init__(self) -> None:
        client_id = os.getenv("DHAN_CLIENT_ID")
        access_token = os.getenv("DHAN_ACCESS_TOKEN")

        if not client_id or not access_token:
            raise ValueError(
                "DHAN_CLIENT_ID and DHAN_ACCESS_TOKEN must be set in the .env file"
            )

        context = DhanContext(client_id, access_token)
        self.dhan = dhanhq(context)
        logger.info("DhanHQ client initialised successfully")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _now_ist() -> datetime:
        """Return the current time in IST."""
        return datetime.now(IST)

    @staticmethod
    def _check_rate_limit(response: dict) -> None:
        """Raise if the API response indicates a rate-limit or timeout error."""
        status = str(response.get("status", ""))
        remarks = str(response.get("remarks", ""))
        combined = f"{status} {remarks}"

        for code in _RATE_LIMIT_CODES:
            if code in combined:
                logger.warning("Rate-limit hit: %s", response)
                raise RuntimeError(f"DhanHQ rate limit reached: {combined}")

    # ------------------------------------------------------------------
    # fetch_ohlcv – last 1-minute candle for an index
    # ------------------------------------------------------------------
    def fetch_ohlcv(self, symbol: str) -> dict:
        """Fetch the most recent 1-minute OHLCV candle for *symbol*.

        Parameters
        ----------
        symbol : str
            ``"NIFTY"`` or ``"SENSEX"``.

        Returns
        -------
        dict
            Matches the ``underlying_ohlcv`` schema:
            ``timestamp, symbol, open, high, low, close, volume``.
        """
        symbol = symbol.upper()
        cfg = SYMBOL_MAP.get(symbol)
        if cfg is None:
            raise ValueError(f"Unsupported symbol: {symbol}. Use one of {list(SYMBOL_MAP)}")

        now = self._now_ist()
        # Fetch last ~5 minutes to guarantee at least 1 completed candle
        from_dt = (now - timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S")
        to_dt = now.strftime("%Y-%m-%d %H:%M:%S")

        try:
            response = self.dhan.intraday_minute_data(
                security_id=cfg["security_id"],
                exchange_segment=cfg["exchange_segment"],
                instrument_type=cfg["instrument_type"],
                from_date=from_dt,
                to_date=to_dt,
            )

            self._check_rate_limit(response)

            timestamps = response.get("timestamp", [])
            if not timestamps:
                logger.warning("No intraday data returned for %s", symbol)
                return {}

            # Take the last completed candle
            idx = -1
            candle_time = datetime.fromtimestamp(timestamps[idx], tz=IST)

            candle = {
                "timestamp": candle_time.isoformat(),
                "symbol": symbol,
                "open": response["open"][idx],
                "high": response["high"][idx],
                "low": response["low"][idx],
                "close": response["close"][idx],
                "volume": response["volume"][idx],
            }

            logger.info("Fetched 1-min OHLCV for %s at %s", symbol, candle["timestamp"])
            return candle

        except Exception:
            logger.exception("Failed to fetch OHLCV for %s", symbol)
            raise

    # ------------------------------------------------------------------
    # fetch_vix – current India VIX value
    # ------------------------------------------------------------------
    def fetch_vix(self) -> dict:
        """Fetch the real-time India VIX value.

        Returns
        -------
        dict
            Matches the ``vix_data`` schema: ``timestamp, vix_value``.
        """
        try:
            response = self.dhan.ticker_data(
                securities={
                    VIX_CONFIG["exchange_segment"]: [int(VIX_CONFIG["security_id"])]
                }
            )

            self._check_rate_limit(response)

            data = response.get("data", {})

            # The API may key the security_id as either int or str
            seg_data = data.get(VIX_CONFIG["exchange_segment"], {})
            vix_entry = (
                seg_data.get(VIX_CONFIG["security_id"])
                or seg_data.get(int(VIX_CONFIG["security_id"]))
                or {}
            )

            vix_value = vix_entry.get("last_price")

            if vix_value is None:
                logger.warning("India VIX value not found in response: %s", response)
                return {}

            result = {
                "timestamp": self._now_ist().isoformat(),
                "vix_value": vix_value,
            }

            logger.info("Fetched India VIX = %s", vix_value)
            return result

        except Exception:
            logger.exception("Failed to fetch India VIX")
            raise

    # ------------------------------------------------------------------
    # fetch_options_chain – near-ATM strikes for weekly expiry
    # ------------------------------------------------------------------
    def _get_nearest_weekly_expiry(self, symbol: str) -> str:
        """Return the nearest expiry date (``YYYY-MM-DD``) for *symbol*."""
        cfg = SYMBOL_MAP[symbol]

        response = self.dhan.expiry_list(
            under_security_id=int(cfg["security_id"]),
            under_exchange_segment=cfg["exchange_segment"],
        )

        self._check_rate_limit(response)

        expiries: list[str] = response.get("data", [])
        if not expiries:
            raise RuntimeError(f"No expiries returned for {symbol}")

        today_str = self._now_ist().strftime("%Y-%m-%d")

        for exp in sorted(expiries):
            if exp >= today_str:
                return exp

        raise RuntimeError(f"No upcoming expiry found for {symbol}")

    def fetch_options_chain(self, symbol: str) -> list[dict]:
        """Fetch the option chain for the nearest weekly expiry of *symbol*,
        filtered to strikes near the ATM price.

        Parameters
        ----------
        symbol : str
            ``"NIFTY"`` or ``"SENSEX"``.

        Returns
        -------
        list[dict]
            Each dict matches the ``options_chain`` schema:
            ``timestamp, symbol, expiry, strike, option_type, iv, delta,
            gamma, theta, vega, oi, oi_change, volume, ltp, bid, ask``.
        """
        symbol = symbol.upper()
        cfg = SYMBOL_MAP.get(symbol)
        if cfg is None:
            raise ValueError(f"Unsupported symbol: {symbol}. Use one of {list(SYMBOL_MAP)}")

        try:
            expiry = self._get_nearest_weekly_expiry(symbol)
            logger.info("Using expiry %s for %s option chain", expiry, symbol)

            response = self.dhan.option_chain(
                under_security_id=int(cfg["security_id"]),
                under_exchange_segment=cfg["exchange_segment"],
                expiry=expiry,
            )

            self._check_rate_limit(response)

            data = response.get("data", {})
            last_price = data.get("last_price")
            oc: dict = data.get("oc", {})

            if not oc or last_price is None:
                logger.warning("Empty option chain for %s expiry %s", symbol, expiry)
                return []

            # Sort all available strikes and pick the nearest ATM window
            strikes_sorted = sorted(float(k) for k in oc)
            atm_strike = min(strikes_sorted, key=lambda s: abs(s - last_price))
            atm_idx = strikes_sorted.index(atm_strike)
            lo = max(0, atm_idx - ATM_STRIKE_RANGE)
            hi = min(len(strikes_sorted), atm_idx + ATM_STRIKE_RANGE + 1)
            near_strikes = strikes_sorted[lo:hi]

            # Build a float→key lookup so we match the original response keys
            float_to_key = {float(k): k for k in oc}

            now = self._now_ist().isoformat()
            rows: list[dict] = []

            for strike in near_strikes:
                raw_key = float_to_key.get(strike)
                if raw_key is None:
                    continue
                option_types = oc[raw_key]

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
                            "oi_change": 0,
                            "volume": contract.get("volume"),
                            "ltp": contract.get("last_price"),
                            "bid": contract.get("top_bid_price"),
                            "ask": contract.get("top_ask_price"),
                        }
                    )

            logger.info(
                "Fetched %d option rows for %s (ATM=%.2f, expiry=%s)",
                len(rows),
                symbol,
                atm_strike,
                expiry,
            )
            return rows

        except Exception:
            logger.exception("Failed to fetch options chain for %s", symbol)
            raise
