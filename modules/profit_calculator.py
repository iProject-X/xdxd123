import logging
from typing import Dict, Tuple

logger = logging.getLogger(__name__)

class ProfitCalculator:
    """
    Calculate profit for funding rate arbitrage strategy
    """

    def __init__(self, fees: Dict[str, float]):
        """
        Initialize profit calculator with fee structure

        Args:
            fees: Dictionary with fee percentages
                - spot_maker_fee: Spot maker fee %
                - spot_taker_fee: Spot taker fee %
                - futures_maker_fee: Futures maker fee %
                - futures_taker_fee: Futures taker fee %
        """
        self.spot_maker_fee = fees.get('spot_maker_fee', 0.1) / 100
        self.spot_taker_fee = fees.get('spot_taker_fee', 0.1) / 100
        self.futures_maker_fee = fees.get('futures_maker_fee', 0.02) / 100
        self.futures_taker_fee = fees.get('futures_taker_fee', 0.04) / 100

        logger.info(f"Profit calculator initialized with fees: "
                   f"Spot {self.spot_taker_fee*100:.3f}%, "
                   f"Futures {self.futures_taker_fee*100:.3f}%")

    def calculate_entry_cost(self, position_size: float, spot_price: float,
                            futures_price: float) -> Dict[str, float]:
        """
        Calculate costs for entering arbitrage position

        Args:
            position_size: Position size in USDT
            spot_price: Current spot price
            futures_price: Current futures price

        Returns:
            Dictionary with cost breakdown
        """
        # Calculate quantities
        spot_quantity = position_size / spot_price
        futures_quantity = spot_quantity

        # Calculate fees
        spot_fee = position_size * self.spot_taker_fee
        futures_fee = position_size * self.futures_taker_fee

        total_entry_cost = spot_fee + futures_fee
        total_invested = position_size + total_entry_cost

        return {
            'spot_quantity': spot_quantity,
            'futures_quantity': futures_quantity,
            'spot_fee': spot_fee,
            'futures_fee': futures_fee,
            'total_entry_cost': total_entry_cost,
            'total_invested': total_invested
        }

    def calculate_exit_cost(self, position_size: float, spot_price: float,
                           futures_price: float) -> Dict[str, float]:
        """
        Calculate costs for exiting arbitrage position

        Args:
            position_size: Position size in USDT
            spot_price: Exit spot price
            futures_price: Exit futures price

        Returns:
            Dictionary with cost breakdown
        """
        # Calculate fees for closing positions
        spot_fee = position_size * self.spot_taker_fee
        futures_fee = position_size * self.futures_taker_fee

        total_exit_cost = spot_fee + futures_fee

        return {
            'spot_fee': spot_fee,
            'futures_fee': futures_fee,
            'total_exit_cost': total_exit_cost
        }

    def calculate_funding_profit(self, funding_rate: float, position_size: float,
                                 funding_periods: int = 1) -> float:
        """
        Calculate profit from funding rate payments

        Args:
            funding_rate: Funding rate (e.g., 0.001 for 0.1%)
            position_size: Position size in USDT
            funding_periods: Number of funding periods (happens every 8 hours)

        Returns:
            Total funding profit (positive if profitable)
        """
        # Funding rate is charged/received based on position
        # Positive funding: longs pay shorts (we profit if we're short)
        # Negative funding: shorts pay longs (we profit if we're long)
        funding_profit = abs(funding_rate) * position_size * funding_periods

        return funding_profit

    def calculate_arbitrage_profit(self, funding_rate: float, position_size: float,
                                   spot_entry: float, futures_entry: float,
                                   spot_exit: float, futures_exit: float,
                                   funding_periods: int = 1) -> Dict[str, float]:
        """
        Calculate total profit from a complete arbitrage cycle

        Args:
            funding_rate: Current funding rate
            position_size: Position size in USDT
            spot_entry: Spot entry price
            futures_entry: Futures entry price
            spot_exit: Spot exit price
            futures_exit: Futures exit price
            funding_periods: Number of 8-hour funding periods held

        Returns:
            Dictionary with profit breakdown
        """
        # Entry costs
        entry = self.calculate_entry_cost(position_size, spot_entry, futures_entry)

        # Exit costs
        exit_calc = self.calculate_exit_cost(position_size, spot_exit, futures_exit)

        # Funding profit
        funding_profit = self.calculate_funding_profit(
            funding_rate, position_size, funding_periods
        )

        # Price difference profit/loss
        # If we bought spot and shorted futures:
        # - Profit on spot if price goes up
        # - Profit on futures if price goes down
        # - Ideally prices stay similar (delta neutral)

        quantity = entry['spot_quantity']
        spot_pnl = (spot_exit - spot_entry) * quantity
        futures_pnl = (futures_entry - futures_exit) * quantity

        # Total P&L
        total_fees = entry['total_entry_cost'] + exit_calc['total_exit_cost']
        net_profit = funding_profit + spot_pnl + futures_pnl - total_fees

        # ROI calculation
        roi = (net_profit / entry['total_invested']) * 100 if entry['total_invested'] > 0 else 0

        return {
            'funding_profit': funding_profit,
            'spot_pnl': spot_pnl,
            'futures_pnl': futures_pnl,
            'total_fees': total_fees,
            'net_profit': net_profit,
            'roi_percent': roi,
            'total_invested': entry['total_invested']
        }

    def calculate_breakeven_periods(self, funding_rate: float, position_size: float,
                                   spot_price: float, futures_price: float) -> Tuple[int, float]:
        """
        Calculate how many funding periods needed to break even on fees

        Args:
            funding_rate: Current funding rate
            position_size: Position size in USDT
            spot_price: Current spot price
            futures_price: Current futures price

        Returns:
            Tuple of (periods_needed, hours_needed)
        """
        # Calculate total costs
        entry = self.calculate_entry_cost(position_size, spot_price, futures_price)
        exit_calc = self.calculate_exit_cost(position_size, spot_price, futures_price)

        total_fees = entry['total_entry_cost'] + exit_calc['total_exit_cost']

        # Calculate funding per period
        funding_per_period = abs(funding_rate) * position_size

        if funding_per_period == 0:
            return float('inf'), float('inf')

        # Periods needed to break even
        periods_needed = total_fees / funding_per_period
        hours_needed = periods_needed * 8  # Each funding period is 8 hours

        return periods_needed, hours_needed

    def estimate_daily_profit(self, funding_rate: float, position_size: float,
                             spot_price: float, futures_price: float) -> Dict[str, float]:
        """
        Estimate profit for holding position for 24 hours (3 funding periods)

        Args:
            funding_rate: Current funding rate
            position_size: Position size in USDT
            spot_price: Current spot price
            futures_price: Current futures price

        Returns:
            Dictionary with daily profit estimation
        """
        # Assume prices remain stable (delta neutral)
        profit = self.calculate_arbitrage_profit(
            funding_rate=funding_rate,
            position_size=position_size,
            spot_entry=spot_price,
            futures_entry=futures_price,
            spot_exit=spot_price,
            futures_exit=futures_price,
            funding_periods=3  # 24 hours = 3 periods
        )

        # Calculate APY (Annual Percentage Yield)
        if profit['total_invested'] > 0:
            daily_roi = (profit['net_profit'] / profit['total_invested'])
            apy = daily_roi * 365 * 100  # Annualized
        else:
            apy = 0

        return {
            'daily_profit': profit['net_profit'],
            'daily_roi_percent': profit['roi_percent'],
            'estimated_apy': apy,
            'total_fees': profit['total_fees'],
            'funding_income': profit['funding_profit']
        }

    def is_profitable(self, funding_rate: float, position_size: float,
                     spot_price: float, futures_price: float,
                     min_profit_threshold: float = 0.05) -> Tuple[bool, Dict]:
        """
        Check if arbitrage opportunity is profitable

        Args:
            funding_rate: Current funding rate
            position_size: Position size in USDT
            spot_price: Current spot price
            futures_price: Current futures price
            min_profit_threshold: Minimum profit threshold in %

        Returns:
            Tuple of (is_profitable, profit_details)
        """
        daily_profit = self.estimate_daily_profit(
            funding_rate, position_size, spot_price, futures_price
        )

        breakeven = self.calculate_breakeven_periods(
            funding_rate, position_size, spot_price, futures_price
        )

        is_prof = daily_profit['daily_roi_percent'] >= min_profit_threshold

        details = {
            **daily_profit,
            'breakeven_periods': breakeven[0],
            'breakeven_hours': breakeven[1],
            'is_profitable': is_prof,
            'meets_threshold': is_prof
        }

        return is_prof, details
