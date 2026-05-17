"""
core/engine.py

The main TradingEngine:
  1. Connects to broker
  2. Runs the market-hours scheduler
  3. Calls strategy.generate_signals() every tick
  4. Passes signals through the risk engine
  5. Sends approved orders to the order manager
  6. Monitors open positions for SL / target
"""

import logging
import time
from datetime import datetime, time as dtime

from core.logger import setup_logger
from core.risk_engine import RiskEngine
from core.order_manager import OrderManager
from core.position_tracker import PositionTracker
from brokers.factory import get_broker
from strategies.factory import get_strategy
from utils.market_hours import is_market_open, seconds_until_open
from utils.notifier import Notifier


class TradingEngine:
    def __init__(self, config: dict, mode: str, strategy_name: str, log_level: str = "INFO"):
        self.config = config
        self.mode = mode  # "paper" or "live"
        self.logger = setup_logger("engine", log_level)
        self._running = False

        # Instantiate subsystems
        self.broker = get_broker(config, mode)
        self.notifier = Notifier(config.get("notifications", {}))
        self.risk = RiskEngine(config["risk"], config["capital"])
        self.position_tracker = PositionTracker()
        self.order_manager = OrderManager(
            broker=self.broker,
            position_tracker=self.position_tracker,
            mode=mode,
            notifier=self.notifier,
        )
        self.strategy = get_strategy(
            name=strategy_name,
            config=config["strategy"],
            broker=self.broker,
        )

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------

    def run(self):
        self._running = True
        self.logger.info("Engine started.")
        self.notifier.send(f"🤖 Bot started — mode={self.mode.upper()}, strategy={self.strategy.name}")

        while self._running:
            now = datetime.now()

            if not is_market_open(now):
                wait = seconds_until_open(now)
                self.logger.info(f"Market closed. Waiting {wait // 60} min until open…")
                time.sleep(min(wait, 60))
                continue

            try:
                self._tick(now)
            except Exception as exc:
                self.logger.error(f"Tick error: {exc}", exc_info=True)
                self.notifier.send(f"⚠️ Bot error: {exc}")

            time.sleep(5)  # Poll every 5 seconds during market hours

    def _tick(self, now: datetime):
        cfg_timing = self.config["timing"]
        no_entry_after = dtime(*map(int, cfg_timing["no_new_entry_after"].split(":")))
        sq_off_time = dtime(*map(int, cfg_timing["square_off_time"].split(":")))

        # ── Force square-off near close ─────────────────────────────
        if now.time() >= sq_off_time:
            if self.position_tracker.has_open_positions():
                self.logger.info("Square-off time reached. Closing all positions.")
                self._square_off_all("EOD square-off")
            return

        # ── Monitor existing positions (SL / target checks) ─────────
        self._monitor_positions()

        # ── Check risk limits before looking for new entries ────────
        if now.time() >= no_entry_after:
            return  # No new entries, but keep monitoring

        risk_ok, reason = self.risk.can_trade(self.position_tracker)
        if not risk_ok:
            self.logger.warning(f"Risk block: {reason}")
            if self.config["risk"].get("square_off_on_limit") and \
               "loss limit" in reason.lower():
                self._square_off_all(reason)
            return

        # ── Generate signals and place orders ────────────────────────
        entry_start = dtime(*map(int, cfg_timing["entry_start"].split(":")))
        if now.time() < entry_start:
            return

        signals = self.strategy.generate_signals(self.position_tracker)
        for signal in signals:
            approved, msg = self.risk.approve_order(signal, self.position_tracker)
            if approved:
                self.order_manager.place_order(signal)
            else:
                self.logger.info(f"Order rejected by risk engine: {msg} | {signal}")

    def _monitor_positions(self):
        """Check each open position for SL / target hits."""
        cfg = self.config["strategy"]
        target_pct = cfg.get("target_pct", 50) / 100
        sl_pct = cfg.get("stoploss_pct", 100) / 100

        for pos in self.position_tracker.open_positions():
            ltp = self.broker.get_ltp(pos.symbol)
            if ltp is None:
                continue

            pnl_pct = pos.unrealised_pnl_pct(ltp)

            if pos.side == "SELL":
                # Sold premium — profit when price falls
                if pnl_pct >= target_pct:
                    self.logger.info(f"TARGET hit {pos.symbol}: {pnl_pct:.0%}")
                    self.order_manager.close_position(pos, reason="TARGET")
                elif pnl_pct <= -sl_pct:
                    self.logger.warning(f"STOP-LOSS hit {pos.symbol}: {pnl_pct:.0%}")
                    self.order_manager.close_position(pos, reason="STOP_LOSS")
            else:
                # Bought option — profit when price rises
                if pnl_pct >= target_pct:
                    self.logger.info(f"TARGET hit {pos.symbol}: {pnl_pct:.0%}")
                    self.order_manager.close_position(pos, reason="TARGET")
                elif pnl_pct <= -sl_pct:
                    self.logger.warning(f"STOP-LOSS hit {pos.symbol}: {pnl_pct:.0%}")
                    self.order_manager.close_position(pos, reason="STOP_LOSS")

    def _square_off_all(self, reason: str):
        self.logger.warning(f"Squaring off all positions. Reason: {reason}")
        self.notifier.send(f"🔴 Squaring off all positions: {reason}")
        for pos in self.position_tracker.open_positions():
            self.order_manager.close_position(pos, reason=reason)

    def shutdown(self):
        self._running = False
        if self.position_tracker.has_open_positions():
            self.logger.warning("Shutdown with open positions — squaring off.")
            self._square_off_all("Bot shutdown")
        self.notifier.send("🛑 Bot stopped.")
        self.logger.info("Engine shut down cleanly.")
