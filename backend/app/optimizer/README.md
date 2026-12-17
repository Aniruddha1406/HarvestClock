# HarvestClock daily optimizer

## Decision simulator

`simulator.simulate(farm, markets, request, assumptions=..., tariff=...)` runs three whole-farm plans from the same snapshot. The selected lot must be picked in full on its strategy date, and its surviving kg must sell to the chosen market on the strategy sale date. Every other lot remains optional and can move between days and markets. The default horizon includes the last crop window and comparison date. Pass `through` to specify another common end date.

Set waiting duration using `request.compare_day`. Set dated price overrides, available workers and the overnight storage rate with `SimulationAssumptions`. Set per-kg and per-trip freight, dated weather losses, and spoilage with `Tariff`. Prices override existing quotes only. Crop risk indicators describe supplied assumptions, with no observed-weather claim.

The returned `Comparison` maps strategy names to independently validated solver results. `other_crop_changes` reports signed daily differences from `reference_strategy` (harvest now when available). A missing comparison is distinct from an empty change list. Call `to_v1()` for the shared Simulation DTO when all strategies have an incumbent. The frozen contract requires three numeric return objects. For a partial comparison keep the rich result and its conflicts; conversion raises a descriptive error.

Call `scheduler.solve(farm, markets, request, tariff=Tariff(), require_full_harvest=False, time_limit_seconds=10, random_seed=0)` with frozen v1 DTOs. Install the backend and optimizer requirements, then run `python -m pytest -q backend/app/optimizer`. All dates are inclusive Asia/Kolkata calendar dates. Quantities are whole kilograms and money is integer paise.

The scheduler maximizes sales minus variable picking, variable freight, fixed market trips, nightly storage and an optional economic weather penalty. Each worker spends one whole day on one crop. Loads share trips within a destination. Workers, truck capacity, trip limit, storage and budget are shared across crops. Missing dated quotes permit zero sales. The budget covers cash costs only.

## Optional assumptions on Tariff

| Setting | Meaning |
| --- | --- |
| payload_kg, max_trips_per_day | Per-trip payload and shared daily trip cap. Defaults are the farm's daily truck capacity and no separate trip cap. |
| storage_incompatible | Crop IDs restricted to same-day dispatch. |
| shelf_life_days | Valid sale days by crop including picking day. One permits same-day sale only. Default lasts through the horizon. |
| weather_yield_loss_pct | Percent lost at harvest, keyed by (crop ID, date). |
| overnight_spoilage_pct | Percent lost per stored night by crop. |
| weather_paise_per_harvested_kg | Optional additional economic penalty. Physical losses already reduce revenue, so use only for a separate loss. |

Physical loss rates default to zero. Surviving kg round down per batch at each step. Each batch keeps its harvest date. Its sale and closing stock exactly exhaust surviving kg. The model prevents carrying a batch past its last sale date. Opening and final stocks are zero. No initial stock, intentional disposal, salvage value or verified agronomic loss rates are assumed. Full harvest requires all surviving produce to find buyers. The fixture's illustrative handling cost splits into 200 paise/kg for harvest and 100 for freight.

## Reading a result

Each day reports harvest, workers, market/crop sales, closing kg, trip counts, total storage and transport used, plus weather and spoilage losses in kg. The sparse batch ledger maps (crop ID, harvest date) to (sold kg, closing kg). Saleable kg of the same crop are interchangeable among destinations on one day. Unsold means harvested minus sold and excludes unharvested produce. Operating costs separate fixed dispatch from variable freight. Estimated net also deducts the configured monetary weather penalty.

A single search worker and explicit seed control search. A wall-time cutoff can change which incumbent is found across machines. Optimal certifies the best objective for the supplied assumptions. Feasible reports an incumbent and its upper bound without proof. Unknown returns no allocation and a conservative gross-revenue bound. Infeasible returns no allocation, a sufficient (possibly nonminimal) set of conflicting full-harvest requirements, and detectable labour or budget shortfalls. Runtime is solver wall time. Every incumbent passes a separate integer replay of resource usage, batch movements, demand, budget and accounting before return.

The ten optimizer tests include competing crops, zero capacities, demand and budget bottlenecks, expiry, compatibility, shared trips, deliberate output corruption and the six-crop 4,900 kg demo. A five-kg loss example yields four kg after weather, then three after overnight spoilage. Revenue of 60 paise minus storage of eight gives 52 paise net.
