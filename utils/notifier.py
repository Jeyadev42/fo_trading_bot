"""
utils/notifier.py

Sends trade alerts via Telegram.

Setup:
  1. Create a bot: message @BotFather on Telegram → /newbot
  2. Copy the bot token into config: notifications.telegram_bot_token
  3. Message your bot once, then visit:
     https://api.telegram.org/bot<TOKEN>/getUpdates
     to find your chat_id
  4. Set notifications.telegram_chat_id in config
"""

import logging
import urllib.request
import urllib.parse
import json

logger = logging.getLogger("notifier")


class Notifier:
    def __init__(self, config: dict):
        self._token = config.get("telegram_bot_token", "")
        self._chat_id = config.get("telegram_chat_id", "")
        self._notify_on = set(config.get("notify_on", ["entry", "exit", "error"]))
        self._enabled = bool(self._token and self._chat_id and
                             "YOUR_TELEGRAM" not in self._token)

        if self._enabled:
            logger.info("Telegram notifications enabled.")
        else:
            logger.info("Telegram not configured — alerts will only appear in logs.")

    def send(self, message: str, parse_mode: str = "HTML") -> bool:
        """Send message to Telegram. Returns True on success."""
        logger.info(f"[ALERT] {message}")

        if not self._enabled:
            return False

        try:
            url = f"https://api.telegram.org/bot{self._token}/sendMessage"
            payload = json.dumps({
                "chat_id": self._chat_id,
                "text": message,
                "parse_mode": parse_mode,
            }).encode("utf-8")
            req = urllib.request.Request(
                url,
                data=payload,
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status == 200
        except Exception as exc:
            logger.warning(f"Telegram send failed: {exc}")
            return False

    def send_pnl_summary(self, position_tracker) -> None:
        summary = position_tracker.summary()
        msg = (
            f"📊 <b>P&L Summary</b>\n"
            f"Open positions: {summary['open_count']}\n"
            f"Day P&L: ₹{summary['daily_pnl']:+,.0f}\n"
            f"Total P&L: ₹{summary['total_pnl']:+,.0f}\n"
            f"Margin used: ₹{summary['margin_used']:,.0f}\n"
            f"Net Delta: {summary['net_delta']:+.2f}\n"
            f"Net Theta: ₹{summary['net_theta']:+.2f}/day"
        )
        self.send(msg)
