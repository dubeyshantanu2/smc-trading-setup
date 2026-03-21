import logging
import time
from datetime import datetime, timedelta, timezone

import schedule

from database import SupabaseClient
from market_data import DhanDataFetcher

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

# IST timezone (UTC+05:30)
IST = timezone(timedelta(hours=5, minutes=30))

# Market session window (IST)
MARKET_OPEN = (9, 15)   # 09:15
MARKET_CLOSE = (15, 30)  # 15:30

SYMBOLS = ["NIFTY", "SENSEX"]


def _apply_oi_change(chain_rows: list[dict], prev_oi: dict[tuple[float, str], int]) -> None:
    """Mutate *chain_rows* in-place, setting ``oi_change`` to the
    difference between the current OI and the previous snapshot's OI.

    If no previous OI exists for a given (strike, option_type),
    ``oi_change`` stays at ``0`` (first run of the day).
    """
    for row in chain_rows:
        key = (float(row["strike"]), row["option_type"])
        previous = prev_oi.get(key)
        if previous is not None:
            row["oi_change"] = (row["oi"] or 0) - previous
        # else: stays 0 (default from market_data.py)


def is_market_open() -> bool:
    """Return True if current IST time is within market hours on a weekday."""
    now = datetime.now(IST)

    # Monday=0 … Friday=4; Saturday=5, Sunday=6
    if now.weekday() > 4:
        return False

    current_time = (now.hour, now.minute)
    return MARKET_OPEN <= current_time < MARKET_CLOSE


def main_job() -> None:
    """Single pipeline tick: fetch all market data and store in Supabase."""
    if not is_market_open():
        logger.info("Market closed, skipping...")
        return

    fetcher = DhanDataFetcher()
    db = SupabaseClient()

    # ------------------------------------------------------------------
    # 1. OHLCV for each symbol
    # ------------------------------------------------------------------
    for symbol in SYMBOLS:
        try:
            candle = fetcher.fetch_ohlcv(symbol)
            if candle:
                db.insert_underlying_ohlcv([candle])
        except Exception:
            logger.exception("Pipeline error: OHLCV for %s", symbol)

    # ------------------------------------------------------------------
    # 2. Options chain for each symbol
    # ------------------------------------------------------------------
    for symbol in SYMBOLS:
        try:
            chain_rows = fetcher.fetch_options_chain(symbol)
            if chain_rows:
                expiry = chain_rows[0]["expiry"]
                prev_oi = db.get_latest_oi(symbol, expiry)
                _apply_oi_change(chain_rows, prev_oi)
                db.insert_options_chain_rows(chain_rows)
        except Exception:
            logger.exception("Pipeline error: Options chain for %s", symbol)

    # ------------------------------------------------------------------
    # 3. India VIX
    # ------------------------------------------------------------------
    try:
        vix = fetcher.fetch_vix()
        if vix:
            db.insert_vix_data([vix])
    except Exception:
        logger.exception("Pipeline error: VIX fetch")

    logger.info("Pipeline tick complete")


if __name__ == "__main__":
    logger.info("Kairos pipeline starting — scheduling main_job every minute")

    schedule.every(1).minutes.at(":00").do(main_job)

    # Run immediately on startup if market is open
    main_job()

    while True:
        schedule.run_pending()
        time.sleep(1)
