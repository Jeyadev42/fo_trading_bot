"""
brokers/zerodha.py

Zerodha Kite Connect broker adapter.
Install: pip install kiteconnect

Access token must be generated fresh each day:
  1. Visit: https://kite.trade/connect/login?api_key=YOUR_KEY
  2. After login, copy the request_token from the redirect URL
  3. Exchange it: kite.generate_session(request_token, api_secret)
  4. Save the resulting access_token in config or env var

For automated daily login, use a headless browser + TOTP.
See utils/zerodha_login.py for the automated login helper.
"""

import logging
from typing import Optional

logger = logging.getLogger("broker.zerodha")


class ZerodhaBroker:
    name = "zerodha"

    def __init__(self, config: dict, mode: str):
        self.mode = mode
        self._config = config
        self._kite = None
        self._connect()

    def _connect(self):
        try:
            from kiteconnect import KiteConnect
            self._kite = KiteConnect(api_key=self._config["api_key"])
            self._kite.set_access_token(self._config["access_token"])
            profile = self._kite.profile()
            logger.info(f"Connected to Zerodha as: {profile['user_name']}")
        except ImportError:
            raise ImportError("Run: pip install kiteconnect")
        except Exception as exc:
            logger.error(f"Zerodha connection failed: {exc}")
            raise

    # ------------------------------------------------------------------
    # Market data
    # ------------------------------------------------------------------

    def get_ltp(self, symbol: str) -> Optional[float]:
        """Fetch last traded price. symbol = 'NFO:NIFTY24MAY24900CE' or 'NSE:NIFTY 50'"""
        try:
            exchange = "NFO" if any(x in symbol for x in ["CE", "PE"]) else "NSE"
            key = f"{exchange}:{symbol}"
            data = self._kite.ltp([key])
            return data[key]["last_price"]
        except Exception as exc:
            logger.warning(f"LTP fetch failed for {symbol}: {exc}")
            return None

    def get_options_chain(self, underlying: str, expiry: str) -> list:
        """Fetch full options chain for an expiry."""
        try:
            instruments = self._kite.instruments("NFO")
            chain = [
                i for i in instruments
                if i["name"] == underlying and i["expiry"].strftime("%d%b%y").upper() == expiry
            ]
            return chain
        except Exception as exc:
            logger.error(f"Options chain fetch failed: {exc}")
            return []

    def get_quote(self, symbol: str) -> Optional[dict]:
        try:
            exchange = "NFO" if any(x in symbol for x in ["CE", "PE"]) else "NSE"
            key = f"{exchange}:{symbol}"
            data = self._kite.quote([key])
            return data.get(key)
        except Exception as exc:
            logger.warning(f"Quote fetch failed for {symbol}: {exc}")
            return None

    # ------------------------------------------------------------------
    # Order placement
    # ------------------------------------------------------------------

    def place_order(self, symbol: str, exchange: str, side: str,
                    qty: int, order_type: str = "MARKET",
                    price: float = 0, product: str = "NRML",
                    tag: str = "") -> str:
        """Place order and return order_id string."""
        from kiteconnect import KiteConnect
        transaction = KiteConnect.TRANSACTION_TYPE_BUY if side == "BUY" \
            else KiteConnect.TRANSACTION_TYPE_SELL
        variety = KiteConnect.VARIETY_REGULAR
        kite_order_type = KiteConnect.ORDER_TYPE_MARKET if order_type == "MARKET" \
            else KiteConnect.ORDER_TYPE_LIMIT

        order_id = self._kite.place_order(
            variety=variety,
            exchange=exchange,
            tradingsymbol=symbol,
            transaction_type=transaction,
            quantity=qty,
            product=product,
            order_type=kite_order_type,
            price=price if order_type == "LIMIT" else None,
            tag=tag[:20] if tag else None,  # Kite tag limit = 20 chars
        )
        logger.info(f"Order placed: {order_id} | {side} {qty} {symbol}")
        return str(order_id)

    def order_status(self, order_id: str) -> Optional[dict]:
        try:
            orders = self._kite.orders()
            for o in orders:
                if str(o["order_id"]) == str(order_id):
                    return {"status": o["status"], "average_price": o["average_price"]}
            return None
        except Exception as exc:
            logger.error(f"order_status failed: {exc}")
            return None

    def cancel_order(self, order_id: str) -> bool:
        try:
            self._kite.cancel_order(variety="regular", order_id=order_id)
            return True
        except Exception as exc:
            logger.error(f"cancel_order failed: {exc}")
            return False

    def get_margins(self) -> dict:
        try:
            return self._kite.margins()
        except Exception as exc:
            logger.error(f"Margins fetch failed: {exc}")
            return {}

    def get_positions(self) -> dict:
        try:
            return self._kite.positions()
        except Exception as exc:
            logger.error(f"Positions fetch failed: {exc}")
            return {}
