#!/usr/bin/env python3
"""
Binance Funding Rate Arbitrage Bot

Автоматический бот для арбитража funding rate между Spot и Futures на Binance
"""

import os
import sys
import json
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from dotenv import load_dotenv

# Import custom modules
from modules.binance_client import BinanceClientWrapper
from modules.profit_calculator import ProfitCalculator
from modules.risk_manager import RiskManager
from modules.logger_setup import setup_logger, TradeLogger
from modules.notifier import Notifier

from colorama import Fore, Style
from tabulate import tabulate

# Load environment variables
load_dotenv()

class FundingArbitrageBot:
    """Main bot class for funding rate arbitrage strategy"""

    def __init__(self, config_file: str = 'config.json'):
        """
        Initialize the arbitrage bot

        Args:
            config_file: Path to configuration file
        """
        print(f"{Fore.CYAN}{'='*70}")
        print(f"BINANCE FUNDING RATE ARBITRAGE BOT")
        print(f"{'='*70}{Style.RESET_ALL}\n")

        # Load configuration
        with open(config_file, 'r') as f:
            self.config = json.load(f)

        # Setup logger
        log_config = self.config.get('logging', {})
        self.logger = setup_logger(
            level=log_config.get('level', 'INFO'),
            log_to_file=log_config.get('save_to_file', True)
        )

        # Initialize trade logger
        self.trade_logger = TradeLogger()

        # Get API credentials
        api_key = os.getenv('BINANCE_API_KEY')
        api_secret = os.getenv('BINANCE_API_SECRET')
        use_testnet = os.getenv('USE_TESTNET', 'False').lower() == 'true'

        if not api_key or not api_secret:
            self.logger.error("API credentials not found in .env file")
            sys.exit(1)

        # Initialize Binance client
        self.client = BinanceClientWrapper(api_key, api_secret, use_testnet)

        # Initialize modules
        self.profit_calc = ProfitCalculator(self.config['fees'])
        self.risk_manager = RiskManager(self.config['risk_management'])
        self.notifier = Notifier(self.config['notifications'])

        # Strategy parameters
        self.strategy = self.config['strategy']
        self.min_funding_rate = self.strategy['min_funding_rate'] / 100
        self.max_funding_rate = self.strategy['max_funding_rate'] / 100
        self.check_interval = self.strategy['check_interval_seconds']
        self.min_profit_threshold = self.strategy['min_profit_threshold_percent']

        # Bot state
        self.running = False
        self.start_time = None
        self.opportunities_found = 0

        self.logger.info("Bot initialized successfully")

    def scan_funding_rates(self) -> List[Dict]:
        """
        Scan all funding rates and find arbitrage opportunities

        Returns:
            List of profitable opportunities
        """
        self.logger.info("Scanning funding rates...")

        # Get all funding rates
        premium_index = self.client.get_premium_index()

        if not premium_index:
            self.logger.warning("Failed to get funding rates")
            return []

        opportunities = []

        for item in premium_index:
            symbol = item.get('symbol')
            funding_rate = float(item.get('lastFundingRate', 0))
            funding_rate_pct = abs(funding_rate)

            # Filter by funding rate threshold
            if not (self.min_funding_rate <= funding_rate_pct <= self.max_funding_rate):
                continue

            # Get spot price
            spot_symbol = symbol  # Futures symbols match spot symbols
            spot_price = self.client.get_spot_price(spot_symbol)
            futures_price = self.client.get_futures_price(symbol)

            if not spot_price or not futures_price:
                continue

            # Get 24h volume for liquidity check
            _, quote_volume = self.client.get_24h_volume(spot_symbol)

            # Calculate position size
            spot_balance = self.client.get_spot_balance()
            futures_balance = self.client.get_futures_balance()

            available_balance = min(spot_balance, futures_balance)
            base_position_size = self.risk_manager.calculate_position_size(available_balance)

            # Adjust position size for risk
            position_size = self.risk_manager.adjust_position_for_risk(
                base_position_size,
                spot_balance,
                futures_balance,
                quote_volume
            )

            if position_size < 10:  # Minimum $10 position
                continue

            # Check profitability
            is_profitable, profit_details = self.profit_calc.is_profitable(
                funding_rate,
                position_size,
                spot_price,
                futures_price,
                self.min_profit_threshold
            )

            if is_profitable:
                opportunity = {
                    'symbol': symbol,
                    'funding_rate': funding_rate,
                    'spot_price': spot_price,
                    'futures_price': futures_price,
                    'position_size': position_size,
                    'quote_volume_24h': quote_volume,
                    'profit_details': profit_details
                }
                opportunities.append(opportunity)

        # Sort by daily ROI
        opportunities.sort(
            key=lambda x: x['profit_details']['daily_roi_percent'],
            reverse=True
        )

        self.logger.info(f"Found {len(opportunities)} profitable opportunities")

        return opportunities

    def display_opportunities(self, opportunities: List[Dict]):
        """
        Display opportunities in table format

        Args:
            opportunities: List of opportunities
        """
        if not opportunities:
            print(f"{Fore.YELLOW}No profitable opportunities found{Style.RESET_ALL}\n")
            return

        table_data = []
        for opp in opportunities[:10]:  # Show top 10
            table_data.append([
                opp['symbol'],
                f"{opp['funding_rate']*100:+.4f}%",
                f"${opp['position_size']:.2f}",
                f"${opp['profit_details']['daily_profit']:.2f}",
                f"{opp['profit_details']['daily_roi_percent']:.2f}%",
                f"{opp['profit_details']['estimated_apy']:.0f}%"
            ])

        headers = ['Symbol', 'Funding Rate', 'Position', 'Daily Profit', 'Daily ROI', 'Est. APY']

        print(f"\n{Fore.GREEN}TOP ARBITRAGE OPPORTUNITIES:{Style.RESET_ALL}")
        print(tabulate(table_data, headers=headers, tablefmt='grid'))
        print()

    def open_arbitrage_position(self, opportunity: Dict) -> bool:
        """
        Open an arbitrage position (spot + futures)

        Args:
            opportunity: Opportunity dictionary

        Returns:
            True if position opened successfully
        """
        symbol = opportunity['symbol']
        position_size = opportunity['position_size']
        spot_price = opportunity['spot_price']
        futures_price = opportunity['futures_price']
        funding_rate = opportunity['funding_rate']

        self.logger.info(f"Opening arbitrage position for {symbol}")

        # Get current balances and positions
        spot_balance = self.client.get_spot_balance()
        futures_balance = self.client.get_futures_balance()
        current_positions = len(self.trade_logger.get_open_positions())

        # Validate trade
        is_valid, checks = self.risk_manager.validate_trade(
            spot_balance,
            futures_balance,
            position_size,
            0,  # volume (we already checked this)
            opportunity['quote_volume_24h'],
            current_positions
        )

        if not is_valid:
            self.logger.warning(f"Trade validation failed for {symbol}")
            for check_name, result in checks.items():
                if not result['passed']:
                    self.logger.warning(f"  - {check_name}: {result['message']}")
            return False

        try:
            # Determine direction based on funding rate
            # Positive funding: long pays short -> we go SHORT futures + BUY spot
            # Negative funding: short pays long -> we go LONG futures + SELL spot (requires margin)

            quantity = position_size / spot_price

            if funding_rate > 0:
                # Buy spot
                spot_order = self.client.buy_spot(symbol, quantity)
                if not spot_order:
                    self.logger.error(f"Failed to buy spot for {symbol}")
                    return False

                # Short futures
                futures_order = self.client.open_futures_short(symbol, quantity)
                if not futures_order:
                    self.logger.error(f"Failed to short futures for {symbol}")
                    # TODO: Close spot position if futures fails
                    return False

                position_type = "SHORT_FUTURES_LONG_SPOT"

            else:
                # For negative funding, we'd need to short spot (requires margin)
                # For simplicity, we'll skip this for now
                self.logger.warning(f"Negative funding arbitrage not implemented yet for {symbol}")
                return False

            # Log position
            position_data = {
                'symbol': symbol,
                'position_type': position_type,
                'position_size': position_size,
                'quantity': quantity,
                'spot_entry': spot_price,
                'futures_entry': futures_price,
                'funding_rate': funding_rate,
                'expected_daily_profit': opportunity['profit_details']['daily_profit']
            }

            self.trade_logger.log_position_open(position_data)

            # Notify
            self.notifier.notify_position_opened(
                symbol,
                position_size,
                spot_price,
                futures_price
            )

            self.logger.info(f"Position opened successfully for {symbol}")

            return True

        except Exception as e:
            self.logger.error(f"Error opening position for {symbol}: {e}")
            return False

    def monitor_positions(self):
        """Monitor and manage open positions"""
        open_positions = self.trade_logger.get_open_positions()

        if not open_positions:
            return

        self.logger.info(f"Monitoring {len(open_positions)} open positions")

        for position in open_positions:
            symbol = position['symbol']

            # Get current funding rate
            premium = self.client.get_premium_index(symbol)
            if not premium:
                continue

            current_funding = float(premium.get('lastFundingRate', 0))

            # Check if funding rate is still favorable
            # If funding rate drops below threshold, consider closing
            if abs(current_funding) < self.min_funding_rate:
                self.logger.info(f"Funding rate for {symbol} dropped below threshold, closing position")
                self.close_position(position)

    def close_position(self, position: Dict) -> bool:
        """
        Close an arbitrage position

        Args:
            position: Position data

        Returns:
            True if closed successfully
        """
        symbol = position['symbol']
        quantity = position['quantity']

        self.logger.info(f"Closing position for {symbol}")

        try:
            # Get current prices
            spot_price = self.client.get_spot_price(symbol)
            futures_price = self.client.get_futures_price(symbol)

            if not spot_price or not futures_price:
                self.logger.error(f"Failed to get prices for {symbol}")
                return False

            # Close based on position type
            if position['position_type'] == "SHORT_FUTURES_LONG_SPOT":
                # Sell spot
                spot_order = self.client.sell_spot(symbol, quantity)
                if not spot_order:
                    self.logger.error(f"Failed to sell spot for {symbol}")
                    return False

                # Close short futures
                futures_order = self.client.close_futures_short(symbol, quantity)
                if not futures_order:
                    self.logger.error(f"Failed to close futures for {symbol}")
                    return False

            # Calculate P&L
            opened_at = datetime.fromisoformat(position['opened_at'])
            duration = datetime.now() - opened_at
            duration_hours = duration.total_seconds() / 3600

            funding_periods = int(duration_hours / 8)

            profit = self.profit_calc.calculate_arbitrage_profit(
                position['funding_rate'],
                position['position_size'],
                position['spot_entry'],
                position['futures_entry'],
                spot_price,
                futures_price,
                funding_periods
            )

            # Log closure
            close_data = {
                'spot_exit': spot_price,
                'futures_exit': futures_price,
                'realized_pnl': profit['net_profit'],
                'roi_percent': profit['roi_percent'],
                'duration_hours': duration_hours
            }

            self.trade_logger.log_position_close(symbol, close_data)

            # Notify
            self.notifier.notify_position_closed(
                symbol,
                profit['net_profit'],
                profit['roi_percent'],
                duration_hours
            )

            self.logger.info(f"Position closed for {symbol}, P&L: ${profit['net_profit']:+.2f}")

            return True

        except Exception as e:
            self.logger.error(f"Error closing position for {symbol}: {e}")
            return False

    def run(self):
        """Main bot loop"""
        self.running = True
        self.start_time = datetime.now()

        self.logger.info("Bot started")
        print(f"{Fore.GREEN}Bot is running. Press Ctrl+C to stop.{Style.RESET_ALL}\n")

        try:
            while self.running:
                # Scan for opportunities
                opportunities = self.scan_funding_rates()

                # Display opportunities
                self.display_opportunities(opportunities)

                # Open positions for best opportunities
                if opportunities:
                    # Get number of open positions
                    open_positions = len(self.trade_logger.get_open_positions())

                    # Open positions if we have room
                    for opp in opportunities:
                        if open_positions >= self.risk_manager.max_open_positions:
                            break

                        # Notify about opportunity
                        self.notifier.notify_opportunity(
                            opp['symbol'],
                            opp['funding_rate'],
                            opp['profit_details']['daily_profit'],
                            opp['profit_details']['daily_roi_percent']
                        )

                        # Attempt to open position
                        if self.open_arbitrage_position(opp):
                            open_positions += 1
                            self.opportunities_found += 1

                # Monitor existing positions
                self.monitor_positions()

                # Sleep before next scan
                self.logger.debug(f"Sleeping for {self.check_interval} seconds")
                time.sleep(self.check_interval)

        except KeyboardInterrupt:
            self.logger.info("Bot stopped by user")
            print(f"\n{Fore.YELLOW}Stopping bot...{Style.RESET_ALL}\n")

        finally:
            self.shutdown()

    def shutdown(self):
        """Cleanup and shutdown"""
        self.running = False

        # Generate final report
        print(f"\n{Fore.CYAN}Generating final report...{Style.RESET_ALL}\n")
        self.trade_logger.print_report()

        uptime = (datetime.now() - self.start_time).total_seconds() / 3600 if self.start_time else 0

        print(f"{Fore.CYAN}Bot Statistics:{Style.RESET_ALL}")
        print(f"  Uptime: {uptime:.2f} hours")
        print(f"  Opportunities Found: {self.opportunities_found}")
        print(f"  Open Positions: {len(self.trade_logger.get_open_positions())}")

        self.logger.info("Bot shutdown complete")

def main():
    """Entry point"""
    try:
        bot = FundingArbitrageBot()
        bot.run()
    except Exception as e:
        print(f"{Fore.RED}Fatal error: {e}{Style.RESET_ALL}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    main()
