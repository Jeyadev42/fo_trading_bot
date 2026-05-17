"""
F&O Trading Bot — NSE India
Entry point. Run with: python main.py --mode paper
"""

import argparse
import logging
import signal
import sys
from datetime import datetime

from core.engine import TradingEngine
from core.logger import setup_logger
from config.settings import load_config


def parse_args():
    p = argparse.ArgumentParser(description="NSE F&O Trading Bot")
    p.add_argument(
        "--mode",
        choices=["paper", "live"],
        default="paper",
        help="paper = simulate orders, live = real broker orders",
    )
    p.add_argument("--config", default="config/settings.yaml", help="Config file path")
    p.add_argument("--strategy", default="short_straddle", help="Strategy to run")
    p.add_argument("--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING"])
    return p.parse_args()


def main():
    args = parse_args()
    logger = setup_logger("main", args.log_level)
    logger.info("=" * 60)
    logger.info(f"NSE F&O Trading Bot starting — mode={args.mode.upper()}")
    logger.info(f"Strategy: {args.strategy}")
    logger.info(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info("=" * 60)

    config = load_config(args.config)

    engine = TradingEngine(
        config=config,
        mode=args.mode,
        strategy_name=args.strategy,
        log_level=args.log_level,
    )

    # Graceful shutdown on Ctrl+C or SIGTERM
    def shutdown(signum, frame):
        logger.info("Shutdown signal received — squaring off and exiting…")
        engine.shutdown()
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    engine.run()


if __name__ == "__main__":
    main()
