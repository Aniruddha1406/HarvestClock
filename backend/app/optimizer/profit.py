"""Integer-paise accounting shared by model building and solution reporting."""
from datetime import date
from typing import Annotated
from ortools.sat.python import cp_model
from pydantic import Field
from ..models.v1 import DTO, Amount, Positive


class Tariff(DTO):
    # Demonstration split of the fixture's combined 300 paise/kg handling charge.
    harvest_paise_per_kg: Amount = 200
    transport_paise_per_kg: Amount = 100
    dispatch_paise_per_trip: Amount = 0
    payload_kg: Positive | None = None
    max_trips_per_day: Amount | None = None
    storage_incompatible: frozenset[str] = frozenset()
    shelf_life_days: dict[str, Positive] = Field(default_factory=dict)
    overnight_spoilage_pct: dict[str, Annotated[int, Field(strict=True, ge=0, le=100)]] = Field(default_factory=dict)
    weather_yield_loss_pct: dict[tuple[str, date], Annotated[int, Field(strict=True, ge=0, le=100)]] = Field(default_factory=dict)
    weather_paise_per_harvested_kg: dict[tuple[str, date], Amount] = Field(default_factory=dict)


def rate_charge(quantity, rate):
    """Keep zero coefficients as plain integers for constant-only objectives."""
    return quantity * rate if rate else 0


def transport_charge(quantity, trips, tariff: Tariff):
    return (rate_charge(quantity, tariff.transport_paise_per_kg)
            + rate_charge(trips, tariff.dispatch_paise_per_trip))


def sales_revenue(quantity, price_paise_per_kg):
    return rate_charge(quantity, price_paise_per_kg)


def financial_terms(quantity, stored, shipped, trips, revenue,
                    storage_rate, weather_loss, tariff):
    return {
        "revenue": revenue,
        "harvest": rate_charge(quantity, tariff.harvest_paise_per_kg),
        "transport": transport_charge(shipped, trips, tariff),
        "storage": rate_charge(stored, storage_rate),
        "weather": weather_loss,
    }


def cash_cost(terms):
    costs = [terms["harvest"], terms["transport"], terms["storage"]]
    if all(isinstance(value, int) for value in costs):
        return sum(costs)
    return cp_model.LinearExpr.sum(costs)


def net_return(terms):
    values = [terms["revenue"], cash_cost(terms), terms["weather"]]
    if all(isinstance(value, int) for value in values):
        return values[0] - values[1] - values[2]
    return cp_model.LinearExpr.weighted_sum(values, [1, -1, -1])
