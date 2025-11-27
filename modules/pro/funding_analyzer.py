"""
Funding Rate Dynamics Analyzer
Predicts funding rate movements and optimal entry timing
"""

import logging
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta
import statistics

logger = logging.getLogger(__name__)

class FundingDynamicsAnalyzer:
    """
    Analyzes funding rate dynamics to predict optimal entry/exit
    """

    def __init__(self, config: Dict):
        self.min_funding_multiple = config.get('min_funding_multiple', 1.2)  # 1.2x historical avg
        self.max_hours_to_funding = config.get('max_hours_to_funding', 6)
        self.min_hours_to_funding = config.get('min_hours_to_funding', 2)
        self.max_oi_short_ratio = config.get('max_oi_short_ratio', 0.6)  # Max 60% shorts

        # Historical tracking
        self.funding_history = {}  # symbol -> list of funding rates

        logger.info("Funding Dynamics Analyzer initialized")

    def should_enter(self, symbol: str, current_funding: float,
                    market_data: Dict) -> Tuple[bool, str]:
        """
        Determine if now is good time to enter

        Returns:
            (should_enter, reason)
        """
        reasons = []

        # 1. Funding vs historical average
        avg_funding = self._get_avg_funding(symbol)
        if avg_funding and current_funding < avg_funding * self.min_funding_multiple:
            reasons.append(
                f"Funding below threshold: {current_funding:.3f}% < {avg_funding*self.min_funding_multiple:.3f}%"
            )

        # 2. Funding trend
        trend = self._get_funding_trend(symbol)
        if trend and trend < 0:
            reasons.append(f"Funding trending down: {trend:.4f}")

        # 3. Time to funding
        hours_to_funding = market_data.get('hours_to_next_funding', 999)
        if not (self.min_hours_to_funding <= hours_to_funding <= self.max_hours_to_funding):
            reasons.append(
                f"Bad timing: {hours_to_funding:.1f}h to funding (optimal: {self.min_hours_to_funding}-{self.max_hours_to_funding}h)"
            )

        # 4. Open Interest analysis
        oi_short_ratio = market_data.get('oi_short_ratio', 0.5)
        if oi_short_ratio > self.max_oi_short_ratio:
            reasons.append(
                f"Too many shorts: {oi_short_ratio:.1%} > {self.max_oi_short_ratio:.1%}"
            )

        if reasons:
            return False, "; ".join(reasons)

        return True, "All funding dynamics criteria met"

    def update_funding_history(self, symbol: str, funding_rate: float):
        """Add funding rate to history"""
        if symbol not in self.funding_history:
            self.funding_history[symbol] = []

        self.funding_history[symbol].append({
            'timestamp': datetime.now(),
            'rate': funding_rate
        })

        # Keep last 90 days
        cutoff = datetime.now() - timedelta(days=90)
        self.funding_history[symbol] = [
            f for f in self.funding_history[symbol]
            if f['timestamp'] > cutoff
        ]

    def _get_avg_funding(self, symbol: str, days: int = 30) -> Optional[float]:
        """Get average funding rate"""
        if symbol not in self.funding_history:
            return None

        cutoff = datetime.now() - timedelta(days=days)
        recent = [
            f['rate'] for f in self.funding_history[symbol]
            if f['timestamp'] > cutoff
        ]

        if not recent:
            return None

        return statistics.mean(recent)

    def _get_funding_trend(self, symbol: str, hours: int = 24) -> Optional[float]:
        """
        Get funding rate trend (positive = increasing, negative = decreasing)
        """
        if symbol not in self.funding_history:
            return None

        cutoff = datetime.now() - timedelta(hours=hours)
        recent = [
            f for f in self.funding_history[symbol]
            if f['timestamp'] > cutoff
        ]

        if len(recent) < 3:
            return None

        # Simple linear regression
        values = [f['rate'] for f in recent]
        n = len(values)
        x_values = list(range(n))

        x_mean = sum(x_values) / n
        y_mean = sum(values) / n

        numerator = sum((x_values[i] - x_mean) * (values[i] - y_mean) for i in range(n))
        denominator = sum((x_values[i] - x_mean) ** 2 for i in range(n))

        if denominator == 0:
            return 0.0

        return numerator / denominator

    def calculate_hours_to_funding(self) -> float:
        """Calculate hours until next funding payment"""
        now = datetime.utcnow()

        # Funding times: 00:00, 08:00, 16:00 UTC
        funding_hours = [0, 8, 16]

        current_hour = now.hour
        current_minute = now.minute

        # Find next funding time
        for fh in funding_hours:
            if current_hour < fh or (current_hour == fh and current_minute < 5):
                hours_until = fh - current_hour - (current_minute / 60)
                return hours_until

        # Next funding is tomorrow 00:00
        hours_until = 24 - current_hour - (current_minute / 60)
        return hours_until
