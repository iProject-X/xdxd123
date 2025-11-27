import logging
import os
from datetime import datetime
from logging.handlers import RotatingFileHandler
import json
from typing import Dict, List
from colorama import init, Fore, Style

# Initialize colorama for Windows color support
init(autoreset=True)

class ColoredFormatter(logging.Formatter):
    """Custom formatter with colors for console output"""

    COLORS = {
        'DEBUG': Fore.CYAN,
        'INFO': Fore.GREEN,
        'WARNING': Fore.YELLOW,
        'ERROR': Fore.RED,
        'CRITICAL': Fore.RED + Style.BRIGHT
    }

    def format(self, record):
        levelname = record.levelname
        if levelname in self.COLORS:
            record.levelname = f"{self.COLORS[levelname]}{levelname}{Style.RESET_ALL}"
        return super().format(record)

def setup_logger(name: str = 'FundingArbitrage', level: str = 'INFO',
                log_to_file: bool = True, log_dir: str = 'logs') -> logging.Logger:
    """
    Setup logger with console and file handlers

    Args:
        name: Logger name
        level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_to_file: Whether to log to file
        log_dir: Directory for log files

    Returns:
        Configured logger
    """
    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, level.upper()))

    # Remove existing handlers
    logger.handlers = []

    # Console handler with colors
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_format = ColoredFormatter(
        '%(asctime)s - %(levelname)s - %(message)s',
        datefmt='%H:%M:%S'
    )
    console_handler.setFormatter(console_format)
    logger.addHandler(console_handler)

    # File handler
    if log_to_file:
        os.makedirs(log_dir, exist_ok=True)

        # Main log file with rotation
        log_file = os.path.join(log_dir, f'{name.lower()}.log')
        file_handler = RotatingFileHandler(
            log_file,
            maxBytes=10*1024*1024,  # 10MB
            backupCount=5
        )
        file_handler.setLevel(logging.DEBUG)
        file_format = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        file_handler.setFormatter(file_format)
        logger.addHandler(file_handler)

    return logger

class TradeLogger:
    """Logger for tracking trades and generating reports"""

    def __init__(self, log_dir: str = 'data'):
        self.log_dir = log_dir
        os.makedirs(log_dir, exist_ok=True)

        self.trades_file = os.path.join(log_dir, 'trades.json')
        self.positions_file = os.path.join(log_dir, 'positions.json')

        # Initialize files if they don't exist
        for file in [self.trades_file, self.positions_file]:
            if not os.path.exists(file):
                with open(file, 'w') as f:
                    json.dump([], f)

    def log_trade(self, trade_data: Dict):
        """
        Log a trade to file

        Args:
            trade_data: Trade information dictionary
        """
        # Add timestamp
        trade_data['timestamp'] = datetime.now().isoformat()

        # Read existing trades
        with open(self.trades_file, 'r') as f:
            trades = json.load(f)

        # Append new trade
        trades.append(trade_data)

        # Write back
        with open(self.trades_file, 'w') as f:
            json.dump(trades, f, indent=2)

        logging.info(f"Trade logged: {trade_data['action']} {trade_data['symbol']}")

    def log_position_open(self, position_data: Dict):
        """
        Log opening of arbitrage position

        Args:
            position_data: Position information
        """
        position_data['opened_at'] = datetime.now().isoformat()
        position_data['status'] = 'open'

        # Read existing positions
        with open(self.positions_file, 'r') as f:
            positions = json.load(f)

        # Append new position
        positions.append(position_data)

        # Write back
        with open(self.positions_file, 'w') as f:
            json.dump(positions, f, indent=2)

        logging.info(f"Position opened: {position_data['symbol']} - "
                    f"${position_data['position_size']:.2f}")

    def log_position_close(self, symbol: str, close_data: Dict):
        """
        Log closing of arbitrage position

        Args:
            symbol: Trading pair symbol
            close_data: Closing information
        """
        close_data['closed_at'] = datetime.now().isoformat()

        # Read existing positions
        with open(self.positions_file, 'r') as f:
            positions = json.load(f)

        # Find and update position
        for position in positions:
            if position['symbol'] == symbol and position['status'] == 'open':
                position['status'] = 'closed'
                position.update(close_data)
                break

        # Write back
        with open(self.positions_file, 'w') as f:
            json.dump(positions, f, indent=2)

        logging.info(f"Position closed: {symbol} - "
                    f"P&L: ${close_data.get('realized_pnl', 0):.2f}")

    def get_open_positions(self) -> List[Dict]:
        """Get all open positions"""
        with open(self.positions_file, 'r') as f:
            positions = json.load(f)

        return [p for p in positions if p['status'] == 'open']

    def get_trade_history(self, limit: int = 100) -> List[Dict]:
        """Get recent trades"""
        with open(self.trades_file, 'r') as f:
            trades = json.load(f)

        return trades[-limit:]

    def generate_report(self) -> Dict:
        """
        Generate performance report

        Returns:
            Report dictionary with statistics
        """
        with open(self.positions_file, 'r') as f:
            positions = json.load(f)

        closed_positions = [p for p in positions if p['status'] == 'closed']

        if not closed_positions:
            return {
                'total_positions': 0,
                'winning_positions': 0,
                'losing_positions': 0,
                'total_pnl': 0,
                'win_rate': 0,
                'average_profit': 0
            }

        total_pnl = sum(p.get('realized_pnl', 0) for p in closed_positions)
        winning = [p for p in closed_positions if p.get('realized_pnl', 0) > 0]
        losing = [p for p in closed_positions if p.get('realized_pnl', 0) <= 0]

        report = {
            'total_positions': len(closed_positions),
            'winning_positions': len(winning),
            'losing_positions': len(losing),
            'total_pnl': total_pnl,
            'win_rate': len(winning) / len(closed_positions) * 100 if closed_positions else 0,
            'average_profit': total_pnl / len(closed_positions) if closed_positions else 0,
            'best_trade': max((p.get('realized_pnl', 0) for p in closed_positions), default=0),
            'worst_trade': min((p.get('realized_pnl', 0) for p in closed_positions), default=0),
        }

        return report

    def print_report(self):
        """Print formatted performance report"""
        report = self.generate_report()

        print("\n" + "="*60)
        print(f"{Fore.CYAN}PERFORMANCE REPORT{Style.RESET_ALL}")
        print("="*60)
        print(f"Total Positions: {report['total_positions']}")
        print(f"Winning: {Fore.GREEN}{report['winning_positions']}{Style.RESET_ALL} | "
              f"Losing: {Fore.RED}{report['losing_positions']}{Style.RESET_ALL}")
        print(f"Win Rate: {report['win_rate']:.1f}%")
        print(f"Total P&L: {Fore.GREEN if report['total_pnl'] >= 0 else Fore.RED}"
              f"${report['total_pnl']:.2f}{Style.RESET_ALL}")
        print(f"Average Profit: ${report['average_profit']:.2f}")
        print(f"Best Trade: {Fore.GREEN}${report['best_trade']:.2f}{Style.RESET_ALL}")
        print(f"Worst Trade: {Fore.RED}${report['worst_trade']:.2f}{Style.RESET_ALL}")
        print("="*60 + "\n")
