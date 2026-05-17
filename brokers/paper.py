"""
brokers/paper.py

Paper trading broker — simulates orders without touching real money.
Uses simulated LTPs based on a configurable seed + random walk.
Plug in a real data feed (e.g. Zerodha WebSocket) for accurate paper trading.
"""

import logging
import random
import time
from datetime import datetime, date
from typing import Optional

logger = logging.getLogger("broker.paper")

# Simulated base prices — replace with live feed for realistic paper trading
_BASE_PRICES = {
    "NIFTY 50":    24800.0,
    "NIFTY":       24800.0,
    "BANKNIFTY":   53000.0,
    "FINNIFTY":    23500.0,
}


class PaperBroker:
    name = "paper"

    def __init__(self, config: dict, mode: str = "paper"):
        self._config = config
        self._prices: dict = {}
        self._orders: dict = {}
        self._order_counter = 1000
        logger.info("Paper broker initialised — NO real orders will be placed.")

    # ------------------------------------------------------------------
    # Market data (simulated)
    # ------------------------------------------------------------------

    def get_ltp(self, symbol: str) -> Optional[float]:
        if symbol not in self._prices:
            self._prices[symbol] = self._initial_price(symbol)

        # Random walk ±0.1%
        drift = random.uniform(-0.001, 0.001)
        self._prices[symbol] *= (1 + drift)
        return round(self._prices[symbol], 2)

    def get_quote(self, symbol: str) -> Optional[dict]:
        ltp = self.get_ltp(symbol)
        spread = ltp * 0.003 if ltp else 1.0
        return {
            "last_price": ltp,
            "bid": round(ltp - spread / 2, 2),
            "ask": round(ltp + spread / 2, 2),
            "volume": random.randint(1000, 50000),
            "oi": random.randint(10000, 500000),
        }

    def get_options_chain(self, underlying: str, expiry: str) -> list:
        spot = _BASE_PRICES.get(underlying, 24800.0)
        chain = []
        for strike in range(int(spot) - 500, int(spot) + 600, 50):
            for opt_type in ("CE", "PE"):
                itm = (opt_type == "CE" and strike < spot) or (opt_type == "PE" and strike > spot)
                prem = max(5.0, (spot - strike if opt_type == "CE" else strike - spot) + random.uniform(20, 80))
                chain.append({
                    "tradingsymbol": f"NIFTY{expiry}{strike}{opt_type}",
                    "strike": strike,
                    "instrument_type": opt_type,
                    "last_price": round(prem, 2),
                    "expiry": expiry,
                })
        return chain

    def get_margins(self) -> dict:
        return {"equity": {"available": {"live_balance": 500000}}}

    def get_positions(self) -> dict:
        return {"net": [], "day": []}

    # ------------------------------------------------------------------
    # Orders (simulated — instant fill)
    # ------------------------------------------------------------------

    def place_order(self, symbol: str, exchange: str, side: str,
                    qty: int, order_type: str = "MARKET",
                    price: float = 0, product: str = "NRML",
                    tag: str = "") -> str:
        order_id = str(self._order_counter)
        self._order_counter += 1
        fill_price = self.get_ltp(symbol) or price or 100.0
        self._orders[order_id] = {
            "order_id": order_id,
            "symbol": symbol,
            "side": side,
            "qty": qty,
            "status": "COMPLETE",
            "average_price": fill_price,
            "time": datetime.now().isoformat(),
            "tag": tag,
        }
        logger.info(f"[PAPER] {side} {qty} {symbol} @ ₹{fill_price:.2f} (order={order_id})")
        return order_id

    def order_status(self, order_id: str) -> Optional[dict]:
        return self._orders.get(order_id)

    def cancel_order(self, order_id: str) -> bool:
        if order_id in self._orders:
            self._orders[order_id]["status"] = "CANCELLED"
            return True
        return False

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _initial_price(self, symbol: str) -> float:
        for key, price in _BASE_PRICES.items():
            if key in symbol:
                return price
        # Option pricing: rough estimate
        return random.uniform(50, 200)
