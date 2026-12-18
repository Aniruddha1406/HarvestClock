"""Public v1 wire models. All dates use the farm's local calendar."""
from datetime import date
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

Id = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")]
Text = Annotated[str, Field(min_length=1, max_length=2000)]
Amount = Annotated[int, Field(strict=True, ge=0, le=9007199254740991)]
Positive = Annotated[int, Field(strict=True, gt=0, le=9007199254740991)]
Net = Annotated[int, Field(strict=True, ge=-9007199254740991, le=9007199254740991)]
Source = Literal["demo", "live"]


class DTO(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Storage(DTO):
    capacity_kg: Amount
    cost_paise_per_kg_day: Amount


class Resource(DTO):
    workers: Amount
    truck_kg_per_day: Amount
    storage: Storage
    operating_budget_paise: Amount


class CropInput(DTO):
    name: Text
    quantity_kg: Positive
    window_start: date
    window_end: date
    kg_per_worker_day: Positive
    source: Source

    @model_validator(mode="after")
    def ordered(self) -> Self:
        if self.window_end < self.window_start:
            raise ValueError("Reversed harvest window")
        return self


class Crop(CropInput):
    id: Id


class FarmInput(DTO):
    name: Text
    state: Text
    district: Text
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    timezone: Literal["Asia/Kolkata"]
    currency: Literal["INR"]
    resources: Resource
    source: Source


class Farm(FarmInput):
    id: Id
    crops: list[Crop]


class Quote(DTO):
    crop_id: Id
    day: date
    price_paise_per_kg: Amount
    demand_kg: Amount


class Market(DTO):
    id: Id
    name: Text
    quotes: list[Quote] = Field(min_length=1)
    source: Source


class Markets(DTO):
    farm_id: Id
    as_of: date
    markets: list[Market]


class WeatherDay(DTO):
    day: date
    min_temp_c: float
    rain_mm: float = Field(ge=0)
    frost_risk_pct: int = Field(ge=0, le=100)


class WeatherForecast(DTO):
    farm_id: Id
    as_of: date
    source: Source
    days: list[WeatherDay]


class AIExplanation(DTO):
    summary: Text
    reasons: list[Text] = Field(min_length=1)
    assumptions: list[Text]
    generator: Literal["demo", "rules", "bedrock"]


class Returns(DTO):
    revenue_paise: Amount
    cost_paise: Amount
    net_paise: Net

    @model_validator(mode="after")
    def balanced(self) -> Self:
        if self.net_paise != self.revenue_paise - self.cost_paise:
            raise ValueError("Inconsistent net return")
        return self


class Allocation(Returns):
    crop_id: Id
    market_id: Id
    harvest_day: date
    sale_day: date
    quantity_kg: Positive
    workers: Positive

    @model_validator(mode="after")
    def ordered(self) -> Self:
        if self.sale_day < self.harvest_day:
            raise ValueError("Sale before harvest")
        return self


class HarvestPlan(DTO):
    id: Id
    farm_id: Id
    status: Literal["draft", "approved"]
    allocations: list[Allocation]
    totals: Returns
    source: Source


class OptimizeRequest(DTO):
    farm_id: Id
    as_of: date
    through: date

    @model_validator(mode="after")
    def ordered(self) -> Self:
        if self.through < self.as_of:
            raise ValueError("Reversed planning horizon")
        return self


class OptimizationResult(DTO):
    baseline_net_paise: int | None = None
    loss_avoided_paise: int | None = None
    plan: HarvestPlan
    explanation: AIExplanation
    warnings: list[Text]


class SimulateRequest(DTO):
    farm_id: Id
    crop_id: Id
    market_id: Id
    as_of: date
    compare_day: date
    scenario_quantity_kg: Positive | None = None
    expected_price_paise_per_kg: Amount | None = None
    transportation_cost_paise_per_kg: Amount | None = None
    storage_cost_paise_per_kg_night: Amount | None = None
    weather_loss_pct: int | None = Field(default=None, ge=0, le=100)
    labour_availability: Amount | None = None

    @model_validator(mode="after")
    def ordered(self) -> Self:
        if self.compare_day <= self.as_of:
            raise ValueError("Choose a later comparison day")
        return self


class FeasibleStrategy(Returns):
    status: Literal["feasible"]


class InfeasibleStrategy(DTO):
    status: Literal["infeasible"]
    reason: Text


StrategyResult = Annotated[FeasibleStrategy | InfeasibleStrategy, Field(discriminator="status")]


class Simulation(DTO):
    request: SimulateRequest
    harvest_now: StrategyResult
    wait: StrategyResult
    store: StrategyResult
    explanation: AIExplanation
    source: Source


class CrisisEvent(DTO):
    kind: Literal["frost", "heavy_rain", "worker_shortage", "truck_loss", "storage_loss"]
    day: date
    affected_crop_ids: list[Id]
    unavailable_pct: int = Field(ge=1, le=100)


class ReplanRequest(OptimizeRequest):
    plan_id: Id
    event: CrisisEvent

    @model_validator(mode="after")
    def within_horizon(self) -> Self:
        if not self.as_of <= self.event.day <= self.through:
            raise ValueError("Event outside horizon")
        return self


class Approval(DTO):
    farm_id: Id


class ChatRequest(DTO):
    farm_id: Id
    message: Text
    language: Text


class Health(DTO):
    status: Literal["ok"]
    version: Literal["v1"]
