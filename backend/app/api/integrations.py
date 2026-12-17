"""Registration points for the optimizer (A4) and intelligence (A5) modules.

The API persists their results. It does not schedule harvests or call a model.
When neither module is registered, those routes stay at the contract stub status.
"""
from __future__ import annotations

from typing import Protocol

from ..models import v1 as dto


class OptimizerPort(Protocol):
    def optimize(
        self,
        request: dto.OptimizeRequest,
        farm: dto.Farm,
        markets: dto.Markets,
    ) -> dto.OptimizationResult: ...

    def simulate(
        self,
        request: dto.SimulateRequest,
        farm: dto.Farm,
        markets: dto.Markets,
    ) -> dto.Simulation: ...

    def replan(
        self,
        request: dto.ReplanRequest,
        farm: dto.Farm,
        markets: dto.Markets,
        current: dto.HarvestPlan,
    ) -> dto.OptimizationResult: ...


class IntelligencePort(Protocol):
    def forecast(self, farm: dto.Farm) -> dto.WeatherForecast: ...

    def explain(self, farm_id: str, message: str, language: str) -> dto.AIExplanation: ...


_optimizer: OptimizerPort | None = None
_intelligence: IntelligencePort | None = None


def register_optimizer(optimizer: OptimizerPort | None) -> None:
    global _optimizer
    _optimizer = optimizer


def current_optimizer() -> OptimizerPort | None:
    return _optimizer


def register_intelligence(intelligence: IntelligencePort | None) -> None:
    global _intelligence
    _intelligence = intelligence


def current_intelligence() -> IntelligencePort | None:
    return _intelligence
