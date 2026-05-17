"""
core/risk_engine.py

Enforces all risk rules before any order is placed.
Called twice:
  1. can_trade()   — global check (daily loss, VIX, margin)
  2. approve_order() — per-order check (lot size, margin available)
"""

import logging
from dataclasses import dataclass
from typing import Tuple

logger = logging.getLogger("risk_engine")


@dataclass
class OrderSignal:
    symbol: str
    exchange: str
    side: str           # "BUY" or "SELL"
    option_type: str    # "CE" or "PE"
    strike: float
    expiry: str
    lots: int
    product: str = "NRML"   # NRML for overnight, MIS for intraday
    order_type: str = "MARKET"
    price: float = 0.0
    trigger_price: float = 0.0
    tag: str = ""


class RiskEngine:
    def __init__(self, risk_cfg: dict, capital_cfg: dict):
        self.daily_loss_limit = risk_cfg["daily_loss_limit"]
        self.weekly_loss_limit = risk_cfg["weekly_loss_limit"]
        self.max_lots = risk_cfg["max_lots_per_symbol"]
        self.max_open = risk_cfg["max_open_positions"]
        self.vix_block = risk_cfg.get("vix_block_above", 25.0)
        self.total_capital = capital_cfg["total"]
        self.max_deploy_pct = capital_cfg["max_deploy_pct"]
        self.per_trade_pct = capital_cfg["per_trade_pct"]

        self._daily_pnl = 0.0
        self._weekly_pnl = 0.0
        self._current_vix = 0.0

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def update_pnl(self, daily: float, weekly: float):
        self._daily_pnl = daily
        self._weekly_pnl = weekly

    def update_vix(self, vix: float):
        self._current_vix = vix

    def can_trade(self, position_tracker) -> Tuple[bool, str]:
        """Global check — call before looking for signals."""
        if self._daily_pnl <= -self.daily_loss_limit:
            return False, f"Daily loss limit hit (₹{-self._daily_pnl:,.0f} / ₹{self.daily_loss_limit:,.0f})"

        if self._weekly_pnl <= -self.weekly_loss_limit:
            return False, f"Weekly loss limit hit (₹{-self._weekly_pnl:,.0f} / ₹{self.weekly_loss_limit:,.0f})"

        if self._current_vix > self.vix_block:
            return False, f"India VIX {self._current_vix:.1f} > block level {self.vix_block}"

        open_count = len(position_tracker.open_positions())
        if open_count >= self.max_open:
            return False, f"Max open positions reached ({open_count}/{self.max_open})"

        deployed = position_tracker.total_margin_used()
        max_deploy = self.total_capital * self.max_deploy_pct
        if deployed >= max_deploy:
            return False, f"Max capital deployed (₹{deployed:,.0f} / ₹{max_deploy:,.0f})"

        return True, "OK"

    def approve_order(self, signal: OrderSignal, position_tracker) -> Tuple[bool, str]:
        """Per-order check — call before placing each order."""
        if signal.lots > self.max_lots:
            return False, f"Lot count {signal.lots} exceeds max {self.max_lots}"

        # Check existing lots in same symbol
        existing = position_tracker.lots_in_symbol(signal.symbol)
        if existing + signal.lots > self.max_lots:
            return False, f"Would exceed max lots in {signal.symbol} ({existing}+{signal.lots}>{self.max_lots})"

        # Rough margin check (actual margin pulled from broker in order_manager)
        est_margin = signal.lots * self._lot_size(signal.symbol) * signal.price * 0.15
        available = self.total_capital - position_tracker.total_margin_used()
        if est_margin > available:
            return False, f"Insufficient margin (est ₹{est_margin:,.0f}, available ₹{available:,.0f})"

        return True, "OK"

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _lot_size(symbol: str) -> int:
        """Approximate lot sizes — update when SEBI revises them."""
        sizes = {
            "NIFTY": 50,
            "BANKNIFTY": 15,
            "FINNIFTY": 40,
            "MIDCPNIFTY": 75,
        }
        for k, v in sizes.items():
            if k in symbol.upper():
                return v
        return 100  # Default for stock options

    def summary(self) -> dict:
        return {
            "daily_pnl": self._daily_pnl,
            "weekly_pnl": self._weekly_pnl,
            "vix": self._current_vix,
            "daily_limit": self.daily_loss_limit,
            "weekly_limit": self.weekly_loss_limit,
        }
