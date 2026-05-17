"""brokers/factory.py"""
import logging

logger = logging.getLogger("broker.factory")


def get_broker(config: dict, mode: str):
    broker_name = config["broker"]["name"]

    if mode == "paper":
        from brokers.paper import PaperBroker
        logger.info("Using PaperBroker (simulation mode).")
        return PaperBroker(config["broker"], mode)

    # Live mode
    if broker_name == "zerodha":
        from brokers.zerodha import ZerodhaBroker
        return ZerodhaBroker(config["broker"], mode)
    elif broker_name == "angel":
        from brokers.angel import AngelBroker
        return AngelBroker(config["broker"], mode)
    elif broker_name == "upstox":
        from brokers.upstox import UpstoxBroker
        return UpstoxBroker(config["broker"], mode)
    elif broker_name == "dhan":
        from brokers.dhan import DhanBroker
        return DhanBroker(config["broker"], mode)
    elif broker_name == "fyers":
        from brokers.fyers import FyersBroker
        return FyersBroker(config["broker"], mode)
    else:
        raise ValueError(f"Unsupported broker: '{broker_name}'. "
                         f"Choose from: zerodha, angel, upstox, dhan, fyers")
