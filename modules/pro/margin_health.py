"""
Margin Health Monitor
Prevents liquidation by monitoring margin ratio and taking action
"""

import logging
from typing import Dict, List, Optional, Tuple
from datetime import datetime

logger = logging.getLogger(__name__)

class MarginHealthMonitor:
    """
    Monitors futures margin health to prevent liquidation

    Liquidation occurs when margin ratio < 100%
    We need to act BEFORE that happens
    """

    def __init__(self, config: Dict):
        # Safety thresholds
        self.critical_margin_ratio = config.get('critical_margin_ratio', 1.5)  # 150%
        self.warning_margin_ratio = config.get('warning_margin_ratio', 2.0)    # 200%
        self.target_margin_ratio = config.get('target_margin_ratio', 3.0)      # 300%

        # Actions
        self.auto_reduce_on_critical = config.get('auto_reduce_on_critical', True)
        self.max_leverage_used = config.get('max_leverage_used', 1.0)  # 1x (no leverage)

        # Tracking
        self.margin_history = []
        self.last_check = None
        self.warnings_sent = 0

        logger.info(f"Margin Health Monitor initialized: critical={self.critical_margin_ratio}, "
                   f"warning={self.warning_margin_ratio}")

    def check_margin_health(self, account_data: Dict) -> Tuple[str, Dict]:
        """
        Check margin health status

        Args:
            account_data: Binance futures account data

        Returns:
            (status, details) where status is 'healthy', 'warning', or 'critical'
        """
        self.last_check = datetime.now()

        # Extract key metrics
        total_wallet_balance = float(account_data.get('totalWalletBalance', 0))
        total_unrealized_pnl = float(account_data.get('totalUnrealizedProfit', 0))
        total_margin_balance = float(account_data.get('totalMarginBalance', 0))
        total_position_initial_margin = float(account_data.get('totalPositionInitialMargin', 0))
        total_open_order_initial_margin = float(account_data.get('totalOpenOrderInitialMargin', 0))
        available_balance = float(account_data.get('availableBalance', 0))

        # Calculate margin ratio
        # Margin Ratio = totalMarginBalance / (totalPositionInitialMargin + totalOpenOrderInitialMargin)
        total_initial_margin = total_position_initial_margin + total_open_order_initial_margin

        if total_initial_margin == 0:
            margin_ratio = float('inf')  # No positions, infinite safety
        else:
            margin_ratio = total_margin_balance / total_initial_margin

        # Calculate leverage
        if total_margin_balance == 0:
            leverage_used = 0.0
        else:
            leverage_used = total_position_initial_margin / total_margin_balance

        # Determine status
        if margin_ratio < self.critical_margin_ratio:
            status = 'critical'
        elif margin_ratio < self.warning_margin_ratio:
            status = 'warning'
        else:
            status = 'healthy'

        details = {
            'margin_ratio': margin_ratio,
            'leverage_used': leverage_used,
            'total_wallet_balance': total_wallet_balance,
            'total_margin_balance': total_margin_balance,
            'unrealized_pnl': total_unrealized_pnl,
            'position_margin': total_position_initial_margin,
            'available_balance': available_balance,
            'status': status,
            'timestamp': self.last_check
        }

        # Track history
        self.margin_history.append(details)
        if len(self.margin_history) > 1000:  # Keep last 1000 checks
            self.margin_history = self.margin_history[-1000:]

        # Log status
        if status == 'critical':
            logger.error(f"🚨 CRITICAL MARGIN: Ratio={margin_ratio:.2f}, Leverage={leverage_used:.2f}x, "
                        f"Available=${available_balance:.2f}")
            self.warnings_sent += 1
        elif status == 'warning':
            logger.warning(f"⚠️  LOW MARGIN: Ratio={margin_ratio:.2f}, Leverage={leverage_used:.2f}x, "
                          f"Available=${available_balance:.2f}")
            self.warnings_sent += 1
        else:
            logger.debug(f"✅ Margin healthy: Ratio={margin_ratio:.2f}, Leverage={leverage_used:.2f}x")

        return status, details

    def suggest_action(self, margin_status: str, details: Dict,
                      open_positions: List[Dict]) -> Optional[Dict]:
        """
        Suggest action to improve margin health

        Returns:
            Action dict with 'type' and parameters, or None if no action needed
        """
        if margin_status == 'healthy':
            return None

        margin_ratio = details['margin_ratio']
        available_balance = details['available_balance']

        # Critical: Must act immediately
        if margin_status == 'critical':
            # Find most loss-making position
            worst_position = self._find_worst_position(open_positions)

            if worst_position:
                action = {
                    'type': 'reduce_position',
                    'reason': f'Critical margin ratio: {margin_ratio:.2f}',
                    'symbol': worst_position['symbol'],
                    'current_size': worst_position['position_amt'],
                    'reduce_pct': 50,  # Reduce by 50%
                    'urgency': 'critical'
                }
                logger.error(f"🚨 ACTION REQUIRED: {action}")
                return action

            # If no positions but still critical, something is wrong
            logger.error("Critical margin but no positions found - check account!")
            return None

        # Warning: Consider reducing if trend is bad
        if margin_status == 'warning':
            # Check if margin is deteriorating
            if self._is_margin_deteriorating():
                worst_position = self._find_worst_position(open_positions)

                if worst_position and worst_position['unrealized_pnl'] < 0:
                    action = {
                        'type': 'reduce_position',
                        'reason': f'Margin ratio declining: {margin_ratio:.2f}',
                        'symbol': worst_position['symbol'],
                        'current_size': worst_position['position_amt'],
                        'reduce_pct': 30,  # Reduce by 30%
                        'urgency': 'warning'
                    }
                    logger.warning(f"⚠️  SUGGESTED ACTION: {action}")
                    return action

        return None

    def _find_worst_position(self, positions: List[Dict]) -> Optional[Dict]:
        """Find position with worst P&L or highest risk"""
        if not positions:
            return None

        # Filter to actual positions (not zero)
        active_positions = [
            p for p in positions
            if abs(float(p.get('positionAmt', 0))) > 0
        ]

        if not active_positions:
            return None

        # Sort by unrealized PnL (worst first)
        sorted_positions = sorted(
            active_positions,
            key=lambda p: float(p.get('unRealizedProfit', 0))
        )

        return sorted_positions[0]

    def _is_margin_deteriorating(self) -> bool:
        """Check if margin ratio is trending down"""
        if len(self.margin_history) < 5:
            return False

        # Check last 5 margin ratios
        recent = self.margin_history[-5:]
        ratios = [r['margin_ratio'] for r in recent if r['margin_ratio'] != float('inf')]

        if len(ratios) < 3:
            return False

        # Check if declining
        return ratios[-1] < ratios[-2] < ratios[-3]

    def can_open_new_position(self, position_size_usdt: float,
                             current_margin_balance: float) -> Tuple[bool, str]:
        """
        Check if we can safely open a new position

        Args:
            position_size_usdt: Size of new position in USDT
            current_margin_balance: Current margin balance

        Returns:
            (can_open, reason)
        """
        # Check if we have recent margin data
        if not self.margin_history:
            return False, "No margin data available"

        latest = self.margin_history[-1]
        current_ratio = latest['margin_ratio']
        leverage_used = latest['leverage_used']

        # Don't open if margin is not healthy
        if latest['status'] != 'healthy':
            return False, f"Margin not healthy: {latest['status']}"

        # Check if leverage would be too high
        new_position_margin = position_size_usdt * self.max_leverage_used
        new_total_margin = latest['position_margin'] + new_position_margin

        if current_margin_balance > 0:
            new_leverage = new_total_margin / current_margin_balance

            if new_leverage > self.max_leverage_used:
                return False, f"Would exceed max leverage: {new_leverage:.2f}x > {self.max_leverage_used}x"

            # Calculate what new margin ratio would be
            new_margin_ratio = current_margin_balance / new_total_margin

            if new_margin_ratio < self.warning_margin_ratio:
                return False, f"Would reduce margin ratio too much: {new_margin_ratio:.2f}"

        return True, "Safe to open position"

    def get_max_safe_position_size(self, current_margin_balance: float,
                                   current_position_margin: float) -> float:
        """Calculate maximum safe position size in USDT"""
        if current_margin_balance <= 0:
            return 0.0

        # Target: maintain at least warning_margin_ratio
        # new_margin_ratio = margin_balance / (current_pos_margin + new_pos_margin)
        # Solve for new_pos_margin:
        # new_pos_margin = (margin_balance / target_ratio) - current_pos_margin

        target_ratio = self.warning_margin_ratio
        max_total_margin = current_margin_balance / target_ratio
        max_new_position = max_total_margin - current_position_margin

        # Apply safety factor (80% of theoretical max)
        safe_max = max_new_position * 0.8

        return max(0.0, safe_max)
