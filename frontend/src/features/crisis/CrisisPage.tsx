import { useState, type FormEvent } from "react"
import { Link } from "react-router-dom"
import { Card, Empty, Field } from "../../components/shared"
import { Button } from "../../components/ui/button"
import { HarvestCalendar } from "../calendar/HarvestCalendar"
import { liveApi, type Farm, type Markets, type OptimizationResult, type ReplanRequest } from "../../services/api"

type Props = {
  farm: Farm
  result: OptimizationResult | null
  stale: boolean
  markets: Markets | null
  today: string
  connected: boolean
  onConnect: () => void
  onGenerate: () => void
  generating: boolean
  planError: string | null
  onApproved: (result: OptimizationResult, event: ReplanRequest["event"]) => void
}

const eventLabels = {
  worker_shortage: "Worker shortage",
  truck_loss: "Truck capacity loss",
  storage_loss: "Cold storage loss",
  frost: "Frost",
  heavy_rain: "Heavy rain",
} satisfies Record<ReplanRequest["event"]["kind"], string>

export function CrisisPage({ farm, result, stale, markets, today, connected, onConnect, onGenerate, generating, planError, onApproved }: Props) {
  const [comparison, setComparison] = useState<{ original: OptimizationResult; revised: OptimizationResult; event: ReplanRequest["event"]; asOf: string } | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const current = result?.plan.farm_id === farm.id ? result : null
  const dates = current?.plan.allocations.flatMap(row => [row.harvest_day, row.sale_day]).sort() ?? []
  const asOf = dates[0] && dates[0] < today ? dates[0] : today
  const through = dates.at(-1) && dates.at(-1)! > today ? dates.at(-1)! : today
  const calendarMarkets = markets ?? { farm_id: farm.id, as_of: asOf, markets: [] }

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
    {!connected ? <Card><Empty title="Open a backend workspace to replan">
      <Button onClick={onConnect}>Open backend workspace</Button>
    </Empty></Card> : !current || stale ? <Card><Empty title={stale ? "Update the plan for your farm" : "Start with a harvest plan"}>
      <p>Generate the schedule you want to test against a winter disruption.</p>
      <Button disabled={generating} onClick={onGenerate}>{generating ? "Generating plan…" : "Generate harvest plan"}</Button>
      {planError && <p role="alert" className="error">{planError}</p>}
    </Empty></Card> : <Card title="Model a one-day disruption">
      <form className="form-stack" onSubmit={replan}>
        <div className="form-grid">
          <Field label="Disruption"><select name="kind">{Object.entries(eventLabels).map(([kind, label]) => <option key={kind} value={kind}>{label}</option>)}</select></Field>
          <Field label="Event day"><input name="day" type="date" min={asOf} max={through} defaultValue={asOf} required/></Field>
          <Field label="Unavailable capacity (%)"><input name="loss" type="number" min="1" max="100" step="1" defaultValue="75" required/></Field>
        </div>
        <Button disabled={busy}>Replan harvest</Button>
      </form>
    </Card>}
    {busy && <p role="status">Updating crisis plan…</p>}
    {error && <p role="alert" className="error">{error}</p>}
    {comparison && <div className="page-stack">
      <Card title="Review the revision">
        <p>{eventLabels[comparison.event.kind]} on {comparison.event.day} · {comparison.event.unavailable_pct}% unavailable.</p>
        <p>Compare estimated returns, scheduled work, dispatch and storage below.</p>
        {comparison.revised.plan.status === "draft"
          ? <Button disabled={busy || stale} onClick={() => void approve()}>Approve revised plan</Button>
          : <p role="status">Revised plan approved. <Link to="/app/calendar">Open harvest calendar</Link></p>}
      </Card>
      <section aria-label="Original schedule">
        <h2>Original schedule</h2>
        <HarvestCalendar key={comparison.original.plan.id} result={comparison.original} farm={farm} markets={calendarMarkets} startDate={comparison.asOf}/>
      </section>
      <section aria-label="Revised schedule">
        <h2>Revised schedule</h2>
        <HarvestCalendar key={comparison.revised.plan.id} result={comparison.revised} farm={farm} markets={calendarMarkets} startDate={comparison.asOf}/>
      </section>
    </div>}
  </div>
}
