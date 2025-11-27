"""
API Rate Limiter
Prevents Binance API ban by controlling request rate
"""

import logging
import time
from collections import deque
from datetime import datetime, timedelta
from typing import Dict, Optional

logger = logging.getLogger(__name__)

class APIRateLimiter:
    """
    Rate limiter for Binance API calls

    Binance limits:
    - 1200 requests per minute (weight-based)
    - 10 orders per second
    - 100,000 orders per 24 hours
    """

    def __init__(self, config: Dict):
        # Weight-based limits
        self.max_weight_per_minute = config.get('max_weight_per_minute', 1000)  # 1000 (safety margin)
        self.max_orders_per_second = config.get('max_orders_per_second', 8)     # 8 (safety margin)
        self.max_orders_per_day = config.get('max_orders_per_day', 90000)       # 90k (safety margin)

        # Tracking
        self.weight_window = deque()  # (timestamp, weight)
        self.order_window_second = deque()  # timestamps
        self.order_window_day = deque()  # timestamps

        # Statistics
        self.total_calls = 0
        self.total_weight = 0
        self.total_orders = 0
        self.blocked_calls = 0

        logger.info(f"API Rate Limiter initialized: {self.max_weight_per_minute} weight/min, "
                   f"{self.max_orders_per_second} orders/sec")

    def wait_if_needed(self, weight: int = 1, is_order: bool = False) -> bool:
        """
        Check if we need to wait before making API call

        Args:
            weight: API weight of the call (1 for most GET requests)
            is_order: True if this is an order placement

        Returns:
            True if call was allowed, False if permanently blocked
        """
        now = time.time()

        # Clean old entries
        self._clean_old_entries(now)

        # Check weight limit
        current_weight = sum(w for _, w in self.weight_window)
        if current_weight + weight > self.max_weight_per_minute:
            wait_time = self._calculate_weight_wait_time(now)
            if wait_time > 60:  # Don't wait more than 1 minute
                logger.error(f"Rate limit would require {wait_time:.1f}s wait - too long!")
                self.blocked_calls += 1
                return False

            logger.warning(f"Rate limit approaching, waiting {wait_time:.1f}s...")
            time.sleep(wait_time)
            now = time.time()
            self._clean_old_entries(now)

        # Check order limits (if this is an order)
        if is_order:
            # Per-second limit
            orders_last_second = len([t for t in self.order_window_second if now - t <= 1.0])
            if orders_last_second >= self.max_orders_per_second:
                wait_time = 1.0 - (now - min(self.order_window_second))
                logger.warning(f"Order rate limit, waiting {wait_time:.2f}s...")
                time.sleep(wait_time)
                now = time.time()
                self._clean_old_entries(now)

            # Per-day limit
            orders_last_day = len(self.order_window_day)
            if orders_last_day >= self.max_orders_per_day:
                logger.error(f"Daily order limit reached: {orders_last_day}/{self.max_orders_per_day}")
                self.blocked_calls += 1
                return False

        # Record this call
        self.weight_window.append((now, weight))
        self.total_calls += 1
        self.total_weight += weight

        if is_order:
            self.order_window_second.append(now)
            self.order_window_day.append(now)
            self.total_orders += 1

        return True

    def _clean_old_entries(self, now: float):
        """Remove entries outside tracking windows"""
        # Clean weight window (60 seconds)
        while self.weight_window and now - self.weight_window[0][0] > 60:
            self.weight_window.popleft()

        # Clean order second window
        while self.order_window_second and now - self.order_window_second[0] > 1.0:
            self.order_window_second.popleft()

        # Clean order day window
        while self.order_window_day and now - self.order_window_day[0] > 86400:
            self.order_window_day.popleft()

    def _calculate_weight_wait_time(self, now: float) -> float:
        """Calculate how long to wait for weight limit to recover"""
        if not self.weight_window:
            return 0.0

        # Find oldest entry that would expire soonest
        oldest_time = self.weight_window[0][0]
        wait_time = 60.0 - (now - oldest_time) + 0.1  # Add 0.1s buffer
        return max(0.0, wait_time)

    def get_current_usage(self) -> Dict:
        """Get current usage statistics"""
        now = time.time()
        self._clean_old_entries(now)

        current_weight = sum(w for _, w in self.weight_window)
        weight_pct = (current_weight / self.max_weight_per_minute) * 100

        orders_last_second = len([t for t in self.order_window_second if now - t <= 1.0])
        orders_last_day = len(self.order_window_day)

        return {
            'weight_used': current_weight,
            'weight_limit': self.max_weight_per_minute,
            'weight_percent': weight_pct,
            'orders_per_second': orders_last_second,
            'orders_today': orders_last_day,
            'orders_today_limit': self.max_orders_per_day,
            'total_calls': self.total_calls,
            'total_orders': self.total_orders,
            'blocked_calls': self.blocked_calls
        }

    def is_healthy(self) -> bool:
        """Check if rate limiter is in healthy state"""
        usage = self.get_current_usage()

        # Warning thresholds
        if usage['weight_percent'] > 80:
            logger.warning(f"High API weight usage: {usage['weight_percent']:.1f}%")
            return False

        if usage['orders_today'] > self.max_orders_per_day * 0.8:
            logger.warning(f"High daily order count: {usage['orders_today']}/{self.max_orders_per_day}")
            return False

        return True

    def reset_daily_counters(self):
        """Reset daily counters (call at UTC 00:00)"""
        self.order_window_day.clear()
        logger.info("Daily order counter reset")
