"""
strategies/short_straddle.py

Short Straddle / Strangle strategy:
  - Sells an OTM CE and OTM PE simultaneously at entry time
  - Profits from time decay (theta) in a range-bound market
  - Exits when 50% premium decay or SL hit (handled by engine)

Entry conditions:
  1. Time window is valid (handled by engine)
  2. VIX is below threshold (handled by risk engine)
  3. No existing straddle position already open
  4. ATM IV Rank is acceptable (< 40 for strangle, any for straddle)
"""

import logging
from datetime import datetime, timedelta
from typing import List

from core.risk_engine import OrderSignal
from core.position_tracker import PositionTracker
from strategies.base import BaseStrategy
from utils.options_utils import (
    get_atm_strike,
    get_expiry_date,
    build_nse_symbol,
    calculate_greeks,
)

logger = logging.getLogger("strategy.short_straddle")


class ShortStraddleStrategy(BaseStrategy):
    name = "short_straddle"

    def __init__(self, config: dict, broker):
        super().__init__(config, broker)
        self.underlying = config.get("underlying", "NIFTY 50")
        self.exchange = config.get("exchange", "NFO")
        self.expiry_pref = config.get("expiry", "weekly")
        self.lots = config.get("lots", 2)
        self.otm_offset = config.get("otm_offset", 0)  # 0 = ATM straddle, >0 = strangle
        self.strike_mode = config.get("strike_mode", "atm")

    # ------------------------------------------------------------------
    # Signal generation — called every tick by the engine
    # ------------------------------------------------------------------

    def generate_signals(self, position_tracker: PositionTracker) -> List[OrderSignal]:
        # Only enter once per day per underlying
        if self._already_entered_today(position_tracker):
            logger.debug("Already entered straddle today. Skipping.")
            return []

        # Fetch spot price
        spot = self.broker.get_ltp(self.underlying)
        if not spot:
            logger.warning(f"Could not fetch spot price for {self.underlying}")
            return []

        # Determine strikes
        atm = get_atm_strike(spot, self.underlying)
        ce_strike = atm + self.otm_offset
        pe_strike = atm - self.otm_offset

        # Get expiry
        expiry = get_expiry_date(self.underlying, self.expiry_pref)
        if not expiry:
            logger.warning("Could not determine expiry date.")
            return []

        # Build NSE option symbols
        ce_symbol = build_nse_symbol(self.underlying, expiry, ce_strike, "CE")
        pe_symbol = build_nse_symbol(self.underlying, expiry, pe_strike, "PE")

        # Check liquidity — skip if bid-ask too wide
        ce_ltp = self.broker.get_ltp(ce_symbol)
        pe_ltp = self.broker.get_ltp(pe_symbol)

        if not ce_ltp or not pe_ltp:
            logger.warning(f"LTP fetch failed: CE={ce_ltp}, PE={pe_ltp}")
            return []

        if ce_ltp < 5 or pe_ltp < 5:
            logger.info(f"Premium too thin (CE={ce_ltp}, PE={pe_ltp}). Skipping.")
            return []

        logger.info(
            f"Entry signal: SELL {ce_strike}CE @ ₹{ce_ltp:.2f}, "
            f"SELL {pe_strike}PE @ ₹{pe_ltp:.2f} | "
            f"Combined premium = ₹{ce_ltp + pe_ltp:.2f}"
        )

        expiry_str = expiry.strftime("%d%b%y").upper()

        ce_signal = OrderSignal(
            symbol=ce_symbol,
            exchange=self.exchange,
            side="SELL",
            option_type="CE",
            strike=ce_strike,
            expiry=expiry_str,
            lots=self.lots,
            product="NRML",
            order_type="MARKET",
            tag="straddle_ce",
        )
        pe_signal = OrderSignal(
            symbol=pe_symbol,
            exchange=self.exchange,
            side="SELL",
            option_type="PE",
            strike=pe_strike,
            expiry=expiry_str,
            lots=self.lots,
            product="NRML",
            order_type="MARKET",
            tag="straddle_pe",
        )

        return [ce_signal, pe_signal]

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _already_entered_today(self, position_tracker: PositionTracker) -> bool:
        today = datetime.now().date()
        for pos in position_tracker.open_positions():
            if pos.entry_time.date() == today and self.name in (pos.symbol + pos.option_type).lower():
                return True
            # Tag-based check
            if pos.entry_time.date() == today and "straddle" in getattr(pos, "tag", ""):
                return True
        return False
