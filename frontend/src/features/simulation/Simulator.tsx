import { useEffect, useRef, useState, type FormEvent } from "react"
import { AlertTriangle, Loader2, RotateCcw, SlidersHorizontal } from "lucide-react"
import { Card, Empty, Field } from "../../components/shared"
import { Button } from "../../components/ui/button"
import { type FarmService, type Snapshot } from "../../services/api"
import { SimulationResults } from "./SimulationResults"
import { runSimulation, type Simulation } from "./service"
import { validateSimulationInputs } from "./validation"
import "./simulation.css"

type Props = {
  snapshot: Snapshot
  today: string
  data: Awaited<ReturnType<FarmService["intelligence"]>> | null
}

export function Simulator(props: Props) {
  return <SimulationForm key={JSON.stringify([props.snapshot, props.today, props.data?.markets])} {...props} />
}

function SimulationForm({ snapshot, today, data }: Props) {
  const { farm } = snapshot
  const markets = data?.markets.farm_id === farm.id ? data.markets.markets : []
  const defaultCrop =
    farm.crops.find(c => c.quantity_kg <= farm.resources.truck_kg_per_day && c.window_start <= today && today <= c.window_end) ??
    farm.crops.find(c => c.quantity_kg <= farm.resources.truck_kg_per_day) ??
    farm.crops[0]

  const [cropId, setCropId] = useState(defaultCrop?.id ?? "")
  const [marketId, setMarketId] = useState(markets[0]?.id ?? "")
  const crop = farm.crops.find(c => c.id === cropId) ?? defaultCrop
  const market = markets.find(m => m.id === marketId) ?? markets[0]
  const initialDay = crop && crop.window_start > today ? crop.window_start : today
  const quote = market?.quotes.find(q => q.crop_id === crop?.id && q.day === initialDay)

  const defaults = {
    quantity: "",
    price: quote ? String(quote.price_paise_per_kg / 100) : "",
    transport: "",
    storage: String(farm.resources.storage.cost_paise_per_kg_day / 100),
    loss: "",
    workers: String(farm.resources.workers),
  }

  const [edits, setEdits] = useState<Partial<typeof defaults>>({})
  const [asOf, setAsOf] = useState(initialDay)
  const [days, setDays] = useState("1")
  const [result, setResult] = useState<Simulation | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const controller = useRef<AbortController | null>(null)

  useEffect(() => () => controller.current?.abort(), [])
  const values = { ...defaults, ...edits }

  const compareDateObj = new Date(asOf + "T00:00:00Z")
  const waitNum = Number(days)
  const compareDayIso =
    Number.isSafeInteger(waitNum) && waitNum >= 1 && Number.isFinite(compareDateObj.getTime())
      ? (() => {
          compareDateObj.setUTCDate(compareDateObj.getUTCDate() + waitNum)
          return compareDateObj.toISOString().slice(0, 10)
        })()
      : ""

  const validation = validateSimulationInputs({
    crop,
    market,
    resources: farm.resources,
    asOf,
    compareDay: compareDayIso,
    quantityStr: values.quantity,
    priceStr: values.price,
    transportStr: values.transport,
    storageStr: values.storage,
    lossStr: values.loss,
    workersStr: values.workers,
  })

  function invalidate() {
    controller.current?.abort()
    controller.current = null
    setBusy(false)
    setResult(null)
    setError("")
  }

  function selectCrop(nextId: string) {
    invalidate()
    setCropId(nextId)
    setEdits({})
    const nextCrop = farm.crops.find(c => c.id === nextId)
    if (nextCrop) {
      setAsOf(nextCrop.window_start > today ? nextCrop.window_start : today)
    }
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    invalidate()
    const wait = Number(days)
    const date = new Date(asOf + "T00:00:00Z")
    if (!Number.isSafeInteger(wait) || wait < 1 || wait > 365 || !Number.isFinite(date.getTime())) {
      setError("Enter a whole waiting period between 1 and 365 days.")
      return
    }
    if (values.quantity.trim() !== "") {
      const q = Number(values.quantity)
      if (!Number.isInteger(q) || q < 1 || (crop && q > crop.quantity_kg)) {
        setError(`Test quantity must be a whole number between 1 and ${crop?.quantity_kg ?? 1} kg.`)
        return
      }
    }
    date.setUTCDate(date.getUTCDate() + wait)
    const active = new AbortController()
    controller.current = active
    setBusy(true)
    try {
      const paise = (value: string) => (value.trim() === "" ? undefined : Math.round(Number(value) * 100))
      const integer = (value: string) => (value.trim() === "" ? undefined : Math.round(Number(value)))
      const response = await runSimulation(
        {
          farm_id: farm.id,
          crop_id: cropId,
          market_id: marketId,
          as_of: asOf,
          compare_day: date.toISOString().slice(0, 10),
          scenario_quantity_kg: integer(values.quantity),
          expected_price_paise_per_kg: paise(values.price),
          transportation_cost_paise_per_kg: paise(values.transport),
          storage_cost_paise_per_kg_night: paise(values.storage),
          weather_loss_pct: integer(values.loss),
          labour_availability: integer(values.workers),
        },
        active.signal,
      )
      if (controller.current === active) setResult(response)
    } catch (exception) {
      if (!active.signal.aborted) {
        setError(exception instanceof Error ? exception.message : "Could not reach the simulation API.")
      }
    } finally {
      if (controller.current === active) {
        setBusy(false)
        controller.current = null
      }
    }
  }

  if (!farm.crops.length) {
    return (
      <Empty title="Add a crop to compare harvest strategies">
        <p>Configure crops in My Farm before running a simulation.</p>
      </Empty>
    )
  }

  return (
    <div className="page-stack simulator">
      <div className="page-heading">
        <div>
          <p className="eyebrow">SAMPLE DEMONSTRATION MODE</p>
          <h1>Harvest Simulator</h1>
          <p className="muted">
            Compare Harvest Now, Wait, and Harvest &amp; Store using sample farm and mandi data.
          </p>
        </div>
      </div>

      <Card title="Set up your scenario">
        <form onSubmit={event => void submit(event)} className="sim-form">
          <fieldset className="sim-group">
            <legend>1. Crop, market &amp; timing</legend>
            <div className="sim-grid-2">
              <Field label="Crop lot">
                <select value={cropId} onChange={e => selectCrop(e.target.value)}>
                  {farm.crops.map(c => (
                    <option key={c.id} value={c.id}>
                      {c.name} ({c.quantity_kg.toLocaleString("en-IN")} kg)
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Target mandi / market">
                <select
                  value={marketId}
                  onChange={e => {
                    invalidate()
                    setMarketId(e.target.value)
                    setEdits({})
                  }}
                >
                  {markets.length ? (
                    markets.map(m => (
                      <option key={m.id} value={m.id}>
                        {m.name} (Sample)
                      </option>
                    ))
                  ) : (
                    <option value="">Markets unavailable</option>
                  )}
                </select>
              </Field>
              <Field label="Starting harvest date">
                <input
                  type="date"
                  value={asOf}
                  min={crop?.window_start}
                  max={crop?.window_end}
                  onChange={e => {
                    invalidate()
                    setAsOf(e.target.value)
                  }}
                  required
                />
              </Field>
              <Field label="Days to wait / store">
                <input
                  type="number"
                  required
                  min="1"
                  max="365"
                  step="1"
                  value={days}
                  onChange={e => {
                    invalidate()
                    setDays(e.target.value)
                  }}
                />
              </Field>
            </div>
            {crop && (
              <p className="sim-hint">
                Harvest window for {crop.name}: <strong>{crop.window_start}</strong> to{" "}
                <strong>{crop.window_end}</strong>.
              </p>
            )}
            {validation.fieldWarnings.dates && (
              <p className="sim-field-warn" role="status">
                <AlertTriangle size={14} aria-hidden="true" /> {validation.fieldWarnings.dates}
              </p>
            )}
          </fieldset>

          <fieldset className="sim-group">
            <legend>2. Quantity, price &amp; farm resource assumptions</legend>
            <div className="sim-grid-3">
              <Field label={`Quantity to test (kg) · Max: ${validation.maxFeasibleQty.toLocaleString("en-IN")} kg`}>
                <input
                  type="number"
                  min="1"
                  max={crop?.quantity_kg}
                  step="1"
                  placeholder={crop ? `Full lot (${crop.quantity_kg} kg)` : "Full lot"}
                  value={values.quantity}
                  onChange={e => {
                    invalidate()
                    setEdits({ ...edits, quantity: e.target.value })
                  }}
                />
              </Field>
              <Field label="Expected mandi price (₹/kg)">
                <input
                  type="number"
                  min="0"
                  step="0.5"
                  placeholder="Sample quote"
                  value={values.price}
                  onChange={e => {
                    invalidate()
                    setEdits({ ...edits, price: e.target.value })
                  }}
                />
              </Field>
              <Field label="Transport cost (₹/kg)">
                <input
                  type="number"
                  min="0"
                  step="0.25"
                  placeholder="e.g. 1.00"
                  value={values.transport}
                  onChange={e => {
                    invalidate()
                    setEdits({ ...edits, transport: e.target.value })
                  }}
                />
              </Field>
              <Field label="Cold storage cost (₹/kg/night)">
                <input
                  type="number"
                  min="0"
                  step="0.25"
                  placeholder="e.g. 1.00"
                  value={values.storage}
                  onChange={e => {
                    invalidate()
                    setEdits({ ...edits, storage: e.target.value })
                  }}
                />
              </Field>
              <Field label="Expected harvest-day loss (%)">
                <input
                  type="number"
                  min="0"
                  max="100"
                  step="1"
                  placeholder="0 to 100"
                  value={values.loss}
                  onChange={e => {
                    invalidate()
                    setEdits({ ...edits, loss: e.target.value })
                  }}
                />
              </Field>
              <Field label="Available workers (people)">
                <input
                  type="number"
                  min="0"
                  step="1"
                  placeholder="Farm workforce"
                  value={values.workers}
                  onChange={e => {
                    invalidate()
                    setEdits({ ...edits, workers: e.target.value })
                  }}
                />
              </Field>
            </div>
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
            <p className="sim-hint">
              Displayed prices and weather are sample demonstration data, not live mandi feeds.
            </p>
          </fieldset>

          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          {!markets.length && <p role="status">Sample market information is unavailable for this farm.</p>}

          <div className="actions sim-actions">
            <Button type="submit" className="sim-run-btn" disabled={busy || !marketId || validation.blockingErrors.length > 0}>
              {busy ? (
                <>
                  <Loader2 size={16} className="spin" /> Running Simulation…
                </>
              ) : (
                <>
                  <SlidersHorizontal size={16} /> Run Simulation
                </>
              )}
            </Button>
            <Button
              type="button"
              variant="outline"
              disabled={busy}
              onClick={() => {
                invalidate()
                setEdits({})
                setDays("1")
              }}
            >
              <RotateCcw size={15} /> Reset assumptions
            </Button>
          </div>
        </form>
      </Card>

      {busy && (
        <Card>
          <div className="loading" role="status">
            <span className="spinner" /> Calculating Harvest Now, Wait, and Harvest &amp; Store…
          </div>
        </Card>
      )}

      {result && (
        <SimulationResults
          result={result}
          cropName={crop?.name ?? result.request.crop_id}
          marketName={market?.name ?? result.request.market_id}
        />
      )}
    </div>
  )
}
