"""Internal Waste Journal types. These records are independent of farm inventory."""
from datetime import date
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from .v1 import DTO, Id

MaterialText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
WasteOutcome = Literal["undecided", "exploring", "reused", "sold_or_collected", "discarded"]
WasteCondition = Literal["unknown", "no_known_concerns", "concern"]
PortionKg = Annotated[float, Field(strict=True, ge=0, le=1_000_000_000, multiple_of=0.001)]


class WasteSplitPlan(DTO):
    sale_kg: PortionKg
    compost_kg: PortionKg
    compost_confirmed: bool = False


class WasteSplitActuals(DTO):
    sold_kg: PortionKg
    composted_kg: PortionKg


class WasteSplit(WasteSplitPlan, WasteSplitActuals):
    pass


class WasteConditionUpdate(DTO):
    condition: WasteCondition
    notes: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] = ""


class WasteEntryInput(WasteConditionUpdate):
    material: MaterialText
    category: MaterialText
    quantity_kg: Annotated[float, Field(strict=True, ge=0.001, le=1_000_000_000, multiple_of=0.001)]
    recorded_on: date
    condition: WasteCondition = "unknown"
    outcome: WasteOutcome


class WasteEntry(WasteEntryInput):
    id: Id
    farm_id: Id
    split: WasteSplit | None = None


class WasteOutcomeUpdate(DTO):
    outcome: WasteOutcome
