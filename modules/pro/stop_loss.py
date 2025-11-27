"""
Dynamic Stop Loss System - Capital protection
Multiple layers of protection against losses
"""

import logging
from typing import Dict, Tuple
from datetime import datetime

logger = logging.getLogger(__name__)

class DynamicStopLoss:
    """
    Multi-layer stop loss system
    Layer 1: Per-position stop
    Layer 2: Daily loss limit
    Layer 3: Drawdown control
    Layer 4: Trailing stop
    """

    def __init__(self, config: Dict):
        # Position-level stops
        self.max_position_loss_pct = config.get('max_position_loss_pct', 0.5)  # -0.5%
        self.take_profit_pct = config.get('take_profit_pct', 1.0)  # +1.0%

        # Account-level stops
        self.max_daily_loss_pct = config.get('max_daily_loss_pct', 2.0)  # -2%
        self.max_drawdown_pct = config.get('max_drawdown_pct', 10.0)  # -10%

        # Trailing stop
        self.trailing_stop_activation = config.get('trailing_stop_activation_pct', 0.3)  # +0.3%
        self.trailing_stop_distance = config.get('trailing_stop_distance_pct', 0.15)  # 0.15%

        # State tracking
        self.daily_pnl = 0.0
        self.peak_daily_pnl = 0.0
        self.total_capital = config.get('total_capital', 10000)
        self.daily_reset_hour = 0  # UTC

        logger.info(f"Stop Loss System: Position={self.max_position_loss_pct}%, "
                   f"Daily={self.max_daily_loss_pct}%, "
                   f"Drawdown={self.max_drawdown_pct}%")

    def check_position_stops(self, position: Dict, current_pnl: float) -> Tuple[bool, str]:
        """
        Check if position should be closed based on P&L

        Returns:
            (should_close, reason)
        """
        position_size = position.get('position_size', 0)
        if position_size == 0:
            return False, ""

        pnl_pct = (current_pnl / position_size) * 100

        # Hard stop loss
        if pnl_pct <= -self.max_position_loss_pct:
            return True, f"Stop loss hit: {pnl_pct:.2f}%"

        # Take profit
        if pnl_pct >= self.take_profit_pct:
            return True, f"Take profit: {pnl_pct:.2f}%"

        # Trailing stop
        highest_pnl_pct = position.get('highest_pnl_pct', pnl_pct)

        # Update highest
        if pnl_pct > highest_pnl_pct:
            position['highest_pnl_pct'] = pnl_pct
            highest_pnl_pct = pnl_pct

        # Check trailing
        if highest_pnl_pct >= self.trailing_stop_activation:
            if pnl_pct < (highest_pnl_pct - self.trailing_stop_distance):
                return True, f"Trailing stop: from {highest_pnl_pct:.2f}% to {pnl_pct:.2f}%"

        return False, ""

    def check_account_stops(self) -> Tuple[bool, str]:
        """
        Check account-level stops

        Returns:
            (should_stop_trading, reason)
        """
        # Daily loss limit
        daily_loss_pct = (self.daily_pnl / self.total_capital) * 100

        if daily_loss_pct <= -self.max_daily_loss_pct:
            return True, f"Daily loss limit hit: {daily_loss_pct:.2f}%"

        # Drawdown from peak
        if self.peak_daily_pnl > 0:
            drawdown = self.peak_daily_pnl - self.daily_pnl
            drawdown_pct = (drawdown / self.total_capital) * 100

            if drawdown_pct >= self.max_drawdown_pct:
                return True, f"Drawdown limit: {drawdown_pct:.2f}%"

        return False, ""

    def update_daily_pnl(self, trade_pnl: float):
        """Update daily P&L tracking"""
        self.daily_pnl += trade_pnl

        if self.daily_pnl > self.peak_daily_pnl:
            self.peak_daily_pnl = self.daily_pnl

        logger.info(f"Daily P&L updated: ${self.daily_pnl:.2f} (Peak: ${self.peak_daily_pnl:.2f})")

    def reset_daily_stats(self):
        """Reset daily statistics"""
        logger.info(f"Resetting daily stats. Final P&L: ${self.daily_pnl:.2f}")
        self.daily_pnl = 0.0
        self.peak_daily_pnl = 0.0
