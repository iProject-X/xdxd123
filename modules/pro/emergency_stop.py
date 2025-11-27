"""
Emergency Stop Handler
Safely closes all positions on Ctrl+C or emergency conditions
"""

import logging
import signal
import sys
from typing import Dict, List, Optional, Callable
from datetime import datetime

logger = logging.getLogger(__name__)

class EmergencyStopHandler:
    """
    Handles emergency shutdown scenarios:
    - Ctrl+C / SIGINT
    - SIGTERM
    - Critical errors
    - Market crashes
    """

    def __init__(self, config: Dict):
        self.enabled = config.get('emergency_stop_enabled', True)
        self.close_positions_on_stop = config.get('close_positions_on_stop', True)
        self.max_close_attempts = config.get('max_close_attempts', 3)
        self.close_timeout_sec = config.get('close_timeout_sec', 30)

        # Callbacks
        self.get_positions_callback: Optional[Callable] = None
        self.close_position_callback: Optional[Callable] = None

        # State
        self.shutdown_in_progress = False
        self.shutdown_reason = None
        self.original_sigint_handler = None
        self.original_sigterm_handler = None

        logger.info("Emergency Stop Handler initialized")

    def register_handlers(self):
        """Register signal handlers"""
        if not self.enabled:
            logger.warning("Emergency stop handler disabled")
            return

        # Save original handlers
        self.original_sigint_handler = signal.getsignal(signal.SIGINT)
        self.original_sigterm_handler = signal.getsignal(signal.SIGTERM)

        # Register our handlers
        signal.signal(signal.SIGINT, self._handle_signal)
        signal.signal(signal.SIGTERM, self._handle_signal)

        logger.info("Signal handlers registered (Ctrl+C will safely close positions)")

    def set_callbacks(self, get_positions_fn: Callable, close_position_fn: Callable):
        """
        Set callbacks for position management

        Args:
            get_positions_fn: Function that returns list of open positions
            close_position_fn: Function that closes a position (symbol, size, side)
        """
        self.get_positions_callback = get_positions_fn
        self.close_position_callback = close_position_fn

    def _handle_signal(self, signum, frame):
        """Handle termination signals"""
        signal_name = 'SIGINT' if signum == signal.SIGINT else 'SIGTERM'

        logger.warning(f"\n{'='*60}")
        logger.warning(f"🛑 {signal_name} received - Initiating emergency shutdown")
        logger.warning(f"{'='*60}")

        self.trigger_emergency_stop(reason=f"{signal_name} signal")

    def trigger_emergency_stop(self, reason: str):
        """
        Trigger emergency stop

        Args:
            reason: Reason for emergency stop
        """
        if self.shutdown_in_progress:
            logger.warning("Shutdown already in progress...")
            return

        self.shutdown_in_progress = True
        self.shutdown_reason = reason

        logger.warning(f"🚨 EMERGENCY STOP TRIGGERED: {reason}")

        try:
            if self.close_positions_on_stop:
                self._close_all_positions()
            else:
                logger.warning("⚠️  Position closing disabled - positions remain open!")

        except Exception as e:
            logger.error(f"Error during emergency shutdown: {e}")

        finally:
            logger.info("Emergency shutdown complete")
            self._cleanup_and_exit()

    def _close_all_positions(self):
        """Close all open positions"""
        if not self.get_positions_callback or not self.close_position_callback:
            logger.error("Position callbacks not set - cannot close positions!")
            logger.error("You must close positions manually via Binance UI")
            return

        try:
            logger.info("Fetching open positions...")
            positions = self.get_positions_callback()

            if not positions:
                logger.info("✅ No open positions to close")
                return

            active_positions = [
                p for p in positions
                if abs(float(p.get('positionAmt', 0))) > 0
            ]

            if not active_positions:
                logger.info("✅ No active positions to close")
                return

            logger.warning(f"Found {len(active_positions)} positions to close")

            # Close each position
            for position in active_positions:
                symbol = position['symbol']
                position_amt = float(position['positionAmt'])
                entry_price = float(position['entryPrice'])
                unrealized_pnl = float(position.get('unRealizedProfit', 0))

                logger.warning(f"Closing {symbol}: size={position_amt}, "
                             f"entry=${entry_price:.2f}, PnL=${unrealized_pnl:.2f}")

                # Try to close with retries
                for attempt in range(self.max_close_attempts):
                    try:
                        # Determine side (opposite of position)
                        side = 'SELL' if position_amt > 0 else 'BUY'
                        quantity = abs(position_amt)

                        # Close position
                        result = self.close_position_callback(symbol, quantity, side)

                        if result:
                            logger.info(f"✅ Closed {symbol} successfully")
                            break
                        else:
                            logger.warning(f"Failed to close {symbol}, attempt {attempt+1}/{self.max_close_attempts}")

                    except Exception as e:
                        logger.error(f"Error closing {symbol}: {e}")

                    if attempt < self.max_close_attempts - 1:
                        import time
                        time.sleep(1)  # Wait 1 sec between retries

                else:
                    logger.error(f"❌ Failed to close {symbol} after {self.max_close_attempts} attempts")
                    logger.error(f"⚠️  MANUAL ACTION REQUIRED: Close {symbol} via Binance UI")

            logger.info("✅ Position closing complete")

        except Exception as e:
            logger.error(f"Error closing positions: {e}")
            logger.error("⚠️  MANUAL ACTION REQUIRED: Check and close positions via Binance UI")

    def _cleanup_and_exit(self):
        """Cleanup and exit"""
        logger.info("Performing cleanup...")

        # Restore original signal handlers
        if self.original_sigint_handler:
            signal.signal(signal.SIGINT, self.original_sigint_handler)
        if self.original_sigterm_handler:
            signal.signal(signal.SIGTERM, self.original_sigterm_handler)

        logger.info("="*60)
        logger.info("🛑 Bot stopped safely")
        logger.info("="*60)

        sys.exit(0)

    def check_emergency_conditions(self, market_data: Dict) -> Optional[str]:
        """
        Check if emergency stop should be triggered based on market conditions

        Args:
            market_data: Current market data

        Returns:
            Reason string if emergency stop needed, None otherwise
        """
        # 1. Extreme price movement
        btc_change_1h = market_data.get('btc_change_1h_pct', 0)
        if abs(btc_change_1h) > 10:  # BTC moved >10% in 1 hour
            return f"Extreme BTC movement: {btc_change_1h:+.1f}% in 1 hour"

        # 2. Funding rate explosion
        max_funding = market_data.get('max_funding_rate', 0)
        if abs(max_funding) > 2.0:  # >2% funding
            return f"Extreme funding rate: {max_funding:.2f}%"

        # 3. Binance issues
        if market_data.get('binance_status') == 'down':
            return "Binance API issues detected"

        return None


