import { useState, type FormEvent } from "react"
import { SlidersHorizontal } from "lucide-react"
import { Card, Empty, Field } from "../components/shared"
import { Button } from "../components/ui/button"
import { Reveal } from "../components/visuals"
import {
  dateLabel,
  money,
  type Crop,
  type DataMode,
  type Markets,
  type SimulateRequest,
  type Simulation,
} from "../services/api"

export function SimulatorPage({
  mode,
  source,
  farmId,
  crops,
  markets,
  today,
  onSimulate,
}: {
  mode: DataMode
  source: Crop["source"]
  farmId: string
  crops: Crop[]
  markets: Markets | null
  today: string
  onSimulate: (req: SimulateRequest) => Promise<Simulation>
}) {
  const [cropId, setCropId] = useState(crops[0]?.id ?? "")
  const [marketId, setMarketId] = useState(markets?.markets[0]?.id ?? "")
  const [asOf, setAsOf] = useState(crops[0]?.window_start ?? today)
  const [compareDay, setCompareDay] = useState(() => {
    const day = new Date((crops[0]?.window_start ?? today) + "T00:00:00Z")
    day.setUTCDate(day.getUTCDate() + 1)
    return day.toISOString().slice(0, 10)
  })
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<Simulation | null>(null)
  const [lastUpdated, setLastUpdated] = useState<string | null>(null)

  const selectedCropId = crops.some(c => c.id === cropId) ? cropId : (crops[0]?.id ?? "")
  const selectedMarketId = markets?.markets.some(m => m.id === marketId)
    ? marketId
    : (markets?.markets[0]?.id ?? "")

  function selectCrop(id: string) {
    setCropId(id)
    const crop = crops.find(item => item.id === id)
    if (!crop) return
    setAsOf(crop.window_start)
    const nextDay = new Date(crop.window_start + "T00:00:00Z")
    nextDay.setUTCDate(nextDay.getUTCDate() + 1)
    setCompareDay(nextDay.toISOString().slice(0, 10))
    setResult(null)
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    if (!selectedCropId || !selectedMarketId) return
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
      })
      setResult(sim)
      setLastUpdated(new Date().toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", second: "2-digit" }))
    } catch (err) {
      setError(err instanceof Error ? err.message : "Simulation request failed.")
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="page-stack">
      <Reveal className="page-heading">
        <div>
          <p className="eyebrow">
            <span className="status-dot" /> {source === "demo" ? "DEMONSTRATION DATA" : "REAL DATA MODE"}
          </p>
          <h1>Harvest Simulator</h1>
          <p className="muted">
            Compare harvest now, wait, or store using the farm resources and dated market quotes.
            {lastUpdated && <> · Updated {lastUpdated}</>}
          </p>
        </div>
      </Reveal>

      {mode === "demo" ? (
        <Card>
          <Empty title="Switch to Real Data Mode to run simulations">
            <p>Demo Mode uses static reference fixtures. Switch to Real Data Mode in the top bar to query /api/v1/simulate.</p>
          </Empty>
        </Card>
      ) : !crops.length || !markets?.markets.length ? (
        <Card>
          <Empty title="Crops and markets required">
            <p>Ensure your farm has at least one crop lot and market data is loaded before running a simulation.</p>
          </Empty>
        </Card>
      ) : (
        <div className="farm-lower-grid">
          <Card title="Scenario parameters">
            <form onSubmit={e => void handleSubmit(e)} className="form-stack">
              <Field label="Crop lot">
                <select value={selectedCropId} onChange={e => selectCrop(e.target.value)}>
                  {crops.map(c => (
                    <option key={c.id} value={c.id}>
                      {c.name} ({c.quantity_kg.toLocaleString("en-IN")} kg)
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Target market">
                <select value={selectedMarketId} onChange={e => setMarketId(e.target.value)}>
                  {markets.markets.map(m => (
                    <option key={m.id} value={m.id}>
                      {m.name} ({m.source})
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Harvest now day">
                <input type="date" value={asOf} onChange={e => setAsOf(e.target.value)} required/>
              </Field>
              <Field label="Compare day">
                <input
                  type="date"
                  value={compareDay}
                  min={asOf}
                  onChange={e => setCompareDay(e.target.value)}
                  required
                />
              </Field>
              <p className="muted">
                Each strategy currently requires the entire crop lot to be handled on the specified day.
                Harvest windows, daily labour, transport, demand and storage limits can make a strategy infeasible.
                {source === "demo" && " This farm uses demonstration data, including market quotes."}
              </p>
              <Button disabled={loading || !asOf || compareDay <= asOf}>
                <SlidersHorizontal size={15} /> {loading ? "Simulating…" : "Run simulation"}
              </Button>
              {error && (
                <p role="alert" className="error">
                  {error}
                </p>
              )}
            </form>
          </Card>

          <Card title="Comparison results">
            {loading ? (
              <div className="loading" role="status">
                <span className="spinner" /> Computing scenario returns…
              </div>
            ) : !result ? (
              <Empty title="No simulation run yet">
                <p>Select a crop, market, and comparison date to compare net returns.</p>
              </Empty>
            ) : (
              <div className="form-stack">
                <p className="muted">
                  Source: <strong>{result.source}</strong> · Compare day {dateLabel(result.request.compare_day)}
                </p>
                <div className="review-list">
                  <div>
                    <span>Harvest now</span>
                    <strong>{result.harvest_now.status === "feasible" ? `${money(result.harvest_now.net_paise)} net` : `Infeasible. ${result.harvest_now.reason}`}</strong>
                  </div>
                  <div>
                    <span>Wait until {dateLabel(result.request.compare_day)}</span>
                    <strong>{result.wait.status === "feasible" ? `${money(result.wait.net_paise)} net` : `Infeasible. ${result.wait.reason}`}</strong>
                  </div>
                  <div>
                    <span>Harvest &amp; store</span>
                    <strong>{result.store.status === "feasible" ? `${money(result.store.net_paise)} net` : `Infeasible. ${result.store.reason}`}</strong>
                  </div>
                </div>
                <p className="muted">{result.explanation.summary}</p>
              </div>
            )}
          </Card>
        </div>
      )}
    </div>
  )
}
