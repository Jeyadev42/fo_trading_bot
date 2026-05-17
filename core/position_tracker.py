"""
core/position_tracker.py

Holds all open and closed positions in memory.
Provides P&L, margin usage, and Greeks aggregation.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional


@dataclass
class Position:
    order_id: str
    symbol: str
    exchange: str
    side: str           # "BUY" or "SELL"
    option_type: str    # "CE" or "PE"
    strike: float
    expiry: str
    lots: int
    lot_size: int
    entry_price: float
    entry_time: datetime
    product: str = "NRML"

    # Filled after close
    exit_price: Optional[float] = None
    exit_time: Optional[datetime] = None
    is_closed: bool = False

    # Greeks (updated periodically)
    delta: float = 0.0
    theta: float = 0.0
    vega: float = 0.0
    gamma: float = 0.0

    def qty(self) -> int:
        return self.lots * self.lot_size

    def unrealised_pnl(self, ltp: float) -> float:
        direction = 1 if self.side == "BUY" else -1
        return direction * (ltp - self.entry_price) * self.qty()

    def unrealised_pnl_pct(self, ltp: float) -> float:
        if self.entry_price == 0:
            return 0.0
        direction = 1 if self.side == "BUY" else -1
        return direction * (ltp - self.entry_price) / self.entry_price

    def realised_pnl(self, exit_price: float) -> float:
        direction = 1 if self.side == "BUY" else -1
        return direction * (exit_price - self.entry_price) * self.qty()

    def approx_margin(self) -> float:
        """Very rough margin estimate — actual comes from broker basket margin API."""
        # For sold options: ~15% of (strike × lot_size × lots)
        # For bought options: just premium paid
        if self.side == "SELL":
            return self.strike * self.lot_size * self.lots * 0.15
        else:
            return self.entry_price * self.lot_size * self.lots


class PositionTracker:
    def __init__(self):
        self._open: Dict[str, Position] = {}   # order_id → Position
        self._closed: List[Position] = []

    def add(self, position: Position):
        self._open[position.order_id] = position

    def close(self, order_id: str, exit_price: float, exit_time: datetime):
        if order_id not in self._open:
            return
        pos = self._open.pop(order_id)
        pos.exit_price = exit_price
        pos.exit_time = exit_time
        pos.is_closed = True
        self._closed.append(pos)

    def open_positions(self) -> List[Position]:
        return list(self._open.values())

    def has_open_positions(self) -> bool:
        return len(self._open) > 0

    def lots_in_symbol(self, symbol: str) -> int:
        return sum(p.lots for p in self._open.values() if p.symbol == symbol)

    def total_margin_used(self) -> float:
        return sum(p.approx_margin() for p in self._open.values())

    def daily_realised_pnl(self) -> float:
        today = datetime.now().date()
        return sum(
            p.realised_pnl(p.exit_price)
            for p in self._closed
            if p.exit_time and p.exit_time.date() == today
        )

    def total_realised_pnl(self) -> float:
        return sum(p.realised_pnl(p.exit_price) for p in self._closed)

    def net_delta(self) -> float:
        return sum(
            (p.delta if p.side == "BUY" else -p.delta)
            for p in self._open.values()
        )

    def net_theta(self) -> float:
        return sum(
            (p.theta if p.side == "BUY" else -p.theta)
            for p in self._open.values()
        )

    def summary(self) -> dict:
        return {
            "open_count": len(self._open),
            "closed_count": len(self._closed),
            "margin_used": self.total_margin_used(),
            "daily_pnl": self.daily_realised_pnl(),
            "total_pnl": self.total_realised_pnl(),
            "net_delta": self.net_delta(),
            "net_theta": self.net_theta(),
        }
