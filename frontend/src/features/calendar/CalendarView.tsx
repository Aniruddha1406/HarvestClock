import { useState } from "react"
import { Card, Empty, Field } from "../../components/shared"
import { Button } from "../../components/ui/button"
import type { components } from "../../types/api"
import { liveApi, type OptimizationResult, type Snapshot } from "../../services/api"
import { HarvestCalendar } from "./HarvestCalendar"
import "./calendar.css"

type CalendarViewProps = {
  snapshot: Snapshot
  result: components["schemas"]["OptimizationResult"] | null
  markets?: components["schemas"]["Markets"]
  weather?: components["schemas"]["WeatherForecast"]
  stale: boolean
  onSelectPlan?: (result: OptimizationResult, stale: boolean) => void
}

export function CalendarView({ snapshot, result, markets, weather, stale, onSelectPlan }: CalendarViewProps) {
  const farm = snapshot.farm
  const currentResult = result?.plan.farm_id === farm.id ? result : null
  const currentMarkets = markets?.farm_id === farm.id ? markets : { farm_id: farm.id, as_of: "", markets: [] }
  const currentWeather = weather?.farm_id === farm.id ? weather : undefined
  const [planId, setPlanId] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")

  async function loadPlan(id: string, approve = false) {
    setBusy(true)
    setError("")
    try {
      const plan = approve ? await liveApi.approvePlan(id, farm.id) : await liveApi.getPlan(id)
      if (plan.farm_id !== farm.id) throw new Error("That plan belongs to a different farm.")
      const known = currentResult?.plan.id === plan.id ? currentResult : null
      onSelectPlan?.({
        plan,
        explanation: known?.explanation ?? { generator: "rules", summary: "Saved harvest plan.", reasons: ["Retrieved by plan ID."], assumptions: [] },
        warnings: known?.warnings ?? [],
      }, known ? stale : true)
      setPlanId(plan.id)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load the plan.")
    } finally {
      setBusy(false)
    }
  }

  return <div className="page-stack hc-calendar-page">
    <header className="hc-calendar-page-heading">
      <div><p className="eyebrow">Every crop has a window</p><h1>Harvest Calendar</h1><p className="muted">A shared view of harvest days, dispatches and capacity.</p></div>
      <span className={`badge ${currentResult?.plan.source === "demo" ? "badge-amber" : ""}`}>{currentResult ? currentResult.plan.source === "demo" ? "Synthetic demo plan" : currentResult.plan.status : "Plan unavailable"}</span>
    </header>
    {onSelectPlan && <Card title="Saved plans">
      <form className="form-stack" onSubmit={event => { event.preventDefault(); void loadPlan(planId.trim() || currentResult?.plan.id || "") }}>
        <Field label="Plan ID"><input pattern="[A-Za-z0-9_-]{1,64}" value={planId} placeholder={currentResult?.plan.id} onChange={event => setPlanId(event.target.value)}/></Field>
        <div className="actions">
          <Button disabled={busy || (!planId.trim() && !currentResult)} variant="outline">Retrieve plan</Button>
          {currentResult?.plan.status === "draft" && <Button type="button" disabled={busy || stale}
            onClick={() => void loadPlan(currentResult.plan.id, true)}>Approve plan</Button>}
        </div>
      </form>
      {busy && <p role="status">Updating saved plan…</p>}
      {error && <p role="alert" className="error">{error}</p>}
    </Card>}
    {currentResult && stale && <p className="notice" role="status">Stale plan. This schedule may predate the current farm inputs. Generate a fresh plan before approval.</p>}
    {currentResult
      ? <HarvestCalendar key={currentResult.plan.id} result={currentResult} farm={farm} markets={currentMarkets} weather={currentWeather}/>
      : <Card><Empty title="No optimizer result for this farm"><p>Generate a plan on the dashboard or retrieve one by ID.</p></Empty></Card>}
  </div>
}
