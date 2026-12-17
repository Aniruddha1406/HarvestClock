"""Price an entire selected lot independently under each scenario's constraints."""
from ..models.v1 import Farm, Markets, OptimizeRequest, SimulateRequest
from .profit import Tariff
from .scheduler import SolverResult, solve


def simulate(farm: Farm, markets: Markets, request: SimulateRequest, *,
             tariff: Tariff | None = None) -> dict[str, SolverResult]:
    if request.farm_id != farm.id or markets.farm_id != farm.id:
        raise ValueError("Mismatched farm IDs")
    crop = next((c for c in farm.crops if c.id == request.crop_id), None)
    market = next((m for m in markets.markets if m.id == request.market_id), None)
    if crop is None or market is None:
        raise ValueError("Unknown crop or market")
    policy = tariff or Tariff()
    policy = policy.model_copy(update={"weather_paise_per_harvested_kg": {
        key: rate for key, rate in policy.weather_paise_per_harvested_kg.items() if key[0] == crop.id
    }})
    results = {}
    now, later = request.as_of, request.compare_day
    for name, pick, sell in [("harvest_now", now, now), ("wait", later, later), ("store", now, later)]:
        quotes = [q for q in market.quotes if q.crop_id == crop.id and q.day == sell]
        # Intersect the forced picking day with the real window. No eligible
        # harvest day in this horizon makes the full-lot scenario infeasible.
        lot = crop.model_copy(update={"window_start": pick, "window_end": pick}) if (
            crop.window_start <= pick <= crop.window_end
        ) else crop
        offer = market.model_copy(update={"quotes": quotes})
        horizon = OptimizeRequest(farm_id=farm.id, as_of=pick, through=sell)
        if not crop.window_start <= pick <= crop.window_end:
            horizon = horizon.model_copy(update={"through": pick})
        results[name] = solve(farm.model_copy(update={"crops": [lot]}),
                              markets.model_copy(update={"markets": [offer] if quotes else []}),
                              horizon, tariff=policy, require_full_harvest=True)
    return results
