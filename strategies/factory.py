"""strategies/factory.py"""
from strategies.short_straddle import ShortStraddleStrategy
from strategies.iron_condor import IronCondorStrategy


_REGISTRY = {
    "short_straddle": ShortStraddleStrategy,
    "iron_condor": IronCondorStrategy,
}


def get_strategy(name: str, config: dict, broker):
    cls = _REGISTRY.get(name)
    if not cls:
        raise ValueError(f"Unknown strategy: '{name}'. Available: {list(_REGISTRY)}")
    return cls(config, broker)
