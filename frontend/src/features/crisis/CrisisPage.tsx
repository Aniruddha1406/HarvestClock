import { useState, type FormEvent } from "react"
import { Link } from "react-router-dom"
import { Card, Empty, Field } from "../../components/shared"
import { Button } from "../../components/ui/button"
import { CrisisCalendarComparison, HarvestCalendar } from "../calendar"
import { liveApi, money, type Farm, type Markets, type OptimizationResult, type ReplanRequest, type WeatherForecast } from "../../services/api"

type Props = {
  farm: Farm
  result: OptimizationResult | null
  stale: boolean
  markets: Markets | null
  weather?: WeatherForecast | null
  today: string
  connected: boolean
  onConnect: () => void
  onGenerate: () => void
  generating: boolean
  planError: string | null
  onApproved: (result: OptimizationResult, event: ReplanRequest["event"]) => void
}

const eventLabels = {
  worker_shortage: "Some workers cannot come",
  truck_loss: "Truck breakdown or reduced transport",
  storage_loss: "Cold storage outage",
  frost: "Frost",
  heavy_rain: "Heavy rain",
} satisfies Record<ReplanRequest["event"]["kind"], string>

function shiftIsoDate(iso: string, days: number): string {
  const date = new Date(iso + "T00:00:00+05:30")
  date.setDate(date.getDate() + days)
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata" }).format(date)
}

const severityOptions = {
  worker_shortage: [[25, "A few workers are out"], [50, "About half the crew is out"], [100, "No workers can come"]],
  truck_loss: [[25, "Fewer loads than usual"], [50, "About half the usual loads"], [100, "No truck available"]],
  storage_loss: [[25, "Some space is unusable"], [50, "About half the space is unusable"], [100, "Cold store is closed"]],
  frost: [[25, "Light frost impact"], [50, "Moderate frost impact"], [75, "Severe frost impact"]],
  heavy_rain: [[25, "Light rain impact"], [50, "Moderate rain impact"], [75, "Severe rain impact"]],
} as const

