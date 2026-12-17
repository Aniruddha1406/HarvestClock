import { Card, Empty } from "../../components/shared"
import type { components } from "../../types/api"
import type { Snapshot } from "../../services/api"
import { HarvestCalendar } from "./HarvestCalendar"
import "./calendar.css"

type CalendarViewProps = {
  snapshot: Snapshot
  result: components["schemas"]["OptimizationResult"] | null
  markets?: components["schemas"]["Markets"]
  weather?: components["schemas"]["WeatherForecast"]
}

export function CalendarView({ snapshot, result, markets, weather }: CalendarViewProps) {
  const farm = snapshot.farm
  const currentResult = snapshot.pristine && result?.plan.farm_id === farm.id ? result : null
  const currentMarkets = markets?.farm_id === farm.id ? markets : undefined
  const currentWeather = weather?.farm_id === farm.id ? weather : undefined

  return <div className="page-stack hc-calendar-page">
    <header className="hc-calendar-page-heading">
      <div><p className="eyebrow">Every crop has a window</p><h1>Harvest Calendar</h1><p className="muted">A shared view of harvest days, dispatches and capacity.</p></div>
      <span className={`badge ${farm.source === "demo" ? "badge-amber" : ""}`}>{currentResult ? "Synthetic demo plan" : "Plan unavailable"}</span>
    </header>
    {currentResult && currentMarkets
      ? <HarvestCalendar result={currentResult} farm={farm} markets={currentMarkets} weather={currentWeather}/>
      : <Card><Empty title="No optimizer result for this farm"><p>{snapshot.pristine
          ? "The reference optimizer result is not available for this farm. No schedule has been generated."
          : "Saved farm edits need a fresh optimizer result. This calendar will update when one is provided."}</p></Empty></Card>}
  </div>
}
