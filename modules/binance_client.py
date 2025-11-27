import os
from binance.client import Client
from binance.enums import *
from binance.exceptions import BinanceAPIException
import logging
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

class BinanceClientWrapper:
    """
    Wrapper for Binance API to handle both Spot and Futures trading
    """

    def __init__(self, api_key: str, api_secret: str, testnet: bool = False):
        """
        Initialize Binance client for Spot and Futures

        Args:
            api_key: Binance API key
            api_secret: Binance API secret
            testnet: Use testnet if True
        """
        self.api_key = api_key
        self.api_secret = api_secret
        self.testnet = testnet

        # Initialize clients
        if testnet:
            self.client = Client(api_key, api_secret, testnet=True)
            self.client.API_URL = 'https://testnet.binance.vision/api'
            logger.info("Using Binance TESTNET")
        else:
            self.client = Client(api_key, api_secret)
            logger.info("Using Binance MAINNET")

    # ==================== FUNDING RATE METHODS ====================

    def get_funding_rates(self) -> List[Dict]:
        """
        Get current funding rates for all perpetual futures

        Returns:
            List of funding rate data for all symbols
        """
        try:
            return self.client.futures_funding_rate()
        except BinanceAPIException as e:
            logger.error(f"Error getting funding rates: {e}")
            return []

    def get_premium_index(self, symbol: Optional[str] = None) -> Dict:
        """
        Get premium index and funding rate for symbol(s)

        Args:
            symbol: Trading pair symbol (e.g., 'BTCUSDT'). If None, returns all.

        Returns:
            Premium index data including funding rate
        """
        try:
            if symbol:
                return self.client.futures_mark_price(symbol=symbol)
            else:
                return self.client.futures_mark_price()
        except BinanceAPIException as e:
            logger.error(f"Error getting premium index: {e}")
            return {}

    # ==================== PRICE METHODS ====================

    def get_spot_price(self, symbol: str) -> Optional[float]:
        """
        Get current spot price for a symbol

        Args:
            symbol: Trading pair symbol (e.g., 'BTCUSDT')

        Returns:
            Current spot price or None if error
        """
        try:
            ticker = self.client.get_symbol_ticker(symbol=symbol)
            return float(ticker['price'])
        except BinanceAPIException as e:
            logger.error(f"Error getting spot price for {symbol}: {e}")
            return None

    def get_futures_price(self, symbol: str) -> Optional[float]:
        """
        Get current futures price for a symbol

        Args:
            symbol: Trading pair symbol (e.g., 'BTCUSDT')

        Returns:
            Current futures price or None if error
        """
        try:
            ticker = self.client.futures_symbol_ticker(symbol=symbol)
            return float(ticker['price'])
        except BinanceAPIException as e:
            logger.error(f"Error getting futures price for {symbol}: {e}")
            return None

    # ==================== BALANCE METHODS ====================

    def get_spot_balance(self, asset: str = 'USDT') -> float:
        """
        Get spot wallet balance for an asset

        Args:
            asset: Asset symbol (e.g., 'USDT', 'BTC')

        Returns:
            Available balance
        """
        try:
            account = self.client.get_account()
            for balance in account['balances']:
                if balance['asset'] == asset:
                    return float(balance['free'])
            return 0.0
        except BinanceAPIException as e:
            logger.error(f"Error getting spot balance: {e}")
            return 0.0

    def get_futures_balance(self, asset: str = 'USDT') -> float:
        """
        Get futures wallet balance for an asset

        Args:
            asset: Asset symbol (e.g., 'USDT')

        Returns:
            Available balance
        """
        try:
            account = self.client.futures_account_balance()
            for balance in account:
                if balance['asset'] == asset:
                    return float(balance['availableBalance'])
            return 0.0
        except BinanceAPIException as e:
            logger.error(f"Error getting futures balance: {e}")
            return 0.0

    # ==================== SPOT TRADING METHODS ====================

    def place_spot_order(self, symbol: str, side: str, quantity: float,
                         order_type: str = ORDER_TYPE_MARKET) -> Optional[Dict]:
        """
        Place a spot order

        Args:
            symbol: Trading pair (e.g., 'BTCUSDT')
            side: 'BUY' or 'SELL'
            quantity: Order quantity
            order_type: Order type (MARKET, LIMIT, etc.)

        Returns:
            Order response or None if error
        """
        try:
            if order_type == ORDER_TYPE_MARKET:
                order = self.client.order_market(
                    symbol=symbol,
                    side=side,
                    quantity=quantity
                )
            else:
                logger.error(f"Order type {order_type} not implemented")
                return None

            logger.info(f"Spot order placed: {side} {quantity} {symbol}")
            return order
        except BinanceAPIException as e:
            logger.error(f"Error placing spot order: {e}")
            return None

    def buy_spot(self, symbol: str, quantity: float) -> Optional[Dict]:
        """
        Buy on spot market

        Args:
            symbol: Trading pair
            quantity: Quantity to buy

        Returns:
            Order response
        """
        return self.place_spot_order(symbol, SIDE_BUY, quantity)

    def sell_spot(self, symbol: str, quantity: float) -> Optional[Dict]:
        """
        Sell on spot market

        Args:
            symbol: Trading pair
            quantity: Quantity to sell

        Returns:
            Order response
        """
        return self.place_spot_order(symbol, SIDE_SELL, quantity)

    # ==================== FUTURES TRADING METHODS ====================

    def place_futures_order(self, symbol: str, side: str, quantity: float,
                            order_type: str = FUTURE_ORDER_TYPE_MARKET,
                            position_side: str = "BOTH") -> Optional[Dict]:
        """
        Place a futures order

        Args:
            symbol: Trading pair
            side: 'BUY' or 'SELL'
            quantity: Order quantity
            order_type: Order type
            position_side: Position side for hedge mode

        Returns:
            Order response or None if error
        """
        try:
            order = self.client.futures_create_order(
                symbol=symbol,
                side=side,
                type=order_type,
                quantity=quantity,
                positionSide=position_side
            )
            logger.info(f"Futures order placed: {side} {quantity} {symbol}")
            return order
        except BinanceAPIException as e:
            logger.error(f"Error placing futures order: {e}")
            return None

    def open_futures_long(self, symbol: str, quantity: float) -> Optional[Dict]:
        """
        Open a long position on futures

        Args:
            symbol: Trading pair
            quantity: Position size

        Returns:
            Order response
        """
        return self.place_futures_order(symbol, SIDE_BUY, quantity)

    def open_futures_short(self, symbol: str, quantity: float) -> Optional[Dict]:
        """
        Open a short position on futures

        Args:
            symbol: Trading pair
            quantity: Position size

        Returns:
            Order response
        """
        return self.place_futures_order(symbol, SIDE_SELL, quantity)

    def close_futures_long(self, symbol: str, quantity: float) -> Optional[Dict]:
        """
        Close a long position on futures

        Args:
            symbol: Trading pair
            quantity: Position size to close

        Returns:
            Order response
        """
        return self.place_futures_order(symbol, SIDE_SELL, quantity)

    def close_futures_short(self, symbol: str, quantity: float) -> Optional[Dict]:
        """
        Close a short position on futures

        Args:
            symbol: Trading pair
            quantity: Position size to close

        Returns:
            Order response
        """
        return self.place_futures_order(symbol, SIDE_BUY, quantity)

    # ==================== POSITION METHODS ====================

    def get_futures_positions(self) -> List[Dict]:
        """
        Get all open futures positions

        Returns:
            List of position data
        """
        try:
            positions = self.client.futures_position_information()
            # Filter only positions with non-zero amount
            open_positions = [p for p in positions if float(p['positionAmt']) != 0]
            return open_positions
        except BinanceAPIException as e:
            logger.error(f"Error getting futures positions: {e}")
            return []

    def get_position(self, symbol: str) -> Optional[Dict]:
        """
        Get position information for a specific symbol

        Args:
            symbol: Trading pair

        Returns:
            Position data or None
        """
        try:
            positions = self.client.futures_position_information(symbol=symbol)
            if positions:
                return positions[0]
            return None
        except BinanceAPIException as e:
            logger.error(f"Error getting position for {symbol}: {e}")
            return None

    # ==================== LEVERAGE METHODS ====================

    def set_leverage(self, symbol: str, leverage: int) -> bool:
        """
        Set leverage for a symbol

        Args:
            symbol: Trading pair
            leverage: Leverage value (1-125)

        Returns:
            True if successful
        """
        try:
            self.client.futures_change_leverage(symbol=symbol, leverage=leverage)
            logger.info(f"Leverage set to {leverage}x for {symbol}")
            return True
        except BinanceAPIException as e:
            logger.error(f"Error setting leverage: {e}")
            return False

    # ==================== MARKET INFO METHODS ====================

    def get_exchange_info(self, symbol: Optional[str] = None) -> Dict:
        """
        Get exchange trading rules and symbol information

        Args:
            symbol: Specific symbol or None for all

        Returns:
            Exchange info
        """
        try:
            if symbol:
                info = self.client.get_symbol_info(symbol)
            else:
                info = self.client.get_exchange_info()
            return info
        except BinanceAPIException as e:
            logger.error(f"Error getting exchange info: {e}")
            return {}

    def get_24h_volume(self, symbol: str) -> Tuple[float, float]:
        """
        Get 24h trading volume for a symbol

        Args:
            symbol: Trading pair

        Returns:
            Tuple of (volume, quote_volume)
        """
        try:
            ticker = self.client.get_ticker(symbol=symbol)
            return float(ticker['volume']), float(ticker['quoteVolume'])
        except BinanceAPIException as e:
            logger.error(f"Error getting 24h volume: {e}")
            return 0.0, 0.0
