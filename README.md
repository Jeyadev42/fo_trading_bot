# NSE F&O Trading Bot

A production-ready automated trading bot for NSE Futures & Options built in Python.
Supports multiple strategies, brokers, a full risk engine, and Telegram alerts.

---

## Project Structure

```
fo_trading_bot/
├── main.py                    # Entry point
├── requirements.txt
├── config/
│   └── settings.yaml          # ← Edit this first
├── core/
│   ├── engine.py              # Main orchestrator
│   ├── risk_engine.py         # Risk guardrails
│   ├── order_manager.py       # Order placement & tracking
│   ├── position_tracker.py    # Open/closed position store
│   └── logger.py              # Logging setup
├── strategies/
│   ├── base.py                # Abstract base class
│   ├── short_straddle.py      # ★ Default: sell ATM straddle
│   ├── iron_condor.py         # Defined-risk condor
│   └── factory.py             # Strategy loader
├── brokers/
│   ├── paper.py               # Paper trading (simulation)
│   ├── zerodha.py             # Kite Connect adapter
│   └── factory.py             # Broker loader
└── utils/
    ├── options_utils.py        # Greeks, symbol builder, expiry
    ├── market_hours.py         # NSE session & holiday check
    └── notifier.py             # Telegram alerts
```

---

## Quick Start

### 1. Install dependencies

```bash
pip install -r requirements.txt
# For Zerodha:
pip install kiteconnect
```

### 2. Configure the bot

Edit `config/settings.yaml`:

```yaml
broker:
  name: "zerodha"
  api_key: "your_key"
  access_token: "your_token"   # Regenerate daily

capital:
  total: 500000                # ₹5 lakh
  max_deploy_pct: 0.40

risk:
  daily_loss_limit: 5000
  weekly_loss_limit: 15000
```

### 3. Run in paper mode first (no real money)

```bash
python main.py --mode paper --strategy short_straddle
```

### 4. Go live only after thorough paper testing

```bash
python main.py --mode live --strategy short_straddle
```

---

## Strategies

| Strategy | Description | Win Rate | Risk Level |
|---|---|---|---|
| `short_straddle` | Sell ATM CE + PE, theta decay | ~70% | High (unlimited risk) |
| `iron_condor` | Sell strangle + buy wings | ~65% | Medium (defined risk) |

### Adding a custom strategy

```python
# strategies/my_strategy.py
from strategies.base import BaseStrategy
from core.risk_engine import OrderSignal

class MyStrategy(BaseStrategy):
    name = "my_strategy"

    def generate_signals(self, position_tracker):
        # Your logic here
        # Return list of OrderSignal objects
        return []
```

Then register it in `strategies/factory.py`:
```python
from strategies.my_strategy import MyStrategy
_REGISTRY["my_strategy"] = MyStrategy
```

---

## Broker Setup

### Zerodha (Kite Connect) — Recommended for F&O

1. Subscribe at https://developers.kite.trade (₹2,000/month)
2. Create an app, get `api_key` and `api_secret`
3. **Daily**: Generate access token via the login URL:
   ```
   https://kite.trade/connect/login?api_key=YOUR_KEY&v=3
   ```
4. Exchange `request_token` for `access_token`:
   ```python
   from kiteconnect import KiteConnect
   kite = KiteConnect(api_key="YOUR_KEY")
   data = kite.generate_session("REQUEST_TOKEN", api_secret="YOUR_SECRET")
   print(data["access_token"])  # Save this to config
   ```

### Angel Broking SmartAPI — Free

```python
# pip install smartapi-python
from SmartApi import SmartConnect
obj = SmartConnect(api_key="YOUR_KEY")
data = obj.generateSession("CLIENT_ID", "PASSWORD", pyotp.TOTP("TOTP_SECRET").now())
```

### Dhan / Upstox / Fyers

See their respective developer docs — all follow a similar OAuth flow.
Create a stub in `brokers/dhan.py` following the `PaperBroker` interface.

---

## Risk Management

The risk engine enforces these rules **before every order**:

| Rule | Default | Config Key |
|---|---|---|
| Daily loss limit | ₹5,000 | `risk.daily_loss_limit` |
| Weekly loss limit | ₹15,000 | `risk.weekly_loss_limit` |
| Max capital deployed | 40% | `capital.max_deploy_pct` |
| Max lots per symbol | 10 | `risk.max_lots_per_symbol` |
| Max open positions | 4 | `risk.max_open_positions` |
| Block if VIX > | 25 | `risk.vix_block_above` |
| No entry before | 9:30 AM | `timing.entry_start` |
| No new entry after | 3:00 PM | `timing.no_new_entry_after` |
| Force square-off at | 3:20 PM | `timing.square_off_time` |

---

## Telegram Alerts

1. Create a bot: message `@BotFather` → `/newbot`
2. Copy token to `config.notifications.telegram_bot_token`
3. Start your bot, then visit:
   `https://api.telegram.org/bot<TOKEN>/getUpdates`
   to find your `chat_id`
4. Set `config.notifications.telegram_chat_id`

You'll receive alerts for entries, exits, SL hits, and daily limit breaches.

---

## ⚠️ Important Disclaimers

- **This bot does NOT guarantee profits.** F&O trading involves substantial risk of loss.
- **Short straddle / strangle strategies have theoretically unlimited risk.** Use the iron condor for defined risk.
- **Always paper trade for at least 4–8 weeks** before going live.
- **Never deploy capital you cannot afford to lose.**
- Consult a SEBI-registered investment advisor before trading with real money.
- The author is not responsible for any financial losses.

---

## SEBI Compliance Notes

- You must be registered with your broker as a trading client.
- Algorithmic trading is regulated by SEBI. Ensure your broker has approved your API usage.
- Zerodha, Angel, Upstox, and Dhan explicitly allow API-based trading for retail clients.
- Do not exceed the order rate limits set by your broker API (typically 3–10 orders/second).
