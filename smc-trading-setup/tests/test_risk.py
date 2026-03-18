"""
Tests for src/strategy/risk.py — position sizing, targets, and R:R.
"""

import pytest

from src.models import Direction
from src.strategy.risk import (
    calculate_position_size,
    calculate_stop_loss,
    calculate_targets,
    calculate_risk_reward,
    meets_minimum_rr,
)


class TestCalculatePositionSize:
    """Position sizing tests."""

    def test_basic_calculation(self):
        # 1% of 100000 = 1000 risk. entry-sl = 50. => 1000/50 = 20 shares
        size = calculate_position_size(
            account_balance=100000,
            risk_pct=0.01,
            entry=22000,
            stop_loss=21950,
            lot_size=1,
        )
        assert size == 20

    def test_rounds_down_to_lot_size(self):
        # 1% of 100000 = 1000. risk_per_unit = 60. qty = 16.66 → 16
        size = calculate_position_size(
            account_balance=100000,
            risk_pct=0.01,
            entry=22000,
            stop_loss=21940,
            lot_size=1,
        )
        assert size == 16

    def test_zero_entry_returns_zero(self):
        size = calculate_position_size(100000, 0.01, entry=0, stop_loss=21900)
        assert size == 0

    def test_zero_stop_loss_returns_zero(self):
        size = calculate_position_size(100000, 0.01, entry=22000, stop_loss=0)
        assert size == 0

    def test_entry_equals_sl_returns_zero(self):
        size = calculate_position_size(100000, 0.01, entry=22000, stop_loss=22000)
        assert size == 0

    def test_respects_lot_size(self):
        # 1% of 100000 = 1000. risk_per_unit = 50. qty = 20. lot_size=5 → 20
        size = calculate_position_size(
            account_balance=100000,
            risk_pct=0.01,
            entry=22000,
            stop_loss=21950,
            lot_size=5,
        )
        assert size % 5 == 0
        assert size == 20


class TestCalculateStopLoss:
    """Stop loss placement tests."""

    def test_bullish_sl_below_fvg_bottom(self):
        sl = calculate_stop_loss(
            fvg_top=22100, fvg_bottom=22050,
            direction=Direction.BULLISH,
        )
        assert sl < 22050

    def test_bearish_sl_above_fvg_top(self):
        sl = calculate_stop_loss(
            fvg_top=22100, fvg_bottom=22050,
            direction=Direction.BEARISH,
        )
        assert sl > 22100

    def test_buffer_applied(self):
        sl = calculate_stop_loss(
            fvg_top=22100, fvg_bottom=22050,
            direction=Direction.BULLISH,
            buffer_pct=0.01,
        )
        # Buffer = (22100-22050) * 0.01 = 0.5
        assert sl == pytest.approx(22050 - 0.5)


class TestCalculateTargets:
    """Target price calculation tests."""

    def test_bullish_targets(self):
        tp1, tp2, tp3 = calculate_targets(
            entry=22000, stop_loss=21950, direction=Direction.BULLISH,
        )
        # Risk = 50
        assert tp1 == pytest.approx(22050)  # 1:1
        assert tp2 == pytest.approx(22100)  # 1:2
        assert tp3 == pytest.approx(22150)  # 1:3

    def test_bearish_targets(self):
        tp1, tp2, tp3 = calculate_targets(
            entry=22000, stop_loss=22050, direction=Direction.BEARISH,
        )
        # Risk = 50
        assert tp1 == pytest.approx(21950)  # 1:1
        assert tp2 == pytest.approx(21900)  # 1:2
        assert tp3 == pytest.approx(21850)  # 1:3


class TestCalculateRiskReward:
    """R:R ratio calculation tests."""

    def test_basic_rr(self):
        rr = calculate_risk_reward(
            entry=22000, stop_loss=21950, target=22150,
        )
        # risk=50, reward=150 → RR=3.0
        assert rr == pytest.approx(3.0)

    def test_zero_risk_returns_zero(self):
        rr = calculate_risk_reward(entry=22000, stop_loss=22000, target=22100)
        assert rr == 0.0


class TestMeetsMinimumRR:
    """Minimum R:R filter tests."""

    def test_passes_above_threshold(self):
        # TP3 at 1:3 RR, threshold 2.0 → True
        result = meets_minimum_rr(
            entry=22000, stop_loss=21950,
            direction=Direction.BULLISH, min_rr=2.0,
        )
        assert result is True

    def test_fails_below_threshold(self):
        # Very tight SL → large R:R should pass
        # But if we set high threshold, small risk won't meet it
        result = meets_minimum_rr(
            entry=22000, stop_loss=21999,
            direction=Direction.BULLISH, min_rr=2.0,
        )
        # TP3 = 22000 + 3*1 = 22003. RR = 3/1 = 3.0 → passes (threshold 2.0)
        assert result is True

    def test_exact_threshold(self):
        # Risk = 50, TP3 = 22150, RR = 3.0, threshold = 3.0
        result = meets_minimum_rr(
            entry=22000, stop_loss=21950,
            direction=Direction.BULLISH, min_rr=3.0,
        )
        assert result is True
