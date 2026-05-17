"""config/settings.py — Load and validate YAML config."""

import os
import yaml
from pathlib import Path


def load_config(path: str = "config/settings.yaml") -> dict:
    cfg_path = Path(path)
    if not cfg_path.exists():
        raise FileNotFoundError(f"Config not found: {path}")

    with open(cfg_path) as f:
        config = yaml.safe_load(f)

    # Allow env-var overrides for secrets (useful in CI / Docker)
    if os.getenv("BROKER_API_KEY"):
        config["broker"]["api_key"] = os.environ["BROKER_API_KEY"]
    if os.getenv("BROKER_API_SECRET"):
        config["broker"]["api_secret"] = os.environ["BROKER_API_SECRET"]
    if os.getenv("BROKER_ACCESS_TOKEN"):
        config["broker"]["access_token"] = os.environ["BROKER_ACCESS_TOKEN"]
    if os.getenv("TELEGRAM_BOT_TOKEN"):
        config["notifications"]["telegram_bot_token"] = os.environ["TELEGRAM_BOT_TOKEN"]
    if os.getenv("TELEGRAM_CHAT_ID"):
        config["notifications"]["telegram_chat_id"] = os.environ["TELEGRAM_CHAT_ID"]

    _validate(config)
    return config


def _validate(config: dict):
    required_paths = [
        ("broker", "name"),
        ("capital", "total"),
        ("risk", "daily_loss_limit"),
        ("strategy", "name"),
    ]
    for section, key in required_paths:
        if section not in config or key not in config[section]:
            raise ValueError(f"Missing config: [{section}].{key}")

    cap = config["capital"]["total"]
    if cap < 100_000:
        raise ValueError("Minimum capital ₹1,00,000 recommended for F&O")
