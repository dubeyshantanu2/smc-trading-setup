"""
Risk management: position sizing, target calculation, and scale-out logic.

Implements the user-confirmed risk rules:
- 0.5–1% risk per trade
- TP1 at 1:1, TP2 at 1:2, TP3 at 1:3
- Scale-out: breakeven at 1R → 50% at 2R → close at 3R
"""

from src.models import Direction
from src.config import V1_CONFIG


def calculate_position_size(
    account_balance: float,
    risk_pct: float = V1_CONFIG["risk_per_trade"],
    entry: float = 0.0,
    stop_loss: float = 0.0,
    lot_size: int = 1,
) -> int:
    """
    Calculate position size based on percentage risk.

    Position size = (account * risk%) / |entry - stop_loss|

    Args:
        account_balance: Total account value.
        risk_pct: Fraction of account to risk (default 0.01 = 1%).
        entry: Entry price.
        stop_loss: Stop loss price.
        lot_size: Minimum lot size for the instrument.

    Returns:
        Number of lots/shares to trade.
    """
    if entry == 0 or stop_loss == 0:
        return 0

    risk_amount = account_balance * risk_pct
    risk_per_unit = abs(entry - stop_loss)

    if risk_per_unit == 0:
        return 0

    position = risk_amount / risk_per_unit
    # Round down to nearest lot
    return max(int(position // lot_size) * lot_size, lot_size)


def calculate_stop_loss(
    fvg_top: float,
    fvg_bottom: float,
    direction: Direction,
    buffer_pct: float = 0.002,
) -> float:
    """
    Calculate stop loss from FVG boundaries.

    Stop is placed just beyond the FVG zone with a small buffer.

    Args:
        fvg_top: Upper boundary of the FVG.
        fvg_bottom: Lower boundary of the FVG.
        direction: Trade direction.
        buffer_pct: Buffer as percentage of FVG size (default 0.2%).

    Returns:
        Stop loss price.
    """
    fvg_size = fvg_top - fvg_bottom
    buffer = fvg_size * buffer_pct

    if direction == Direction.BULLISH:
        # SL below the FVG bottom
        return fvg_bottom - buffer
    else:
        # SL above the FVG top
        return fvg_top + buffer


def calculate_targets(
    entry: float,
    stop_loss: float,
    direction: Direction,
) -> tuple[float, float, float]:
    """
    Calculate take profit targets at 1:1, 1:2, and 1:3 R:R.

    Args:
        entry: Entry price.
        stop_loss: Stop loss price.
        direction: Trade direction.

    Returns:
        Tuple of (TP1, TP2, TP3) prices.
    """
    risk = abs(entry - stop_loss)

    if direction == Direction.BULLISH:
        tp1 = entry + risk       # 1:1
        tp2 = entry + 2 * risk   # 1:2
        tp3 = entry + 3 * risk   # 1:3
    else:
        tp1 = entry - risk
        tp2 = entry - 2 * risk
        tp3 = entry - 3 * risk

    return tp1, tp2, tp3


def calculate_risk_reward(
    entry: float,
    stop_loss: float,
    target: float,
) -> float:
    """
    Calculate the risk-reward ratio for a given target.

    Args:
        entry: Entry price.
        stop_loss: Stop loss price.
        target: Target price.

    Returns:
        Risk-reward ratio (e.g., 2.0 means 1:2).
    """
    risk = abs(entry - stop_loss)
    reward = abs(target - entry)

    if risk == 0:
        return 0.0

    return round(reward / risk, 2)


def meets_minimum_rr(
    entry: float,
    stop_loss: float,
    direction: Direction,
    min_rr: float = V1_CONFIG["min_rr"],
) -> bool:
    """
    Check if a trade setup meets the minimum R:R requirement.

    Args:
        entry: Entry price.
        stop_loss: Stop loss price.
        direction: Trade direction.
        min_rr: Minimum required R:R (default 2.0).

    Returns:
        True if TP3 meets or exceeds the minimum R:R.
    """
    _, _, tp3 = calculate_targets(entry, stop_loss, direction)
    rr = calculate_risk_reward(entry, stop_loss, tp3)
    return rr >= min_rr
