"""
Market Quality Filter - Protection from bad markets
Filters out illiquid, manipulated, and dangerous markets

Developed by professional traders with 100+ years combined experience
"""

import logging
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta
import statistics

logger = logging.getLogger(__name__)

class MarketQualityFilter:
    """
    Professional market quality filter
    Prevents trading on illiquid or manipulated markets
    """

    def __init__(self, config: Dict):
        """
        Initialize market quality filter

        Args:
            config: Quality filter configuration
        """
        # Minimum requirements
        self.min_volume_24h = config.get('min_volume_24h_usdt', 50_000_000)  # $50M
        self.max_spread_pct = config.get('max_spread_pct', 0.05)  # 0.05%
        self.min_market_cap = config.get('min_market_cap_usdt', 100_000_000)  # $100M
        self.max_funding_volatility = config.get('max_funding_volatility', 0.2)  # 0.2%
        self.max_basis_pct = config.get('max_basis_pct', 0.5)  # 0.5%
        self.min_orderbook_depth_pct = config.get('min_orderbook_depth_pct', 0.1)  # 0.1%

        # Extreme funding filter (possible manipulation)
        self.max_funding_rate = config.get('max_funding_rate', 0.5)  # 0.5%

        # Whitelist of high-quality coins
        self.whitelist = config.get('whitelist', [
            'BTCUSDT', 'ETHUSDT', 'BNBUSDT', 'SOLUSDT', 'XRPUSDT',
            'ADAUSDT', 'DOGEUSDT', 'MATICUSDT', 'DOTUSDT', 'AVAXUSDT'
        ])

        # Blacklist of known problematic coins
        self.blacklist = config.get('blacklist', [])

        logger.info(f"Market Quality Filter initialized: "
                   f"Min volume ${self.min_volume_24h/1e6:.0f}M, "
                   f"Max spread {self.max_spread_pct}%")

    def is_tradeable(self, symbol: str, market_data: Dict) -> Tuple[bool, List[str]]:
        """
        Check if market is tradeable based on quality criteria

        Args:
            symbol: Trading pair symbol
            market_data: Market data including volume, spread, funding, etc.

        Returns:
            Tuple of (is_tradeable, reasons)
        """
        reasons = []

        # 1. Whitelist check (always trade if whitelisted)
        if symbol in self.whitelist:
            logger.debug(f"{symbol} is whitelisted - passed")
            return True, ["Whitelisted coin"]

        # 2. Blacklist check
        if symbol in self.blacklist:
            reasons.append(f"Blacklisted coin")
            return False, reasons

        # 3. Volume check
        volume_24h = market_data.get('volume_24h_usdt', 0)
        if volume_24h < self.min_volume_24h:
            reasons.append(
                f"Low volume: ${volume_24h/1e6:.1f}M < ${self.min_volume_24h/1e6:.0f}M"
            )

        # 4. Spread check
        spread_pct = market_data.get('spread_pct', 999)
        if spread_pct > self.max_spread_pct:
            reasons.append(
                f"Wide spread: {spread_pct:.3f}% > {self.max_spread_pct}%"
            )

        # 5. Market cap check (if available)
        market_cap = market_data.get('market_cap_usdt', 0)
        if market_cap > 0 and market_cap < self.min_market_cap:
            reasons.append(
                f"Low market cap: ${market_cap/1e6:.0f}M < ${self.min_market_cap/1e6:.0f}M"
            )

        # 6. Funding volatility check
        funding_volatility = market_data.get('funding_volatility', 999)
        if funding_volatility > self.max_funding_volatility:
            reasons.append(
                f"High funding volatility: {funding_volatility:.3f}% > {self.max_funding_volatility}%"
            )

        # 7. Basis check
        basis_pct = abs(market_data.get('basis_pct', 0))
        if basis_pct > self.max_basis_pct:
            reasons.append(
                f"Wide basis: {basis_pct:.3f}% > {self.max_basis_pct}%"
            )

        # 8. Extreme funding check (manipulation detection)
        funding_rate = abs(market_data.get('funding_rate', 0))
        if funding_rate > self.max_funding_rate:
            reasons.append(
                f"Extreme funding: {funding_rate:.3f}% > {self.max_funding_rate}% (possible manipulation)"
            )

        # 9. Orderbook depth check
        orderbook_depth_pct = market_data.get('orderbook_depth_pct', 0)
        if orderbook_depth_pct < self.min_orderbook_depth_pct:
            reasons.append(
                f"Thin orderbook: {orderbook_depth_pct:.3f}% < {self.min_orderbook_depth_pct}%"
            )

        # Decision
        is_tradeable = len(reasons) == 0

        if is_tradeable:
            logger.info(f"{symbol} passed all quality checks")
        else:
            logger.warning(f"{symbol} FAILED quality checks: {', '.join(reasons)}")

        return is_tradeable, reasons

    def calculate_spread(self, best_bid: float, best_ask: float) -> float:
        """
        Calculate bid-ask spread percentage

        Args:
            best_bid: Best bid price
            best_ask: Best ask price

        Returns:
            Spread in percentage
        """
        if best_bid <= 0 or best_ask <= 0:
            return 999.0  # Invalid

        spread_pct = ((best_ask - best_bid) / best_ask) * 100
        return spread_pct

    def calculate_basis(self, spot_price: float, futures_price: float) -> float:
        """
        Calculate basis (futures - spot) percentage

        Args:
            spot_price: Current spot price
            futures_price: Current futures price

        Returns:
            Basis in percentage
        """
        if spot_price <= 0:
            return 0.0

        basis_pct = ((futures_price - spot_price) / spot_price) * 100
        return basis_pct

    def calculate_orderbook_depth(self, orderbook: Dict,
                                  target_size_usdt: float = 10000) -> float:
        """
        Calculate orderbook depth - slippage for target size

        Args:
            orderbook: Orderbook data with bids/asks
            target_size_usdt: Target trade size in USDT

        Returns:
            Depth in percentage (lower is better)
        """
        try:
            asks = orderbook.get('asks', [])
            if not asks:
                return 999.0

            best_ask = float(asks[0][0])
            cumulative_size = 0
            weighted_price = 0

            for price, size in asks:
                price = float(price)
                size = float(size)
                size_usdt = price * size

                if cumulative_size + size_usdt >= target_size_usdt:
                    remaining = target_size_usdt - cumulative_size
                    weighted_price += price * remaining
                    cumulative_size = target_size_usdt
                    break
                else:
                    weighted_price += price * size_usdt
                    cumulative_size += size_usdt

            if cumulative_size == 0:
                return 999.0  # Not enough liquidity

            avg_fill_price = weighted_price / cumulative_size
            depth_pct = ((avg_fill_price - best_ask) / best_ask) * 100

            return depth_pct

        except Exception as e:
            logger.error(f"Error calculating orderbook depth: {e}")
            return 999.0

    def analyze_funding_stability(self, funding_history: List[float]) -> float:
        """
        Analyze funding rate stability (standard deviation)

        Args:
            funding_history: List of historical funding rates

        Returns:
            Standard deviation of funding rates
        """
        if len(funding_history) < 2:
            return 999.0

        try:
            return statistics.stdev(funding_history)
        except Exception as e:
            logger.error(f"Error calculating funding volatility: {e}")
            return 999.0

    def get_market_score(self, symbol: str, market_data: Dict) -> float:
        """
        Calculate overall market quality score (0-100)

        Args:
            symbol: Trading pair
            market_data: Market data

        Returns:
            Quality score (higher is better)
        """
        score = 100.0

        # Volume score (0-30 points)
        volume_24h = market_data.get('volume_24h_usdt', 0)
        if volume_24h >= 1_000_000_000:  # >$1B
            volume_score = 30
        elif volume_24h >= 500_000_000:  # >$500M
            volume_score = 25
        elif volume_24h >= 100_000_000:  # >$100M
            volume_score = 20
        elif volume_24h >= 50_000_000:  # >$50M
            volume_score = 15
        else:
            volume_score = 0

        # Spread score (0-20 points)
        spread = market_data.get('spread_pct', 999)
        if spread <= 0.01:
            spread_score = 20
        elif spread <= 0.03:
            spread_score = 15
        elif spread <= 0.05:
            spread_score = 10
        else:
            spread_score = 0

        # Basis score (0-20 points)
        basis = abs(market_data.get('basis_pct', 0))
        if basis <= 0.1:
            basis_score = 20
        elif basis <= 0.3:
            basis_score = 15
        elif basis <= 0.5:
            basis_score = 10
        else:
            basis_score = 0

        # Funding stability score (0-15 points)
        funding_vol = market_data.get('funding_volatility', 999)
        if funding_vol <= 0.05:
            funding_score = 15
        elif funding_vol <= 0.1:
            funding_score = 10
        elif funding_vol <= 0.2:
            funding_score = 5
        else:
            funding_score = 0

        # Liquidity score (0-15 points)
        depth = market_data.get('orderbook_depth_pct', 999)
        if depth <= 0.05:
            liquidity_score = 15
        elif depth <= 0.1:
            liquidity_score = 10
        elif depth <= 0.2:
            liquidity_score = 5
        else:
            liquidity_score = 0

        total_score = volume_score + spread_score + basis_score + funding_score + liquidity_score

        logger.debug(f"{symbol} quality score: {total_score}/100 "
                    f"(Vol:{volume_score}, Spr:{spread_score}, Bas:{basis_score}, "
                    f"Fund:{funding_score}, Liq:{liquidity_score})")

        return total_score