export function CrisisPage({ farm, result, stale, markets, weather, today, connected, onConnect, onGenerate, generating, planError, onApproved }: Props) {
  const [comparison, setComparison] = useState<{ original: OptimizationResult; revised: OptimizationResult; event: ReplanRequest["event"]; asOf: string } | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const current = result?.plan.farm_id === farm.id ? result : null
  const dates = current?.plan.allocations.flatMap(row => [row.harvest_day, row.sale_day]).sort() ?? []
  const asOf = dates[0] && dates[0] < today ? dates[0] : today
  const maxWindowEnd = farm.crops.reduce((latest, crop) => (crop.window_end > latest ? crop.window_end : latest), asOf)
  const horizonCap = shiftIsoDate(asOf, 14)
  const cappedWindowEnd = maxWindowEnd < horizonCap ? maxWindowEnd : horizonCap
  const through = [today, ...dates, cappedWindowEnd].sort().at(-1)!
  const defaultDay = dates.find(day => day >= asOf) ?? asOf
  const [kind, setKind] = useState<ReplanRequest["event"]["kind"]>("worker_shortage")
  const [eventDay, setEventDay] = useState("")
  const [lossPct, setLossPct] = useState(50)
  const calendarMarkets = markets ?? { farm_id: farm.id, as_of: asOf, markets: [] }
  const calendarWeather = weather?.farm_id === farm.id ? weather : undefined

  async function replan(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!current || stale) return
    const form = new FormData(event.currentTarget)
    const kind = String(form.get("kind")) as ReplanRequest["event"]["kind"]
    const disruption = { kind, day: String(form.get("day")), unavailable_pct: Number(form.get("loss")), affected_crop_ids: [] }
    setBusy(true)
    setError("")
    setComparison(null)
    try {
      const revised = await liveApi.replan({ farm_id: farm.id, plan_id: current.plan.id, as_of: asOf, through, event: disruption })
      setComparison({ original: current, revised, event: disruption, asOf })
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Replanning failed.")
    } finally {
      setBusy(false)
    }
  }

  async function approve() {
    if (!comparison || stale) return
    setBusy(true)
    setError("")
    try {
      const approved = await liveApi.approvePlan(comparison.revised.plan.id, farm.id)
      const revised = { ...comparison.revised, plan: approved }
      setComparison({ ...comparison, revised })
      onApproved(revised, comparison.event)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Approval failed.")
    } finally {
      setBusy(false)
    }
  }

  return <div className="page-stack">
    <div><p className="eyebrow">Winter readiness</p><h1>Winter Crisis</h1></div>
    {connected && current && !stale && (
      <div className="notice" role="status">
        Synced with active plan <strong>{current.plan.id}</strong> ({current.plan.status}) ·{" "}
        {money(current.plan.totals.net_paise)} net · {current.plan.allocations.length} scheduled lot(s) ·{" "}
        <Link to="/app/calendar">Open Harvest Calendar</Link>
      </div>
    )}
    {!connected ? <Card><Empty title="Open a backend workspace to replan">
      <Button onClick={onConnect}>Open backend workspace</Button>
    </Empty></Card> : !current || stale ? <Card><Empty title={stale ? "Update the plan for your farm" : "Start with a harvest plan"}>
      <p>Generate the schedule you want to test against a winter disruption.</p>
      <Button disabled={generating} onClick={onGenerate}>{generating ? "Generating plan…" : "Generate harvest plan"}</Button>
      {planError && <p role="alert" className="error">{planError}</p>}
    </Empty></Card> : <Card title="Model a one-day disruption">
      <form className="form-stack" onSubmit={replan}>
        <div className="form-grid">
          <Field label="Disruption"><select name="kind" value={kind} onChange={e => { setKind(e.target.value as ReplanRequest["event"]["kind"]); setLossPct(50) }}>{Object.entries(eventLabels).map(([k, label]) => <option key={k} value={k}>{label}</option>)}</select></Field>
          <Field label="Event day"><input name="day" type="date" min={asOf} max={through} value={eventDay || defaultDay} onChange={e => setEventDay(e.target.value)} required/></Field>
          <Field label="What can you still do that day?">
            <select name="loss" value={lossPct} onChange={e => setLossPct(Number(e.target.value))}>
              {severityOptions[kind].map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
          </Field>
        </div>
        <p className="notice">
          {kind === "frost" || kind === "heavy_rain"
            ? `This scenario assumes ${lossPct}% less saleable produce harvested that day. Adjust the severity to explore a different outcome.`
            : `This scenario assumes ${lossPct}% of your usual ${kind === "worker_shortage" ? "workforce" : kind === "truck_loss" ? "transport capacity" : "cold storage space"} is unavailable that day.`}
          {" "}Choose any date through {through}.
        </p>
        <Button disabled={busy}>Replan harvest</Button>
      </form>
    </Card>}
    {busy && <p role="status">Updating crisis plan…</p>}
    {error && <p role="alert" className="error">{error}</p>}
    {comparison && <div className="page-stack">
      <Card title="Review the revision">
        <p>{eventLabels[comparison.event.kind]} on {comparison.event.day} · {comparison.event.unavailable_pct}% unavailable.</p>
        <p>
          Original schedule under disruption: <strong>{comparison.revised.baseline_net_paise == null ? "Unavailable" : money(comparison.revised.baseline_net_paise)}</strong> · Revised net return:{" "}
          <strong>{money(comparison.revised.plan.totals.net_paise)}</strong> · Estimated loss avoided:{" "}
          <strong>{comparison.revised.loss_avoided_paise == null ? "Unavailable" : money(comparison.revised.loss_avoided_paise)}</strong>
        </p>
        {!comparison.revised.plan.allocations.length && <p role="status">The revised plan schedules no sales for these dates. Check the disruption, crop windows and market demand.</p>}
        {comparison.revised.warnings.map((warning, index) => <p key={index}>{warning}</p>)}
        {comparison.revised.plan.status === "draft"
          ? <Button disabled={busy || stale || !comparison.revised.plan.allocations.length} onClick={() => void approve()}>Approve revised plan</Button>
          : <p role="status">Revised plan approved. <Link to="/app/calendar">Open harvest calendar</Link></p>}
      </Card>
      <CrisisCalendarComparison
        originalResult={comparison.original}
        revisedResult={comparison.revised}
        farm={farm}
        weather={calendarWeather}
        asOf={comparison.asOf}
      />
      <section aria-label="Original schedule">
        <h2>Original schedule</h2>
        <HarvestCalendar key={comparison.original.plan.id} result={comparison.original} farm={farm} markets={calendarMarkets} weather={calendarWeather} startDate={comparison.asOf}/>
      </section>
      <section aria-label="Revised schedule">
        <h2>Revised schedule</h2>
        <HarvestCalendar key={comparison.revised.plan.id} result={comparison.revised} farm={farm} markets={calendarMarkets} weather={calendarWeather} startDate={comparison.asOf}/>
      </section>
    </div>}
  </div>
}
