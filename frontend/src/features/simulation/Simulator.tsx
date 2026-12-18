import { useEffect, useRef, useState, type FormEvent } from "react"
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import { Card, Empty, Field } from "../../components/shared"
import { Button } from "../../components/ui/button"
import { money, type FarmService, type Snapshot } from "../../services/api"
import { runSimulation, type Simulation } from "./service"
import "./simulation.css"

type Props = { snapshot: Snapshot; today: string; data: Awaited<ReturnType<FarmService["intelligence"]>> | null }
const strategies = [["harvest_now", "Harvest Now"], ["wait", "Wait"], ["store", "Harvest and Store"]] as const
const currency = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 2 })

export function Simulator(props: Props) {
  // Reinitialize assumptions and abort pending requests when farm inputs change.
  return <SimulationForm key={JSON.stringify([props.snapshot, props.today, props.data?.markets])} {...props}/>
}

function SimulationForm({ snapshot, today, data }: Props) {
  const { farm } = snapshot
  const markets = data?.markets.farm_id === farm.id ? data.markets.markets : []
  const [cropId, setCropId] = useState(farm.crops.find(c => c.quantity_kg <= farm.resources.truck_kg_per_day && c.window_start <= today && today <= c.window_end)?.id ?? farm.crops[0]?.id ?? "")
  const [marketId, setMarketId] = useState(markets[0]?.id ?? "")
  const crop = farm.crops.find(c => c.id === cropId)
  const market = markets.find(m => m.id === marketId)
  const quote = market?.quotes.find(q => q.crop_id === cropId && q.day === today)
  const defaults = { price: quote ? String(quote.price_paise_per_kg / 100) : "", transport: "", storage: String(farm.resources.storage.cost_paise_per_kg_day / 100), loss: "", workers: String(farm.resources.workers) }
  const [edits, setEdits] = useState<Partial<typeof defaults>>({})
  const [days, setDays] = useState("1")
  const [result, setResult] = useState<Simulation | null>(null)
  const [selected, setSelected] = useState("harvest_now")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const controller = useRef<AbortController | null>(null)
  useEffect(() => () => controller.current?.abort(), [])
  const values = { ...defaults, ...edits }
  function invalidate() {
    controller.current?.abort()
    controller.current = null
    setBusy(false)
    setResult(null)
    setError("")
  }
  async function submit(event: FormEvent) {
    event.preventDefault()
    invalidate()
    const wait = Number(days)
    const date = new Date(today + "T00:00:00Z")
    if (!Number.isSafeInteger(wait) || wait < 1 || wait > 365 || !Number.isFinite(date.getTime())) {
      setError("Enter a whole waiting period from 1 to 365 days.")
      return
    }
    date.setUTCDate(date.getUTCDate() + wait)
    const active = new AbortController()
    controller.current = active
    setBusy(true)
    try {
      const paise = (value: string) => value.trim() === "" ? undefined : Math.round(Number(value) * 100)
      const integer = (value: string) => value.trim() === "" ? undefined : Math.round(Number(value))
      const response = await runSimulation({
        farm_id: farm.id, crop_id: cropId, market_id: marketId, as_of: today,
        compare_day: date.toISOString().slice(0, 10),
        expected_price_paise_per_kg: paise(values.price),
        transportation_cost_paise_per_kg: paise(values.transport),
        storage_cost_paise_per_kg_night: paise(values.storage),
        weather_loss_pct: integer(values.loss),
        labour_availability: integer(values.workers),
      }, active.signal)
      if (controller.current === active) setResult(response)
    } catch (exception) {
      if (!active.signal.aborted) setError(exception instanceof Error ? exception.message : "Could not reach the simulation API.")
    } finally {
      if (controller.current === active) { setBusy(false); controller.current = null }
    }
  }
  if (!farm.crops.length) return <Empty title="Add a crop to compare harvest strategies"><p>Configure crops in My Farm before running a simulation.</p></Empty>
  return <div className="page-stack simulator">
    <div className="page-heading"><div><p className="eyebrow">PLAN YOUR NEXT MOVE</p><h1>Harvest Simulator</h1><p className="muted">Compare whole-farm returns for a selected crop.</p></div></div>
    <Card>
      <form onSubmit={event => void submit(event)}>
        <div className="form-grid">
          <Field label="Crop"><select value={cropId} onChange={e => { invalidate(); setCropId(e.target.value); setEdits({}) }}>{farm.crops.map(c => <option key={c.id} value={c.id}>{c.name} · {c.quantity_kg} kg</option>)}</select></Field>
          <Field label="Market"><select value={marketId} onChange={e => { invalidate(); setMarketId(e.target.value); setEdits({}) }}>{markets.length ? markets.map(m => <option key={m.id} value={m.id}>{m.name}</option>) : <option value="">Markets unavailable</option>}</select></Field>
          <Field label="Waiting days"><input type="number" required min="1" max="365" step="1" value={days} onChange={e => { invalidate(); setDays(e.target.value) }}/></Field>
          {([
            ["price", "Expected market price (INR/kg)", "0.01", undefined],
            ["transport", "Transportation cost (INR/kg)", "0.01", undefined],
            ["storage", "Storage cost (INR/kg/night)", "0.01", undefined],
            ["loss", "Assumed weather loss (%)", "1", 100],
            ["workers", "Available workers", "1", undefined],
          ] as const).map(([key, label, step, max]) => <Field key={key} label={label}><input type="number" min="0" max={max} step={step} placeholder="Backend default" value={values[key]} onChange={e => { invalidate(); setEdits({ ...edits, [key]: e.target.value }) }}/></Field>)}
        </div>
        <p className="notice">All controls are sent to the backend solver. Displayed fixture prices are demonstration data. Weather loss is a scenario assumption.</p>
        <div className="actions mt"><Button disabled={busy || !marketId}>{busy ? "Running simulation…" : "Run Simulation"}</Button><Button type="button" variant="outline" onClick={() => { invalidate(); setEdits({}); setDays("1") }}>Reset Assumptions</Button></div>
      </form>
      {error && <p className="error mt" role="alert">{error}</p>}
      {busy && <p className="mt" role="status">Reoptimizing the farm for all three strategies…</p>}
      {!markets.length && <p role="status">Market information is unavailable for this farm.</p>}
    </Card>
    <div className="simulation-cards">
      {strategies.map(([key, label]) => <Card key={key}><h2>{label}</h2>{result ? <>
        <p className="badge">{result.source === "demo" ? "Demonstration results" : "Backend results"}</p>
        {(() => {
          const strategy = result[key]
          return strategy.status === "infeasible"
            ? <p className="notice"><strong>Infeasible.</strong> {strategy.reason}</p>
            : <dl><dt>Revenue</dt><dd>{currency.format(strategy.revenue_paise / 100)}</dd><dt>Total costs and losses</dt><dd>{currency.format(strategy.cost_paise / 100)}</dd><dt>Estimated net returns</dt><dd className="simulation-net">{currency.format(strategy.net_paise / 100)}</dd></dl>
        })()}
        <p className="muted small">Costs and losses are shown as a combined total.</p>
        <Button variant={selected === key ? "default" : "outline"} aria-pressed={selected === key} onClick={() => setSelected(key)}>Inspect {label}</Button>
      </> : <p className="muted">{busy ? "Calculating…" : "Run a simulation to see this strategy."}</p>}</Card>)}
    </div>
    {result && <>
      {strategies.some(([key]) => result[key].status === "feasible") && <Card title="Estimated net returns">
        <div className="simulation-chart" role="img" aria-label="Estimated net returns comparison. Exact amounts appear in the strategy cards.">
          <ResponsiveContainer width="100%" height="100%"><BarChart data={strategies.flatMap(([key, name]) => { const option = result[key]; return option.status === "feasible" ? [{ name, net: option.net_paise }] : [] })}><CartesianGrid strokeDasharray="3 3"/><XAxis dataKey="name" tick={{ fontSize: 11 }}/><YAxis width={80} tickFormatter={value => money(Number(value))} tick={{ fontSize: 10 }}/><Tooltip formatter={value => currency.format(Number(value) / 100)}/><Bar dataKey="net" name="Estimated net" fill="#397358" radius={[5, 5, 0, 0]} isAnimationActive={false}/></BarChart></ResponsiveContainer>
        </div>
      </Card>}
      <Card title={strategies.find(([key]) => key === selected)?.[1] + " · farm impact"}>
        <p>Crop {crop?.name} · Comparison date {result.request.compare_day}</p>
        <p className="notice">Other crop schedule changes and daily worker, vehicle and storage allocations are unavailable in the current response.</p>
      </Card>
      <Card title="Backend explanation"><p>{result.explanation.summary}</p><ul>{result.explanation.reasons.map((reason, i) => <li key={i}>{reason}</li>)}</ul>{result.explanation.assumptions.length > 0 && <><h3>Assumptions</h3><ul>{result.explanation.assumptions.map((item, i) => <li key={i}>{item}</li>)}</ul></>}</Card>
    </>}
  </div>
}
