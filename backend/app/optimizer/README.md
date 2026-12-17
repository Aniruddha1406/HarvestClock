# HarvestClock daily optimizer

Install the backend requirements and this directory's requirements.txt in the same Python 3.12 environment. From the repository root, run `python -m pytest -q backend/app/optimizer`. Import `solve` from backend.app.optimizer.scheduler and pass a validated Farm, Markets and OptimizeRequest. Pass a Tariff to override the demo handling rates or set expected weather losses. Dates are inclusive Asia/Kolkata calendar days.

## Model

For crop c, market m and day t, H is harvested kg, S is sold kg, I is closing inventory kg, W is assigned workers and T is market trips. All are nonnegative integers.

- Sum of H per lot is at most its available kg. With require_full_harvest=True it equals the lot quantity. H is zero outside its window.
- W equals ceil(H / worker productivity). Daily worker assignments fit the shared workforce.
- I today equals I yesterday plus H minus total S for the crop. Opening and final stocks are zero. Combined overnight inventory fits the shared store.
- Each S fits the dated crop and market demand. Missing quotes permit zero sales. Total daily dispatch fits the farm's daily truck capacity. Each market's trips equal ceil(its combined load / payload).
- Revenue is the sum of S times quoted paise/kg. Cash expenses comprise harvest charges, per-kg transport, per-trip dispatch charges and storage charged on closing stock each night. Total cash expenses fit the operating budget.
- Maximize revenue less cash expenses and expected weather losses. Weather loss equals harvested kg times a supplied crop/day penalty in paise/kg. It reduces estimated return without using cash or physically destroying stock.

## Results and assumptions

SolverResult contains CP-SAT status, solver wall time in seconds, daily decisions, unharvested kg by crop and amounts_paise. Its cost total includes weather loss. Optimal certifies the best value for these inputs. Feasible means an incumbent exists without proof of optimality. Infeasible means the solver proved the constraints incompatible. Unknown means it found no reportable solution within its limits. The latter two return empty schedules and null financials. Invalid models or inconsistent identifiers raise input errors. Totals use evaluated integer expressions.

Fixture handling is 300 paise/kg. Its split into 200 for picking and 100 for freight is illustrative. The default fixed trip fee and weather penalty are zero. Payload defaults to daily truck capacity. Multiple market stops incur distinct trips, with no separate driver-hours or trip-count limit. Worker assignments use whole worker-days dedicated to one lot. The baseline permits unsold crops to remain in the field. Initial inventory, spoilage, shelf life, salvage and price uncertainty require further inputs.

The day-level variables and constraints are in constraints.py. Add age-indexed carryover buckets at the inventory balance for shelf life or spoilage. Daily resource bounds can use dated disruption overrides. Harvest-day to sale-day tracing and allocation of shared transport charges to v1 API rows need an explicit attribution policy before API integration. Simulator scenarios independently require the entire chosen lot to be picked and sold on the specified days, using the same model and cost terms.

## Verified demonstration

Six optimizer tests and twenty existing contract tests passed. A hand-checked five-kg example earns 84 paise and incurs 29 paise of cost including weather loss. Its optimal net is 55 paise. Simulation returns match all three frozen tomato examples.

A full-harvest run for 19–30 December 2026 proved an optimum in about 0.035 seconds of solver wall time on the development machine. All 4,900 kg sold. Synthetic revenue was 18,070,000 paise, costs 1,470,000 paise and net 16,600,000 paise. No overnight storage was needed. Timing is machine-dependent and equivalent schedules may differ.
