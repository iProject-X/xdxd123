#!/usr/bin/env python3
"""
Скрипт для проверки текущих арбитражных возможностей БЕЗ торговли
Использует только публичный API (не требует API ключей)
"""

import requests
from datetime import datetime
from tabulate import tabulate
from colorama import Fore, Style, init
import json

# Initialize colorama
init(autoreset=True)

class OpportunityChecker:
    def __init__(self):
        with open('config.json', 'r') as f:
            self.config = json.load(f)

        self.min_funding_rate = self.config['strategy']['min_funding_rate'] / 100
        self.max_funding_rate = self.config['strategy']['max_funding_rate'] / 100
        self.fees = self.config['fees']

    def get_funding_rates(self):
        """Get current funding rates from Binance"""
        url = "https://fapi.binance.com/fapi/v1/premiumIndex"
        try:
            response = requests.get(url, timeout=10)
            response.raise_for_status()
            return response.json()
        except Exception as e:
            print(f"{Fore.RED}Error getting funding rates: {e}{Style.RESET_ALL}")
            return []

    def calculate_profit(self, funding_rate, position_size=1000):
        """Calculate estimated profit"""
        # Funding profit (3 periods per day)
        funding_profit = abs(funding_rate) * position_size * 3

        # Fees
        spot_fee = (self.fees['spot_taker_fee'] / 100) * position_size * 2  # entry + exit
        futures_fee = (self.fees['futures_taker_fee'] / 100) * position_size * 2

        total_fees = spot_fee + futures_fee
        net_profit = funding_profit - total_fees

        daily_roi = (net_profit / position_size) * 100
        apy = daily_roi * 365

        return {
            'daily_profit': net_profit,
            'daily_roi': daily_roi,
            'apy': apy,
            'total_fees': total_fees
        }

    def scan_opportunities(self):
        """Scan and display opportunities"""
        print(f"{Fore.CYAN}{'='*80}")
        print(f"BINANCE FUNDING RATE ARBITRAGE OPPORTUNITIES")
        print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"{'='*80}{Style.RESET_ALL}\n")

        funding_rates = self.get_funding_rates()

        if not funding_rates:
            print(f"{Fore.RED}Failed to get funding rates{Style.RESET_ALL}")
            return

        opportunities = []

        for item in funding_rates:
            symbol = item.get('symbol')
            funding_rate = float(item.get('lastFundingRate', 0))
            funding_rate_pct = abs(funding_rate)

            # Filter by threshold
            if not (self.min_funding_rate <= funding_rate_pct <= self.max_funding_rate):
                continue

            # Calculate profit for $1000 position
            profit = self.calculate_profit(funding_rate, 1000)

            # Only show profitable opportunities
            if profit['daily_profit'] > 0:
                next_funding_time = int(item.get('nextFundingTime', 0))
                if next_funding_time:
                    next_funding_dt = datetime.fromtimestamp(next_funding_time / 1000)
                    next_funding_str = next_funding_dt.strftime('%H:%M:%S')
                else:
                    next_funding_str = 'N/A'

                opportunities.append({
                    'symbol': symbol,
                    'funding_rate': funding_rate * 100,
                    'daily_profit': profit['daily_profit'],
                    'daily_roi': profit['daily_roi'],
                    'apy': profit['apy'],
                    'next_funding': next_funding_str,
                    'breakeven_hours': (profit['total_fees'] / (abs(funding_rate) * 1000)) * 8
                })

        # Sort by daily ROI
        opportunities.sort(key=lambda x: x['daily_roi'], reverse=True)

        if not opportunities:
            print(f"{Fore.YELLOW}No profitable opportunities found at the moment{Style.RESET_ALL}")
            return

        # Display top 20 opportunities
        print(f"{Fore.GREEN}TOP 20 PROFITABLE OPPORTUNITIES:{Style.RESET_ALL}\n")

        table_data = []
        for i, opp in enumerate(opportunities[:20], 1):
            color = Fore.GREEN if opp['funding_rate'] > 0 else Fore.RED

            table_data.append([
                i,
                opp['symbol'],
                f"{opp['funding_rate']:+.4f}%",
                f"${opp['daily_profit']:.2f}",
                f"{opp['daily_roi']:.3f}%",
                f"{opp['apy']:.1f}%",
                f"{opp['breakeven_hours']:.1f}h",
                opp['next_funding']
            ])

        headers = ['#', 'Symbol', 'Funding Rate', 'Daily Profit', 'Daily ROI', 'Est. APY', 'Breakeven', 'Next Funding']
        print(tabulate(table_data, headers=headers, tablefmt='grid'))

        # Summary
        print(f"\n{Fore.CYAN}SUMMARY:{Style.RESET_ALL}")
        print(f"Total opportunities found: {len(opportunities)}")
        print(f"Best daily ROI: {opportunities[0]['daily_roi']:.3f}%")
        print(f"Best estimated APY: {opportunities[0]['apy']:.1f}%")
        print(f"\nNote: Calculations based on $1000 position size")
        print(f"Actual profit may vary based on position size and market conditions")
        print(f"\n{Fore.YELLOW}This is a READ-ONLY check. No trades are being placed.{Style.RESET_ALL}\n")

def main():
    try:
        checker = OpportunityChecker()
        checker.scan_opportunities()
    except KeyboardInterrupt:
        print(f"\n{Fore.YELLOW}Stopped by user{Style.RESET_ALL}")
    except Exception as e:
        print(f"{Fore.RED}Error: {e}{Style.RESET_ALL}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()
