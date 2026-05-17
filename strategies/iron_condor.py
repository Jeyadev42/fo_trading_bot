"""
strategies/iron_condor.py

Iron Condor:
  Sell OTM CE + OTM PE (the short strangle)
  Buy further OTM CE + PE (the long wings for protection)

  Net credit = short strangle premium − long wing premium
  Max profit  = net credit received
  Max loss    = wing spread − net credit

Entry: Weekly expiry, enter Monday/Tuesday morning
Exit:  50% of max profit hit, or Thursday EOD
"""

import logging
from datetime import datetime
from typing import List

from core.risk_engine import OrderSignal
from core.position_tracker import PositionTracker
from strategies.base import BaseStrategy
from utils.options_utils import get_atm_strike, get_expiry_date, build_nse_symbol

logger = logging.getLogger("strategy.iron_condor")


class IronCondorStrategy(BaseStrategy):
    name = "iron_condor"

    def __init__(self, config: dict, broker):
        super().__init__(config, broker)
        self.underlying = config.get("underlying", "NIFTY 50")
        self.exchange = config.get("exchange", "NFO")
        self.expiry_pref = config.get("expiry", "weekly")
        self.lots = config.get("lots", 2)
        self.short_otm = config.get("otm_offset", 150)   # Short strikes ± offset from ATM
        self.wing_width = config.get("wing_width", 100)  # Distance from short to long

    def generate_signals(self, position_tracker: PositionTracker) -> List[OrderSignal]:
        if self._already_entered_today(position_tracker):
            return []

        # Only enter Mon/Tue for weeklies
        weekday = datetime.now().weekday()
        if weekday not in (0, 1):  # 0=Mon, 1=Tue
            logger.debug("Iron Condor: only entering Mon/Tue for weekly expiry.")
            return []

        spot = self.broker.get_ltp(self.underlying)
        if not spot:
            return []

        atm = get_atm_strike(spot, self.underlying)
        expiry = get_expiry_date(self.underlying, self.expiry_pref)
        if not expiry:
            return []

        expiry_str = expiry.strftime("%d%b%y").upper()

        # Short strikes
        short_ce = atm + self.short_otm
        short_pe = atm - self.short_otm
        # Long strikes (further OTM for protection)
        long_ce  = short_ce + self.wing_width
        long_pe  = short_pe - self.wing_width

        legs = [
            (short_ce, "CE", "SELL", "ic_short_ce"),
            (short_pe, "PE", "SELL", "ic_short_pe"),
            (long_ce,  "CE", "BUY",  "ic_long_ce"),
            (long_pe,  "PE", "BUY",  "ic_long_pe"),
        ]

        signals = []
        for strike, opt_type, side, tag in legs:
            sym = build_nse_symbol(self.underlying, expiry, strike, opt_type)
            ltp = self.broker.get_ltp(sym)
            if not ltp:
                logger.warning(f"No LTP for {sym}, skipping condor.")
                return []
            signals.append(OrderSignal(
                symbol=sym,
                exchange=self.exchange,
                side=side,
                option_type=opt_type,
                strike=strike,
                expiry=expiry_str,
                lots=self.lots,
                product="NRML",
                order_type="MARKET",
                tag=tag,
            ))

        # Log net credit estimate
        short_ce_ltp = self.broker.get_ltp(build_nse_symbol(self.underlying, expiry, short_ce, "CE")) or 0
        short_pe_ltp = self.broker.get_ltp(build_nse_symbol(self.underlying, expiry, short_pe, "PE")) or 0
        long_ce_ltp  = self.broker.get_ltp(build_nse_symbol(self.underlying, expiry, long_ce, "CE")) or 0
        long_pe_ltp  = self.broker.get_ltp(build_nse_symbol(self.underlying, expiry, long_pe, "PE")) or 0
        net_credit = (short_ce_ltp + short_pe_ltp) - (long_ce_ltp + long_pe_ltp)
        logger.info(f"Iron Condor entry | Net credit ≈ ₹{net_credit:.2f} | "
                    f"Range: {short_pe}–{short_ce} | Wings: {long_pe}–{long_ce}")

        return signals

    def _already_entered_today(self, position_tracker: PositionTracker) -> bool:
        today = datetime.now().date()
        return any(
            p.entry_time.date() == today and "ic_" in getattr(p, "tag", "")
            for p in position_tracker.open_positions()
        )
