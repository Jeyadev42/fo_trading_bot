"""
utils/options_utils.py

Helpers for:
  - Rounding to ATM strike
  - Finding the right expiry date
  - Building NSE tradingsymbol strings
  - Black-Scholes Greeks calculation
"""

import math
import logging
from datetime import date, datetime, timedelta
from typing import Optional

logger = logging.getLogger("options_utils")

# Strike intervals by underlying
_STRIKE_INTERVALS = {
    "NIFTY":       50,
    "BANKNIFTY":   100,
    "FINNIFTY":    50,
    "MIDCPNIFTY":  25,
}

# NSE weekly expiry day (Thursday = 3)
_WEEKLY_EXPIRY_WEEKDAY = 3


# ------------------------------------------------------------------
# Strike selection
# ------------------------------------------------------------------

def get_atm_strike(spot: float, underlying: str) -> int:
    interval = _get_interval(underlying)
    return int(round(spot / interval) * interval)


def _get_interval(underlying: str) -> int:
    key = underlying.replace(" ", "").upper()
    for k, v in _STRIKE_INTERVALS.items():
        if k in key:
            return v
    return 50  # Default


# ------------------------------------------------------------------
# Expiry date
# ------------------------------------------------------------------

def get_expiry_date(underlying: str, preference: str = "weekly") -> Optional[date]:
    """
    Returns the expiry date object.
    preference: 'weekly' | 'next_weekly' | 'monthly'
    """
    today = date.today()

    if preference in ("weekly", "next_weekly"):
        skip = 1 if preference == "next_weekly" else 0
        return _next_thursday(today, skip=skip)
    elif preference == "monthly":
        return _last_thursday_of_month(today.year, today.month)
    else:
        return _next_thursday(today)


def _next_thursday(from_date: date, skip: int = 0) -> date:
    days_ahead = _WEEKLY_EXPIRY_WEEKDAY - from_date.weekday()
    if days_ahead <= 0:
        days_ahead += 7
    expiry = from_date + timedelta(days=days_ahead + skip * 7)
    return expiry


def _last_thursday_of_month(year: int, month: int) -> date:
    # Find last Thursday of the month
    if month == 12:
        next_month = date(year + 1, 1, 1)
    else:
        next_month = date(year, month + 1, 1)
    last_day = next_month - timedelta(days=1)
    days_back = (last_day.weekday() - _WEEKLY_EXPIRY_WEEKDAY) % 7
    return last_day - timedelta(days=days_back)


# ------------------------------------------------------------------
# NSE Symbol builder
# ------------------------------------------------------------------

def build_nse_symbol(underlying: str, expiry: date, strike: int, opt_type: str) -> str:
    """
    Build NSE tradingsymbol.
    Format: NIFTY24MAY24900CE
    underlying: 'NIFTY 50' → 'NIFTY'
    """
    name = underlying.replace(" 50", "").replace(" ", "").upper()
    # For BANKNIFTY NSE uses 'BANKNIFTY'
    expiry_str = expiry.strftime("%y%b").upper()  # e.g. 24MAY
    return f"{name}{expiry_str}{int(strike)}{opt_type}"


# ------------------------------------------------------------------
# Black-Scholes Greeks
# ------------------------------------------------------------------

def calculate_greeks(
    spot: float,
    strike: float,
    expiry: date,
    iv: float,           # Implied volatility as decimal, e.g. 0.15 for 15%
    risk_free_rate: float = 0.065,   # RBI repo rate ~6.5%
    option_type: str = "CE",
) -> dict:
    """Return delta, gamma, theta, vega, rho."""
    today = date.today()
    T = max((expiry - today).days / 365.0, 1e-6)
    r = risk_free_rate
    sigma = iv

    try:
        d1 = (math.log(spot / strike) + (r + 0.5 * sigma ** 2) * T) / (sigma * math.sqrt(T))
        d2 = d1 - sigma * math.sqrt(T)

        nd1 = _norm_cdf(d1)
        nd2 = _norm_cdf(d2)
        npd1 = _norm_pdf(d1)

        if option_type == "CE":
            delta = nd1
            price = spot * nd1 - strike * math.exp(-r * T) * nd2
        else:
            delta = nd1 - 1
            price = strike * math.exp(-r * T) * _norm_cdf(-d2) - spot * _norm_cdf(-d1)

        gamma = npd1 / (spot * sigma * math.sqrt(T))
        theta = (-(spot * npd1 * sigma) / (2 * math.sqrt(T)) - r * strike * math.exp(-r * T) * nd2) / 365
        vega = spot * npd1 * math.sqrt(T) / 100  # per 1% change in IV

        return {
            "delta": round(delta, 4),
            "gamma": round(gamma, 6),
            "theta": round(theta, 4),
            "vega": round(vega, 4),
            "price": round(price, 2),
        }
    except Exception as exc:
        logger.warning(f"Greeks calculation failed: {exc}")
        return {"delta": 0, "gamma": 0, "theta": 0, "vega": 0, "price": 0}


def _norm_cdf(x: float) -> float:
    return (1.0 + math.erf(x / math.sqrt(2))) / 2.0


def _norm_pdf(x: float) -> float:
    return math.exp(-0.5 * x ** 2) / math.sqrt(2 * math.pi)
