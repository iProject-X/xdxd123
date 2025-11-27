import logging
import requests
from typing import Optional
from colorama import Fore, Style

logger = logging.getLogger(__name__)

class Notifier:
    """
    Send notifications about trading opportunities and events
    """

    def __init__(self, config: dict):
        """
        Initialize notifier

        Args:
            config: Notification configuration
                - enabled: Enable notifications
                - telegram_enabled: Enable Telegram notifications
                - telegram_bot_token: Telegram bot token
                - telegram_chat_id: Telegram chat ID
                - console_notifications: Show console notifications
        """
        self.enabled = config.get('enabled', True)
        self.telegram_enabled = config.get('telegram_enabled', False)
        self.telegram_bot_token = config.get('telegram_bot_token', '')
        self.telegram_chat_id = config.get('telegram_chat_id', '')
        self.console_enabled = config.get('console_notifications', True)

        if self.telegram_enabled and (not self.telegram_bot_token or not self.telegram_chat_id):
            logger.warning("Telegram notifications enabled but credentials missing")
            self.telegram_enabled = False

        logger.info(f"Notifier initialized - Telegram: {self.telegram_enabled}, "
                   f"Console: {self.console_enabled}")

    def send_telegram(self, message: str) -> bool:
        """
        Send message via Telegram

        Args:
            message: Message text

        Returns:
            True if sent successfully
        """
        if not self.telegram_enabled:
            return False

        url = f"https://api.telegram.org/bot{self.telegram_bot_token}/sendMessage"

        payload = {
            'chat_id': self.telegram_chat_id,
            'text': message,
            'parse_mode': 'HTML'
        }

        try:
            response = requests.post(url, json=payload, timeout=5)
            if response.status_code == 200:
                logger.debug("Telegram notification sent")
                return True
            else:
                logger.error(f"Telegram send failed: {response.status_code}")
                return False
        except Exception as e:
            logger.error(f"Error sending Telegram notification: {e}")
            return False

    def console_notify(self, message: str, color: str = Fore.CYAN):
        """
        Print colored notification to console

        Args:
            message: Message text
            color: Color from colorama.Fore
        """
        if self.console_enabled:
            print(f"\n{color}{'='*70}")
            print(f"NOTIFICATION: {message}")
            print(f"{'='*70}{Style.RESET_ALL}\n")

    def notify(self, message: str, color: str = Fore.CYAN,
              telegram: bool = True):
        """
        Send notification via all enabled channels

        Args:
            message: Message text
            color: Console color
            telegram: Also send via Telegram
        """
        if not self.enabled:
            return

        # Console notification
        self.console_notify(message, color)

        # Telegram notification
        if telegram:
            self.send_telegram(message)

    def notify_opportunity(self, symbol: str, funding_rate: float,
                          estimated_daily_profit: float,
                          daily_roi: float):
        """
        Notify about arbitrage opportunity

        Args:
            symbol: Trading pair
            funding_rate: Current funding rate
            estimated_daily_profit: Estimated daily profit in USDT
            daily_roi: Daily ROI percentage
        """
        message = (
            f"🔔 <b>ARBITRAGE OPPORTUNITY</b>\n"
            f"Symbol: {symbol}\n"
            f"Funding Rate: {funding_rate*100:+.4f}%\n"
            f"Est. Daily Profit: ${estimated_daily_profit:.2f}\n"
            f"Daily ROI: {daily_roi:.2f}%"
        )

        telegram_message = message
        console_message = message.replace('<b>', '').replace('</b>', '')

        self.console_notify(console_message, Fore.GREEN)
        if self.telegram_enabled:
            self.send_telegram(telegram_message)

    def notify_position_opened(self, symbol: str, position_size: float,
                               spot_price: float, futures_price: float):
        """
        Notify about opened position

        Args:
            symbol: Trading pair
            position_size: Position size in USDT
            spot_price: Spot entry price
            futures_price: Futures entry price
        """
        message = (
            f"✅ <b>POSITION OPENED</b>\n"
            f"Symbol: {symbol}\n"
            f"Size: ${position_size:.2f}\n"
            f"Spot Price: ${spot_price:.4f}\n"
            f"Futures Price: ${futures_price:.4f}"
        )

        telegram_message = message
        console_message = message.replace('<b>', '').replace('</b>', '')

        self.console_notify(console_message, Fore.GREEN)
        if self.telegram_enabled:
            self.send_telegram(telegram_message)

    def notify_position_closed(self, symbol: str, realized_pnl: float,
                               roi: float, duration_hours: float):
        """
        Notify about closed position

        Args:
            symbol: Trading pair
            realized_pnl: Realized profit/loss
            roi: ROI percentage
            duration_hours: Position duration in hours
        """
        pnl_emoji = "💰" if realized_pnl > 0 else "❌"
        color = Fore.GREEN if realized_pnl > 0 else Fore.RED

        message = (
            f"{pnl_emoji} <b>POSITION CLOSED</b>\n"
            f"Symbol: {symbol}\n"
            f"P&L: ${realized_pnl:+.2f}\n"
            f"ROI: {roi:+.2f}%\n"
            f"Duration: {duration_hours:.1f}h"
        )

        telegram_message = message
        console_message = message.replace('<b>', '').replace('</b>', '')

        self.console_notify(console_message, color)
        if self.telegram_enabled:
            self.send_telegram(telegram_message)

    def notify_error(self, error_message: str):
        """
        Notify about error

        Args:
            error_message: Error description
        """
        message = f"⚠️ <b>ERROR</b>\n{error_message}"

        telegram_message = message
        console_message = message.replace('<b>', '').replace('</b>', '')

        self.console_notify(console_message, Fore.RED)
        if self.telegram_enabled:
            self.send_telegram(telegram_message)

    def notify_status(self, open_positions: int, total_pnl: float,
                     uptime_hours: float):
        """
        Notify about bot status

        Args:
            open_positions: Number of open positions
            total_pnl: Total realized P&L
            uptime_hours: Bot uptime in hours
        """
        message = (
            f"📊 <b>STATUS UPDATE</b>\n"
            f"Open Positions: {open_positions}\n"
            f"Total P&L: ${total_pnl:+.2f}\n"
            f"Uptime: {uptime_hours:.1f}h"
        )

        telegram_message = message
        console_message = message.replace('<b>', '').replace('</b>', '')

        self.console_notify(console_message, Fore.CYAN)
        if self.telegram_enabled:
            self.send_telegram(telegram_message)