class EmergencyConditionMonitor:
    """
    Monitors various emergency conditions that should trigger stop
    """

    def __init__(self, config: Dict):
        self.enabled = config.get('monitor_emergency_conditions', True)
        self.check_interval_sec = config.get('emergency_check_interval', 30)

        # Thresholds
        self.max_btc_move_1h = config.get('max_btc_move_1h_pct', 10)
        self.max_funding_rate = config.get('max_funding_rate_emergency', 2.0)
        self.max_consecutive_api_errors = config.get('max_consecutive_api_errors', 5)

        # Tracking
        self.consecutive_api_errors = 0
        self.last_btc_price = None
        self.last_check_time = None

        logger.info("Emergency Condition Monitor initialized")

    def check_conditions(self, current_btc_price: float,
                        max_funding: float,
                        api_error_occurred: bool) -> Optional[str]:
        """
        Check all emergency conditions

        Returns:
            Reason string if emergency detected, None otherwise
        """
        if not self.enabled:
            return None

        now = datetime.now()

        # 1. API errors
        if api_error_occurred:
            self.consecutive_api_errors += 1
            if self.consecutive_api_errors >= self.max_consecutive_api_errors:
                return f"Too many consecutive API errors: {self.consecutive_api_errors}"
        else:
            self.consecutive_api_errors = 0

        # 2. BTC price movement
        if self.last_btc_price and self.last_check_time:
            time_diff = (now - self.last_check_time).total_seconds() / 3600  # hours
            if time_diff > 0:
                price_change_pct = ((current_btc_price - self.last_btc_price) / self.last_btc_price) * 100
                hourly_change = price_change_pct / time_diff

                if abs(hourly_change) > self.max_btc_move_1h:
                    return f"Extreme BTC movement: {hourly_change:+.1f}%/hour"

        # 3. Funding rate explosion
        if abs(max_funding) > self.max_funding_rate:
            return f"Extreme funding rate: {max_funding:.2f}%"

        # Update tracking
        self.last_btc_price = current_btc_price
        self.last_check_time = now

        return None

    def reset(self):
        """Reset error counters"""
        self.consecutive_api_errors = 0
