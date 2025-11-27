"""
Smart Execution Engine - Minimize slippage, maximize fill quality
NO MORE MARKET ORDERS!
"""

import logging
import time
from typing import Dict, Optional, Tuple
from binance.enums import *

logger = logging.getLogger(__name__)

class SmartExecutionEngine:
    """
    Professional execution engine
    Uses limit orders, TWAP, and slippage control
    """

    def __init__(self, client, config: Dict):
        self.client = client
        self.max_slippage_pct = config.get('max_slippage_pct', 0.02)  # 0.02%
        self.limit_order_timeout = config.get('limit_order_timeout_sec', 10)
        self.retry_attempts = config.get('retry_attempts', 3)
        self.twap_threshold_usdt = config.get('twap_threshold_usdt', 5000)
        self.twap_duration_sec = config.get('twap_duration_sec', 300)

        logger.info("Smart Execution Engine initialized")

    def execute_arbitrage(self, symbol: str, quantity: float,
                         spot_orderbook: Dict, futures_orderbook: Dict) -> Optional[Dict]:
        """
        Execute spot + futures arbitrage with smart execution

        Returns:
            Execution result or None if failed
        """
        # Calculate expected slippage
        spot_slippage = self._estimate_slippage(spot_orderbook['asks'], quantity)
        futures_slippage = self._estimate_slippage(futures_orderbook['bids'], quantity)
        total_slippage = spot_slippage + futures_slippage

        logger.info(f"Expected slippage: spot={spot_slippage:.3f}%, futures={futures_slippage:.3f}%")

        if total_slippage > self.max_slippage_pct:
            logger.warning(f"Slippage too high: {total_slippage:.3f}% > {self.max_slippage_pct}%")
            return None

        # Execute with limit orders
        try:
            spot_price = float(spot_orderbook['asks'][0][0])
            futures_price = float(futures_orderbook['bids'][0][0])

            # Place aggressive limit orders
            spot_order = self._place_aggressive_limit_buy(symbol, quantity, spot_price)
            if not spot_order:
                return None

            futures_order = self._place_aggressive_limit_sell(symbol, quantity, futures_price)
            if not futures_order:
                # Rollback spot
                self._cancel_order(symbol, spot_order['orderId'], 'spot')
                return None

            return {
                'spot_order': spot_order,
                'futures_order': futures_order,
                'actual_slippage': self._calculate_actual_slippage(spot_order, futures_order)
            }

        except Exception as e:
            logger.error(f"Execution error: {e}")
            return None

    def _place_aggressive_limit_buy(self, symbol: str, quantity: float, market_price: float) -> Optional[Dict]:
        """Place limit buy slightly above market"""
        # Add 1 tick above best ask for quick fill
        limit_price = market_price * 1.0001

        for attempt in range(self.retry_attempts):
            try:
                order = self.client.client.create_order(
                    symbol=symbol,
                    side=SIDE_BUY,
                    type=ORDER_TYPE_LIMIT,
                    quantity=quantity,
                    price=f"{limit_price:.8f}",
                    timeInForce=TIME_IN_FORCE_GTC
                )

                # Wait for fill
                if self._wait_for_fill(symbol, order['orderId'], 'spot'):
                    return order

            except Exception as e:
                logger.error(f"Limit buy attempt {attempt+1} failed: {e}")
                time.sleep(1)

        return None

    def _place_aggressive_limit_sell(self, symbol: str, quantity: float, market_price: float) -> Optional[Dict]:
        """Place limit sell on futures slightly below market"""
        limit_price = market_price * 0.9999

        for attempt in range(self.retry_attempts):
            try:
                order = self.client.client.futures_create_order(
                    symbol=symbol,
                    side=SIDE_SELL,
                    type=FUTURE_ORDER_TYPE_LIMIT,
                    quantity=quantity,
                    price=f"{limit_price:.8f}",
                    timeInForce=TIME_IN_FORCE_GTC
                )

                if self._wait_for_fill(symbol, order['orderId'], 'futures'):
                    return order

            except Exception as e:
                logger.error(f"Limit sell attempt {attempt+1} failed: {e}")
                time.sleep(1)

        return None

    def _wait_for_fill(self, symbol: str, order_id: int, market_type: str) -> bool:
        """Wait for order to fill"""
        start_time = time.time()

        while time.time() - start_time < self.limit_order_timeout:
            try:
                if market_type == 'spot':
                    order = self.client.client.get_order(symbol=symbol, orderId=order_id)
                else:
                    order = self.client.client.futures_get_order(symbol=symbol, orderId=order_id)

                if order['status'] == 'FILLED':
                    logger.info(f"{market_type} order filled: {order_id}")
                    return True

            except Exception as e:
                logger.error(f"Error checking order status: {e}")

            time.sleep(0.5)

        logger.warning(f"{market_type} order timeout: {order_id}")
        self._cancel_order(symbol, order_id, market_type)
        return False

    def _cancel_order(self, symbol: str, order_id: int, market_type: str):
        """Cancel order"""
        try:
            if market_type == 'spot':
                self.client.client.cancel_order(symbol=symbol, orderId=order_id)
            else:
                self.client.client.futures_cancel_order(symbol=symbol, orderId=order_id)
            logger.info(f"Cancelled {market_type} order: {order_id}")
        except Exception as e:
            logger.error(f"Error cancelling order: {e}")

    def _estimate_slippage(self, orderbook_side: list, quantity: float) -> float:
        """Estimate slippage percentage"""
        if not orderbook_side:
            return 999.0

        best_price = float(orderbook_side[0][0])
        cumulative_qty = 0
        weighted_price = 0

        for price, size in orderbook_side:
            price = float(price)
            size = float(size)

            if cumulative_qty + size >= quantity:
                remaining = quantity - cumulative_qty
                weighted_price += price * remaining
                cumulative_qty = quantity
                break
            else:
                weighted_price += price * size
                cumulative_qty += size

        if cumulative_qty == 0:
            return 999.0

        avg_price = weighted_price / cumulative_qty
        slippage_pct = ((avg_price - best_price) / best_price) * 100
        return abs(slippage_pct)

    def _calculate_actual_slippage(self, spot_order: Dict, futures_order: Dict) -> float:
        """Calculate actual slippage from executed orders"""
        spot_avg_price = float(spot_order.get('avgPrice', 0))
        futures_avg_price = float(futures_order.get('avgPrice', 0))

        # This would need more logic based on actual order data
        return 0.0
