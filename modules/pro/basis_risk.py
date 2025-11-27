"""
Basis Risk Manager - Protection from price divergence
Monitors and controls spot/futures price divergence

Critical for funding rate arbitrage success
"""

import logging
from typing import Dict, Optional, Tuple
from datetime import datetime
from collections import deque

logger = logging.getLogger(__name__)

class BasisRiskManager:
    """
    Manages basis risk (spot/futures price divergence)
    THIS IS THE #1 KILLER OF FUNDING ARBITRAGE PROFITS
    """

    def __init__(self, config: Dict):
        """
        Initialize basis risk manager

        Args:
            config: Basis risk configuration
        """
        # Maximum allowed basis divergence from entry
        self.max_basis_divergence = config.get('max_basis_divergence_pct', 0.3)  # 0.3%

        # Maximum absolute basis (futures premium/discount)
        self.max_absolute_basis = config.get('max_absolute_basis_pct', 0.5)  # 0.5%

        # Basis flip detection (sign change)
        self.close_on_basis_flip = config.get('close_on_basis_flip', True)

        # Basis expansion rate alarm
        self.max_basis_expansion_rate = config.get('max_basis_expansion_per_hour', 0.1)  # 0.1%/hour

        # History tracking
        self.basis_history_size = config.get('basis_history_size', 100)
        self.basis_history = {}  # symbol -> deque of (timestamp, basis)

        logger.info(f"Basis Risk Manager initialized: "
                   f"Max divergence {self.max_basis_divergence}%, "
                   f"Max absolute {self.max_absolute_basis}%")

    def check_entry_basis(self, symbol: str, spot_price: float,
                         futures_price: float) -> Tuple[bool, str, float]:
        """
        Check if basis is acceptable for entering position

        Args:
            symbol: Trading pair
            spot_price: Current spot price
            futures_price: Current futures price

        Returns:
            Tuple of (is_acceptable, reason, basis_pct)
        """
        basis_pct = self._calculate_basis(spot_price, futures_price)

        # Check absolute basis
        if abs(basis_pct) > self.max_absolute_basis:
            return False, f"Basis too wide: {basis_pct:+.3f}% > {self.max_absolute_basis}%", basis_pct

        logger.info(f"{symbol} entry basis check passed: {basis_pct:+.3f}%")
        return True, "Basis acceptable", basis_pct

    def monitor_position_basis(self, symbol: str, position: Dict,
                               current_spot: float, current_futures: float) -> Tuple[bool, str]:
        """
        Monitor basis for an open position

        Args:
            symbol: Trading pair
            position: Position data with entry_basis
            current_spot: Current spot price
            current_futures: Current futures price

        Returns:
            Tuple of (should_close, reason)
        """
        entry_basis = position.get('entry_basis', 0)
        current_basis = self._calculate_basis(current_spot, current_futures)

        # Track basis history
        self._update_basis_history(symbol, current_basis)

        # Calculate basis change
        basis_change = current_basis - entry_basis

        # 1. Check divergence from entry
        if abs(basis_change) > self.max_basis_divergence:
            return True, f"Basis diverged: {basis_change:+.3f}% > {self.max_basis_divergence}%"

        # 2. Check for basis flip (sign change)
        if self.close_on_basis_flip:
            if self._detect_basis_flip(entry_basis, current_basis):
                return True, f"Basis flip detected: {entry_basis:+.3f}% → {current_basis:+.3f}%"

        # 3. Check basis expansion rate
        expansion_rate = self._calculate_basis_expansion_rate(symbol)
        if expansion_rate is not None and expansion_rate > self.max_basis_expansion_rate:
            return True, f"Basis expanding rapidly: {expansion_rate:.3f}%/hour"

        # 4. Check absolute basis limit
        if abs(current_basis) > self.max_absolute_basis:
            return True, f"Basis too wide: {current_basis:+.3f}% > {self.max_absolute_basis}%"

        logger.debug(f"{symbol} basis OK: entry={entry_basis:+.3f}%, "
                    f"current={current_basis:+.3f}%, change={basis_change:+.3f}%")

        return False, "Basis within acceptable range"

    def calculate_basis_pnl(self, position: Dict, current_spot: float,
                           current_futures: float) -> float:
        """
        Calculate P&L from basis movement

        Args:
            position: Position data
            current_spot: Current spot price
            current_futures: Current futures price

        Returns:
            Basis P&L in USDT
        """
        entry_basis = position.get('entry_basis', 0)
        current_basis = self._calculate_basis(current_spot, current_futures)

        basis_change = current_basis - entry_basis
        position_size = position.get('position_size', 0)

        # For long spot + short futures:
        # - Basis widening (more positive) = profit
        # - Basis narrowing (more negative) = profit
        # - We benefit from basis compression towards 0

        # If we entered with positive basis and it decreased → profit
        # If we entered with negative basis and it increased (towards 0) → profit

        basis_pnl = -basis_change * position_size / 100

        return basis_pnl

    def get_basis_metrics(self, symbol: str, current_spot: float,
                         current_futures: float) -> Dict:
        """
        Get comprehensive basis metrics

        Args:
            symbol: Trading pair
            current_spot: Current spot price
            current_futures: Current futures price

        Returns:
            Dictionary with basis metrics
        """
        current_basis = self._calculate_basis(current_spot, current_futures)

        metrics = {
            'current_basis_pct': current_basis,
            'absolute_basis_pct': abs(current_basis),
            'spot_price': current_spot,
            'futures_price': current_futures,
            'timestamp': datetime.now().isoformat()
        }

        # Add historical metrics if available
        if symbol in self.basis_history:
            history = list(self.basis_history[symbol])
            if len(history) > 1:
                metrics['basis_volatility'] = self._calculate_basis_volatility(history)
                metrics['basis_trend'] = self._calculate_basis_trend(history)
                metrics['expansion_rate_per_hour'] = self._calculate_basis_expansion_rate(symbol)

        return metrics

    def _calculate_basis(self, spot_price: float, futures_price: float) -> float:
        """Calculate basis percentage"""
        if spot_price <= 0:
            return 0.0

        basis_pct = ((futures_price - spot_price) / spot_price) * 100
        return basis_pct

    def _detect_basis_flip(self, entry_basis: float, current_basis: float) -> bool:
        """Detect if basis flipped sign"""
        # Sign change detection
        if entry_basis > 0 and current_basis < 0:
            return True
        if entry_basis < 0 and current_basis > 0:
            return True
        return False

    def _update_basis_history(self, symbol: str, basis: float):
        """Update basis history for symbol"""
        if symbol not in self.basis_history:
            self.basis_history[symbol] = deque(maxlen=self.basis_history_size)

        timestamp = datetime.now()
        self.basis_history[symbol].append((timestamp, basis))

    def _calculate_basis_expansion_rate(self, symbol: str) -> Optional[float]:
        """Calculate basis expansion rate per hour"""
        if symbol not in self.basis_history:
            return None

        history = list(self.basis_history[symbol])
        if len(history) < 2:
            return None

        # Get basis from 1 hour ago (or earliest available)
        now = datetime.now()
        one_hour_ago = now.timestamp() - 3600

        # Find closest point to 1 hour ago
        past_basis = None
        for timestamp, basis in history:
            if timestamp.timestamp() <= one_hour_ago:
                past_basis = basis

        if past_basis is None:
            past_basis = history[0][1]  # Use oldest if < 1 hour of data

        current_basis = history[-1][1]
        time_diff_hours = (now - history[0][0]).total_seconds() / 3600

        if time_diff_hours == 0:
            return None

        # Rate of change per hour
        expansion_rate = abs(current_basis - past_basis) / time_diff_hours

        return expansion_rate

    def _calculate_basis_volatility(self, history: list) -> float:
        """Calculate basis volatility (standard deviation)"""
        if len(history) < 2:
            return 0.0

        basis_values = [b for _, b in history]

        mean = sum(basis_values) / len(basis_values)
        variance = sum((b - mean) ** 2 for b in basis_values) / len(basis_values)
        std_dev = variance ** 0.5

        return std_dev

    def _calculate_basis_trend(self, history: list) -> float:
        """Calculate basis trend (positive = widening, negative = narrowing)"""
        if len(history) < 2:
            return 0.0

        # Simple linear regression slope
        n = len(history)
        x_values = list(range(n))
        y_values = [b for _, b in history]

        x_mean = sum(x_values) / n
        y_mean = sum(y_values) / n

        numerator = sum((x_values[i] - x_mean) * (y_values[i] - y_mean) for i in range(n))
        denominator = sum((x_values[i] - x_mean) ** 2 for i in range(n))

        if denominator == 0:
            return 0.0

        slope = numerator / denominator
        return slope

    def reset_history(self, symbol: str):
        """Reset basis history for symbol"""
        if symbol in self.basis_history:
            del self.basis_history[symbol]
            logger.debug(f"Reset basis history for {symbol}")
