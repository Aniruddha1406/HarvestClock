"""Load the frozen West Bengal demonstration fixtures into a repository."""
from __future__ import annotations

import json
from pathlib import Path

from ..models import v1 as dto
from ..observability import log_event
from .errors import NotFound
from .repository import FarmRepository

FIXTURES = Path(__file__).resolve().parents[3] / "contracts" / "fixtures"


def load_fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def seed_demo(repo: FarmRepository) -> None:
    """Insert the labelled demo farm, markets, plan and simulation when they are absent."""
    farm = dto.Farm.model_validate(load_fixture("get_farm.response.json"))
    try:
        repo.get_farm(farm.id)
    except NotFound:
        repo.insert_farm(farm)
        log_event("demo.farm_seeded", farm_id=farm.id, source="demo")

    markets = dto.Markets.model_validate(load_fixture("get_markets.response.json"))
    try:
        repo.get_markets(markets.farm_id)
    except NotFound:
        repo.insert_markets(markets)
        log_event("demo.markets_seeded", farm_id=markets.farm_id, source="demo")

    plan = dto.HarvestPlan.model_validate(load_fixture("get_plan.response.json"))
    try:
        repo.get_plan(plan.id)
    except NotFound:
        repo.insert_plan(plan)
        log_event("demo.plan_seeded", plan_id=plan.id, source="demo")

    simulation = dto.Simulation.model_validate(load_fixture("simulate.response.json"))
    repo.insert_simulation(simulation)


def restore_demo(repo: FarmRepository) -> None:
    """Replace the demo farm and its plans with the checked-in fixtures."""
    farm = dto.Farm.model_validate(load_fixture("get_farm.response.json"))
    repo.wipe_farm(farm.id)
    seed_demo(repo)
