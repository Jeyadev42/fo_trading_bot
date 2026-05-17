"""strategies/base.py"""
from abc import ABC, abstractmethod
from typing import List
from core.risk_engine import OrderSignal
from core.position_tracker import PositionTracker


class BaseStrategy(ABC):
    name: str = "base"

    def __init__(self, config: dict, broker):
        self.config = config
        self.broker = broker

    @abstractmethod
    def generate_signals(self, position_tracker: PositionTracker) -> List[OrderSignal]:
        """Return a list of OrderSignal objects. Empty list = no trade."""
        ...
