"""utils/market_hours.py — NSE market session detection."""

from datetime import datetime, time, timedelta, date


# NSE market hours
MARKET_OPEN  = time(9, 15)
MARKET_CLOSE = time(15, 30)

# NSE holidays 2024–2026 (add/remove as needed)
NSE_HOLIDAYS = {
    date(2026, 1, 26),   # Republic Day
    date(2026, 3, 17),   # Holi (check NSE circular for exact date)
    date(2026, 4, 2),    # Ram Navami / Good Friday
    date(2026, 4, 14),   # Dr. Ambedkar Jayanti
    date(2026, 5, 1),    # Maharashtra Day
    date(2026, 8, 15),   # Independence Day
    date(2026, 10, 2),   # Gandhi Jayanti
    date(2026, 11, 4),   # Diwali (check NSE circular)
    date(2026, 12, 25),  # Christmas
}


def is_market_open(dt: datetime = None) -> bool:
    if dt is None:
        dt = datetime.now()

    # Weekend check
    if dt.weekday() >= 5:  # 5=Sat, 6=Sun
        return False

    # Holiday check
    if dt.date() in NSE_HOLIDAYS:
        return False

    # Time window
    return MARKET_OPEN <= dt.time() <= MARKET_CLOSE


def seconds_until_open(dt: datetime = None) -> int:
    if dt is None:
        dt = datetime.now()

    # If weekend, calculate to Monday open
    days_ahead = 0
    check = dt
    while True:
        next_day = check + timedelta(days=1 if check.time() > MARKET_OPEN else 0)
        if next_day.date() != check.date():
            check = next_day.replace(hour=9, minute=15, second=0)
        else:
            check = check.replace(hour=9, minute=15, second=0)
            break

        if check.weekday() < 5 and check.date() not in NSE_HOLIDAYS:
            break

    diff = (check - dt).total_seconds()
    return max(int(diff), 60)


def time_to_close(dt: datetime = None) -> int:
    """Seconds remaining until market close."""
    if dt is None:
        dt = datetime.now()
    close = dt.replace(hour=15, minute=30, second=0, microsecond=0)
    return max(int((close - dt).total_seconds()), 0)
