import { useState, type FormEvent } from "react"
import { Link } from "react-router-dom"
import { AlertTriangle, Loader2, RotateCcw, SlidersHorizontal } from "lucide-react"
import { Card, Empty, Field } from "../components/shared"
import { Button } from "../components/ui/button"
import { Reveal } from "../components/visuals"
import { SimulationResults } from "../features/simulation/SimulationResults"
import { validateSimulationInputs } from "../features/simulation/validation"
import "../features/simulation/simulation.css"
import {
  dateLabel,
  money,
  type Crop,
  type DataMode,
  type HarvestPlan,
  type Markets,
  type Resource,
  type SimulateRequest,
  type Simulation,
} from "../services/api"

function pickDefaultCrop(crops: Crop[]): Crop | undefined {
  return crops.find(c => c.quantity_kg <= 1000) ?? crops[0]
}

function nextDayIso(dayIso: string): string {
  const day = new Date(dayIso + "T00:00:00Z")
  day.setUTCDate(day.getUTCDate() + 1)
  return day.toISOString().slice(0, 10)
}

export function SimulatorPage({
  mode,
  source,
  farmId,
  crops,
  resources,
  markets,
  today,
  activePlan = null,
  planStale = false,
  onSimulate,
}: {
  mode: DataMode
  source: Crop["source"]
  farmId: string
  crops: Crop[]
  resources?: Resource
  markets: Markets | null
  today: string
  activePlan?: HarvestPlan | null
  planStale?: boolean
  onSimulate: (req: SimulateRequest) => Promise<Simulation>
}) {
  const syncedPlan = activePlan?.farm_id === farmId ? activePlan : null
  const firstAlloc = syncedPlan?.allocations.find(
    a => crops.some(c => c.id === a.crop_id) && (!markets?.markets.length || markets.markets.some(m => m.id === a.market_id)),
  )
  const defaultCrop =
    (firstAlloc && crops.find(c => c.id === firstAlloc.crop_id)) || pickDefaultCrop(crops)
  const [cropId, setCropId] = useState(defaultCrop?.id ?? "")
  const [marketId, setMarketId] = useState(firstAlloc?.market_id ?? markets?.markets[0]?.id ?? "")
  const [asOf, setAsOf] = useState(firstAlloc?.harvest_day ?? defaultCrop?.window_start ?? today)
  const [compareDay, setCompareDay] = useState(() => {
    if (firstAlloc && firstAlloc.sale_day > firstAlloc.harvest_day) return firstAlloc.sale_day
    return nextDayIso(firstAlloc?.harvest_day ?? defaultCrop?.window_start ?? today)
  })
  const [quantity, setQuantity] = useState("")
  const [price, setPrice] = useState("")
  const [workers, setWorkers] = useState("")
  const [storage, setStorage] = useState("")
  const [loss, setLoss] = useState("")
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<Simulation | null>(null)
  const [lastUpdated, setLastUpdated] = useState<string | null>(null)

  const selectedCrop = crops.find(c => c.id === cropId) ?? defaultCrop
  const selectedCropId = selectedCrop?.id ?? ""
  const selectedMarket =
    markets?.markets.find(m => m.id === marketId) ?? markets?.markets[0]
  const selectedMarketId = selectedMarket?.id ?? ""

  const validation = validateSimulationInputs({
    crop: selectedCrop,
    market: selectedMarket,
    resources,
    asOf,
    compareDay,
    quantityStr: quantity,
    priceStr: price,
    storageStr: storage,
    lossStr: loss,
    workersStr: workers,
  })

  function selectCrop(id: string) {
    setCropId(id)
    setQuantity("")
    const crop = crops.find(item => item.id === id)
    if (!crop) return
    const match = markets?.markets.find(m => m.quotes.some(q => q.crop_id === id))
    if (match) setMarketId(match.id)
    setAsOf(crop.window_start)
    setCompareDay(nextDayIso(crop.window_start))
    setResult(null)
    setError(null)
  }

  function applyPlanAllocation(index: number) {
    const alloc = syncedPlan?.allocations[index]
    if (!alloc) return
    setCropId(alloc.crop_id)
    setMarketId(alloc.market_id)
    setAsOf(alloc.harvest_day)
    setCompareDay(alloc.sale_day > alloc.harvest_day ? alloc.sale_day : nextDayIso(alloc.harvest_day))
    setQuantity(String(alloc.quantity_kg))
    setResult(null)
    setError(null)
  }

  function resetInputs() {
    setQuantity("")
    setPrice("")
    setWorkers("")
    setStorage("")
    setLoss("")
    setResult(null)
    setError(null)
    if (selectedCrop) {
      setAsOf(selectedCrop.window_start)
      setCompareDay(nextDayIso(selectedCrop.window_start))
    }
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    if (!selectedCropId || !selectedMarketId) return
    if (validation.blockingErrors.length > 0) {
      setError(validation.blockingErrors[0])
      return
    }
    setLoading(true)
    setError(null)
    setResult(null)
    try {
      const sim = await onSimulate({
        farm_id: farmId,
        crop_id: selectedCropId,
        market_id: selectedMarketId,
        as_of: asOf,
        compare_day: compareDay,
        scenario_quantity_kg: quantity === "" ? null : Number(quantity),
        expected_price_paise_per_kg: price === "" ? null : Math.round(Number(price) * 100),
        labour_availability: workers === "" ? null : Number(workers),
        storage_cost_paise_per_kg_night: storage === "" ? null : Math.round(Number(storage) * 100),
        weather_loss_pct: loss === "" ? null : Number(loss),
      })
      setResult(sim)
      setLastUpdated(
        new Date().toLocaleTimeString("en-IN", {
          hour: "2-digit",
          minute: "2-digit",
          second: "2-digit",
        }),
      )
    } catch (err) {
      setError(err instanceof Error ? err.message : "Simulation request failed.")
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="page-stack simulator">
      <Reveal className="page-heading">
        <div>
          <p className="eyebrow">
            <span className="status-dot" /> {source === "demo" ? "SAMPLE DEMONSTRATION DATA" : "REAL DATA MODE"}
          </p>
          <h1>Harvest Simulator</h1>
          <p className="muted">
            Compare Harvest Now, Wait, or Harvest &amp; Store to see which option earns more with your workers, truck, and cold storage.
            {lastUpdated && <> · Updated {lastUpdated}</>}
          </p>
        </div>
      </Reveal>

      {mode !== "demo" && syncedPlan && (
        <div className="notice" role="status">
          <span>
            Synced with active plan <strong>{syncedPlan.id}</strong> ({syncedPlan.status}) ·{" "}
            {money(syncedPlan.totals.net_paise)} net · {syncedPlan.allocations.length} scheduled lot(s)
            {planStale && " · Stale — regenerate plan after farm edits"}
            {" · "}
            <Link to="/app/calendar">Open Harvest Calendar</Link>
          </span>
        </div>
      )}

      {mode === "demo" ? (
        <Card>
          <Empty title="Switch to Real Data Mode to run simulations">
            <p>Demo Mode uses static reference fixtures. Switch to Real Data Mode in the top bar to query the simulator.</p>
          </Empty>
        </Card>
      ) : !crops.length || !markets?.markets.length ? (
        <Card>
          <Empty title="Crops and markets required">
            <p>Add at least one crop lot on My Farm and ensure market quotes are loaded before running a simulation.</p>
          </Empty>
        </Card>
      ) : (
        <div className="sim-layout">
          <Card title="Set up your scenario">
            <form
              onChange={() => {
                setResult(null)
                setError(null)
              }}
              onSubmit={e => void handleSubmit(e)}
              className="sim-form"
            >
              <fieldset className="sim-group">
                <legend>1. Crop, market &amp; dates</legend>
                {syncedPlan && syncedPlan.allocations.length > 0 && (
                  <Field label="Load lot from active Harvest Calendar plan">
                    <select
                      defaultValue=""
                      onChange={e => {
                        if (e.target.value !== "") applyPlanAllocation(Number(e.target.value))
                      }}
                    >
                      <option value="">Choose a scheduled lot…</option>
                      {syncedPlan.allocations.map((alloc, idx) => {
                        const labelCrop = crops.find(c => c.id === alloc.crop_id)?.name ?? alloc.crop_id
                        const labelMkt = markets?.markets.find(m => m.id === alloc.market_id)?.name ?? alloc.market_id
                        return (
                          <option key={`${alloc.crop_id}-${alloc.market_id}-${alloc.harvest_day}-${idx}`} value={idx}>
                            {labelCrop} · {alloc.quantity_kg.toLocaleString("en-IN")} kg · {dateLabel(alloc.harvest_day)} → {labelMkt}
                          </option>
                        )
                      })}
                    </select>
                  </Field>
                )}
                <div className="sim-grid-2">
                  <Field label="Crop lot">
                    <select value={selectedCropId} onChange={e => selectCrop(e.target.value)}>
                      {crops.map(c => (
                        <option key={c.id} value={c.id}>
                          {c.name} ({c.quantity_kg.toLocaleString("en-IN")} kg)
                        </option>
                      ))}
                    </select>
                  </Field>
                  <Field label="Target mandi / market">
                    <select value={selectedMarketId} onChange={e => setMarketId(e.target.value)}>
                      {markets.markets.map(m => (
                        <option key={m.id} value={m.id}>
                          {m.name} ({m.source === "demo" ? "Sample" : "Live"})
                        </option>
                      ))}
                    </select>
                  </Field>
                  <Field label="Start / harvest-now date">
                    <input
                      type="date"
                      value={asOf}
                      min={selectedCrop?.window_start}
                      max={selectedCrop?.window_end}
                      onChange={e => setAsOf(e.target.value)}
                      required
                    />
                  </Field>
                  <Field label="Later comparison date">
                    <input
                      type="date"
                      value={compareDay}
                      min={asOf ? nextDayIso(asOf) : undefined}
                      onChange={e => setCompareDay(e.target.value)}
                      required
                    />
                  </Field>
                </div>
                {selectedCrop && (
                  <p className="sim-hint">
                    Harvest window for {selectedCrop.name}:{" "}
                    <strong>{selectedCrop.window_start}</strong> to{" "}
                    <strong>{selectedCrop.window_end}</strong>.
                  </p>
                )}
                {validation.fieldWarnings.dates && (
                  <p className="sim-field-warn" role="status">
                    <AlertTriangle size={14} aria-hidden="true" /> {validation.fieldWarnings.dates}
                  </p>
                )}
              </fieldset>

              <fieldset className="sim-group">
                <legend>2. Quantity &amp; expected price</legend>
                <div className="sim-grid-2">
                  <Field
                    label={`Quantity to test (kg) · Max feasible: ${validation.maxFeasibleQty.toLocaleString("en-IN")} kg`}
                  >
                    <input
                      type="number"
                      min="1"
                      max={selectedCrop?.quantity_kg}
                      step="1"
                      value={quantity}
                      placeholder={selectedCrop ? `Full lot (${selectedCrop.quantity_kg} kg)` : "Full lot"}
                      onChange={e => setQuantity(e.target.value)}
                    />
                  </Field>
                  <Field label="Expected mandi price (₹/kg)">
                    <input
                      type="number"
                      min="0"
                      step="0.5"
                      value={price}
                      placeholder={validation.needsExpectedPrice ? "Required (no mandi quote)" : "e.g. 28 (uses market quote if blank)"}
                      onChange={e => setPrice(e.target.value)}
                    />
                  </Field>
                </div>
                {selectedCrop && validation.maxFeasibleQty > 0 && validation.effectiveQty > validation.maxFeasibleQty && (
                  <div className="sim-quickfix">
                    <span>
                      Your current lot ({validation.effectiveQty.toLocaleString("en-IN")} kg) exceeds your single-day limit ({validation.maxFeasibleQty.toLocaleString("en-IN")} kg).
                    </span>
                    <Button
                      type="button"
                      variant="outline"
                      onClick={() => setQuantity(String(validation.maxFeasibleQty))}
                    >
                      Use max ({validation.maxFeasibleQty.toLocaleString("en-IN")} kg)
                    </Button>
                  </div>
                )}
                {validation.fieldWarnings.quantity && (
                  <p className="sim-field-warn" role="status">
                    <AlertTriangle size={14} aria-hidden="true" /> {validation.fieldWarnings.quantity}
                  </p>
                )}
                {validation.fieldWarnings.price && (
                  <p className="sim-field-warn" role="status">
                    <AlertTriangle size={14} aria-hidden="true" /> {validation.fieldWarnings.price}
                  </p>
                )}
                <p className="sim-hint">
                  If you test a smaller quantity, the remaining kg stay in the field for a later plan.
                </p>
              </fieldset>

              <fieldset className="sim-group">
                <legend>3. Farm resources &amp; weather risk (optional overrides)</legend>
                <div className="sim-grid-3">
                  <Field label="Available workers (people)">
                    <input
                      type="number"
                      min="0"
                      step="1"
                      value={workers}
                      placeholder={resources ? `Farm default (${resources.workers})` : "Use farm default"}
                      onChange={e => setWorkers(e.target.value)}
                    />
                  </Field>
                  <Field label="Cold storage cost (₹/kg/night)">
                    <input
                      type="number"
                      min="0"
                      step="0.25"
                      value={storage}
                      placeholder={resources ? `Farm default (₹${resources.storage.cost_paise_per_kg_day / 100})` : "e.g. 1.00"}
                      onChange={e => setStorage(e.target.value)}
                    />
                  </Field>
                  <Field label="Expected harvest-day loss (%)">
                    <input
                      type="number"
                      min="0"
                      max="100"
                      step="1"
                      value={loss}
                      placeholder="e.g. 0 to 25%"
                      onChange={e => setLoss(e.target.value)}
                    />
                  </Field>
                </div>
                {validation.fieldWarnings.workers && (
                  <p className="sim-field-warn" role="status">
                    <AlertTriangle size={14} aria-hidden="true" /> {validation.fieldWarnings.workers}
                  </p>
                )}
                {validation.fieldWarnings.storage && (
                  <p className="sim-field-warn" role="status">
                    <AlertTriangle size={14} aria-hidden="true" /> {validation.fieldWarnings.storage}
                  </p>
                )}
                {validation.fieldWarnings.loss && (
                  <p className="sim-field-warn" role="status">
                    <AlertTriangle size={14} aria-hidden="true" /> {validation.fieldWarnings.loss}
                  </p>
                )}
              </fieldset>

              {error && (
                <p role="alert" className="error">
                  {error}
                </p>
              )}

              <div className="actions sim-actions">
                <Button
                  type="submit"
                  className="sim-run-btn"
                  disabled={loading || validation.blockingErrors.length > 0}
                >
                  {loading ? (
                    <>
                      <Loader2 size={16} className="spin" /> Running Simulation…
                    </>
                  ) : (
                    <>
                      <SlidersHorizontal size={16} /> Run Simulation
                    </>
                  )}
                </Button>
                <Button type="button" variant="outline" onClick={resetInputs} disabled={loading}>
                  <RotateCcw size={15} /> Reset inputs
                </Button>
              </div>
            </form>
          </Card>

          {loading ? (
            <Card>
              <div className="loading" role="status">
                <span className="spinner" /> Calculating Harvest Now, Wait, and Harvest &amp; Store…
              </div>
            </Card>
          ) : result ? (
            <SimulationResults
              result={result}
              cropName={selectedCrop?.name ?? result.request.crop_id}
              marketName={selectedMarket?.name ?? result.request.market_id}
            />
          ) : (
            <Card>
              <Empty title="Ready to compare strategies">
                <p>
                  Choose a crop, market, and dates above, then click <strong>Run Simulation</strong> to see
                  which option earns the highest net return.
                </p>
              </Empty>
            </Card>
          )}
        </div>
      )}
    </div>
  )
}
