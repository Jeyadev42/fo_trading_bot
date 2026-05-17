"""
core/order_manager.py

Handles order placement (live or paper), tracks order status,
and updates the position tracker on fills.
"""

import logging
import uuid
from datetime import datetime
from typing import Optional

from core.risk_engine import OrderSignal
from core.position_tracker import Position, PositionTracker
from utils.notifier import Notifier

logger = logging.getLogger("order_manager")


class OrderManager:
    def __init__(self, broker, position_tracker: PositionTracker,
                 mode: str, notifier: Notifier):
        self.broker = broker
        self.positions = position_tracker
        self.mode = mode
        self.notifier = notifier
        self._order_log = []

    # ------------------------------------------------------------------
    # Place a new order
    # ------------------------------------------------------------------

    def place_order(self, signal: OrderSignal) -> Optional[str]:
        order_id = str(uuid.uuid4())[:8]
        logger.info(f"[{order_id}] Placing {signal.side} {signal.lots}L "
                    f"{signal.symbol} @ {signal.order_type}")

        if self.mode == "paper":
            fill_price = self._paper_fill_price(signal)
            order_ref = f"PAPER-{order_id}"
        else:
            try:
                order_ref = self.broker.place_order(
                    symbol=signal.symbol,
                    exchange=signal.exchange,
                    side=signal.side,
                    qty=signal.lots * self._lot_size(signal.symbol),
                    order_type=signal.order_type,
                    price=signal.price,
                    product=signal.product,
                    tag=signal.tag,
                )
                fill_price = self._wait_for_fill(order_ref)
            except Exception as exc:
                logger.error(f"Order placement failed: {exc}")
                self.notifier.send(f"❌ Order failed: {signal.symbol} — {exc}")
                return None

        # Record position
        position = Position(
            order_id=order_ref,
            symbol=signal.symbol,
            exchange=signal.exchange,
            side=signal.side,
            option_type=signal.option_type,
            strike=signal.strike,
            expiry=signal.expiry,
            lots=signal.lots,
            lot_size=self._lot_size(signal.symbol),
            entry_price=fill_price,
            entry_time=datetime.now(),
            product=signal.product,
        )
        self.positions.add(position)
        self._order_log.append({
            "order_id": order_ref,
            "time": datetime.now().isoformat(),
            "action": "ENTRY",
            "signal": signal.__dict__,
            "fill_price": fill_price,
        })

        msg = (f"✅ {'📄' if self.mode == 'paper' else '🟢'} "
               f"{signal.side} {signal.lots}L {signal.symbol} @ ₹{fill_price:.2f}")
        logger.info(msg)
        self.notifier.send(msg)
        return order_ref

    # ------------------------------------------------------------------
    # Close an existing position
    # ------------------------------------------------------------------

    def close_position(self, position: Position, reason: str = "") -> Optional[str]:
        exit_side = "BUY" if position.side == "SELL" else "SELL"
        logger.info(f"Closing {position.symbol} ({reason})")

        if self.mode == "paper":
            exit_price = self.broker.get_ltp(position.symbol) or position.entry_price
            order_ref = f"PAPER-EXIT-{position.order_id}"
        else:
            try:
                order_ref = self.broker.place_order(
                    symbol=position.symbol,
                    exchange=position.exchange,
                    side=exit_side,
                    qty=position.lots * position.lot_size,
                    order_type="MARKET",
                    price=0,
                    product=position.product,
                    tag=f"exit_{reason}",
                )
                exit_price = self._wait_for_fill(order_ref)
            except Exception as exc:
                logger.error(f"Exit order failed: {exc}")
                self.notifier.send(f"❌ EXIT failed: {position.symbol} — {exc}")
                return None

        pnl = position.realised_pnl(exit_price)
        self.positions.close(position.order_id, exit_price, datetime.now())

        self._order_log.append({
            "order_id": order_ref,
            "time": datetime.now().isoformat(),
            "action": "EXIT",
            "reason": reason,
            "fill_price": exit_price,
            "pnl": pnl,
        })

        emoji = "🟢" if pnl >= 0 else "🔴"
        msg = (f"{emoji} EXIT {position.symbol} @ ₹{exit_price:.2f} "
               f"| P&L: ₹{pnl:+,.0f} | {reason}")
        logger.info(msg)
        self.notifier.send(msg)
        return order_ref

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _paper_fill_price(self, signal: OrderSignal) -> float:
        ltp = self.broker.get_ltp(signal.symbol)
        if ltp:
            # Simulate a small slippage
            slippage = 0.002  # 0.2%
            return ltp * (1 + slippage) if signal.side == "BUY" else ltp * (1 - slippage)
        return signal.price or 100.0

    def _wait_for_fill(self, order_id: str, max_wait: int = 10) -> float:
        """Poll broker for order fill price (live mode)."""
        import time
        for _ in range(max_wait):
            status = self.broker.order_status(order_id)
            if status and status.get("status") == "COMPLETE":
                return float(status.get("average_price", 0))
            time.sleep(1)
        raise TimeoutError(f"Order {order_id} did not fill in {max_wait}s")

    @staticmethod
    def _lot_size(symbol: str) -> int:
        sizes = {"NIFTY": 50, "BANKNIFTY": 15, "FINNIFTY": 40, "MIDCPNIFTY": 75}
        for k, v in sizes.items():
            if k in symbol.upper():
                return v
        return 100

    def order_history(self) -> list:
        return self._order_log
