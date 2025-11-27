import logging
from typing import Dict, Optional, Tuple

logger = logging.getLogger(__name__)

class RiskManager:
    """
    Manage risk for funding rate arbitrage strategy
    """

    def __init__(self, config: Dict):
        """
        Initialize risk manager

        Args:
            config: Risk management configuration
                - max_position_size_usdt: Maximum position size in USDT
                - max_leverage: Maximum allowed leverage
                - max_open_positions: Maximum number of concurrent positions
                - stop_loss_percent: Stop loss percentage
                - min_liquidity_usdt: Minimum required 24h volume
        """
        self.max_position_size = config.get('max_position_size_usdt', 1000)
        self.max_leverage = config.get('max_leverage', 1)
        self.max_open_positions = config.get('max_open_positions', 5)
        self.stop_loss_percent = config.get('stop_loss_percent', 2.0)
        self.min_liquidity = config.get('min_liquidity_usdt', 50000)

        logger.info(f"Risk Manager initialized: "
                   f"Max position ${self.max_position_size}, "
                   f"Max leverage {self.max_leverage}x, "
                   f"Max positions {self.max_open_positions}")

    def calculate_position_size(self, available_balance: float,
                                risk_percent: float = 10.0) -> float:
        """
        Calculate safe position size based on available balance

        Args:
            available_balance: Available balance in USDT
            risk_percent: Percentage of balance to risk (default 10%)

        Returns:
            Recommended position size in USDT
        """
        # Calculate position size based on risk percentage
        position_by_risk = available_balance * (risk_percent / 100)

        # Apply maximum position size limit
        position_size = min(position_by_risk, self.max_position_size)

        logger.debug(f"Calculated position size: ${position_size:.2f} "
                    f"(balance: ${available_balance:.2f}, risk: {risk_percent}%)")

        return position_size

    def check_liquidity(self, volume_24h: float, quote_volume_24h: float,
                       position_size: float) -> Tuple[bool, str]:
        """
        Check if market has sufficient liquidity

        Args:
            volume_24h: 24h trading volume
            quote_volume_24h: 24h quote volume (in USDT)
            position_size: Intended position size

        Returns:
            Tuple of (is_sufficient, reason)
        """
        # Check minimum liquidity requirement
        if quote_volume_24h < self.min_liquidity:
            return False, f"Insufficient liquidity: ${quote_volume_24h:.0f} < ${self.min_liquidity:.0f}"

        # Position should not exceed 1% of 24h volume
        max_recommended = quote_volume_24h * 0.01
        if position_size > max_recommended:
            return False, f"Position too large for market depth: ${position_size:.0f} > ${max_recommended:.0f}"

        return True, "Liquidity check passed"

    def check_balance(self, spot_balance: float, futures_balance: float,
                     position_size: float) -> Tuple[bool, str]:
        """
        Check if balances are sufficient for position

        Args:
            spot_balance: Available spot balance in USDT
            futures_balance: Available futures balance in USDT
            position_size: Intended position size

        Returns:
            Tuple of (is_sufficient, reason)
        """
        # For arbitrage, we need balance on both spot and futures
        # Spot: need position_size to buy
        # Futures: need margin (position_size / leverage)

        required_spot = position_size
        required_futures = position_size / self.max_leverage

        # Add buffer for fees (0.2% total)
        buffer = 1.002
        required_spot *= buffer
        required_futures *= buffer

        if spot_balance < required_spot:
            return False, f"Insufficient spot balance: ${spot_balance:.2f} < ${required_spot:.2f}"

        if futures_balance < required_futures:
            return False, f"Insufficient futures balance: ${futures_balance:.2f} < ${required_futures:.2f}"

        return True, "Balance check passed"

    def check_position_limit(self, current_positions: int) -> Tuple[bool, str]:
        """
        Check if can open new position

        Args:
            current_positions: Number of currently open positions

        Returns:
            Tuple of (can_open, reason)
        """
        if current_positions >= self.max_open_positions:
            return False, f"Max positions reached: {current_positions}/{self.max_open_positions}"

        return True, f"Position limit OK: {current_positions}/{self.max_open_positions}"

    def calculate_stop_loss(self, entry_price: float, is_long: bool = True) -> float:
        """
        Calculate stop loss price

        Args:
            entry_price: Entry price
            is_long: True if long position, False if short

        Returns:
            Stop loss price
        """
        if is_long:
            stop_loss = entry_price * (1 - self.stop_loss_percent / 100)
        else:
            stop_loss = entry_price * (1 + self.stop_loss_percent / 100)

        return stop_loss

    def validate_trade(self, spot_balance: float, futures_balance: float,
                      position_size: float, volume_24h: float,
                      quote_volume_24h: float, current_positions: int) -> Tuple[bool, Dict]:
        """
        Validate all risk checks before opening position

        Args:
            spot_balance: Available spot balance
            futures_balance: Available futures balance
            position_size: Intended position size
            volume_24h: 24h trading volume
            quote_volume_24h: 24h quote volume
            current_positions: Number of open positions

        Returns:
            Tuple of (is_valid, checks_result)
        """
        checks = {}

        # Check balance
        balance_ok, balance_msg = self.check_balance(
            spot_balance, futures_balance, position_size
        )
        checks['balance'] = {'passed': balance_ok, 'message': balance_msg}

        # Check liquidity
        liquidity_ok, liquidity_msg = self.check_liquidity(
            volume_24h, quote_volume_24h, position_size
        )
        checks['liquidity'] = {'passed': liquidity_ok, 'message': liquidity_msg}

        # Check position limit
        limit_ok, limit_msg = self.check_position_limit(current_positions)
        checks['position_limit'] = {'passed': limit_ok, 'message': limit_msg}

        # All checks must pass
        all_passed = balance_ok and liquidity_ok and limit_ok

        if all_passed:
            logger.info("All risk checks passed")
        else:
            failed_checks = [k for k, v in checks.items() if not v['passed']]
            logger.warning(f"Risk checks failed: {', '.join(failed_checks)}")

        return all_passed, checks

    def adjust_position_for_risk(self, initial_position_size: float,
                                 spot_balance: float, futures_balance: float,
                                 quote_volume_24h: float) -> float:
        """
        Adjust position size to meet all risk requirements

        Args:
            initial_position_size: Initial desired position size
            spot_balance: Available spot balance
            futures_balance: Available futures balance
            quote_volume_24h: 24h quote volume

        Returns:
            Adjusted position size
        """
        position_size = initial_position_size

        # Limit by balance
        max_by_spot = spot_balance * 0.998  # Leave buffer for fees
        max_by_futures = futures_balance * self.max_leverage * 0.998
        position_size = min(position_size, max_by_spot, max_by_futures)

        # Limit by liquidity (max 1% of 24h volume)
        max_by_liquidity = quote_volume_24h * 0.01
        position_size = min(position_size, max_by_liquidity)

        # Apply maximum position size
        position_size = min(position_size, self.max_position_size)

        if position_size < initial_position_size:
            logger.info(f"Position adjusted from ${initial_position_size:.2f} "
                       f"to ${position_size:.2f} for risk management")

        return position_size
