import { useMemo, useState } from "react"
import { AlertTriangle, CloudRain, Snowflake, Truck, Users, Warehouse, X } from "lucide-react"
import type { components } from "../../types/api"
import { CalendarCharts } from "./CalendarCharts"
import { buildCalendarDays, formatDay, formatMoney, getPlanWarnings, type Farm, type Markets, type OptimizationResult, type WeatherForecast } from "./calendarModel"
import "./calendar.css"

export type HarvestCalendarProps = {
  result: OptimizationResult
  farm: Farm
  markets: Markets
  weather?: WeatherForecast
  startDate?: string
  initialDays?: 7 | 14
  onActivitySelect?: (allocation: components["schemas"]["Allocation"]) => void
}

export function HarvestCalendar({ result, farm, markets, weather, startDate, initialDays = 7, onActivitySelect }: HarvestCalendarProps) {
  const [range, setRange] = useState<7 | 14>(initialDays)
  const [selected, setSelected] = useState<components["schemas"]["Allocation"] | null>(null)
  const start = startDate ?? weather?.as_of ?? result.plan.allocations.map(item => item.harvest_day).sort()[0] ?? new Date().toISOString().slice(0, 10)
  const days = useMemo(() => buildCalendarDays(result, farm, weather, start, range), [result, farm, weather, start, range])
  const warnings = useMemo(() => getPlanWarnings(result, farm), [result, farm])
  const explicitInfeasible = result.warnings.some(warning => /infeasible|no feasible/i.test(warning))
  const crops = new Map(farm.crops.map(crop => [crop.id, crop]))
  const marketsById = new Map(markets.markets.map(market => [market.id, market]))

  function selectActivity(allocation: components["schemas"]["Allocation"]) {
    setSelected(allocation)
    onActivitySelect?.(allocation)
  }

  return <section className="hc-calendar" aria-label="Harvest calendar">
    <header className="hc-calendar-header">
      <div><p className="eyebrow">PLAN {result.plan.id} · {result.plan.source.toUpperCase()} DATA</p><h2>Harvest calendar</h2><p>Daily harvest, dispatch and resource use from the optimizer result.</p></div>
      <div className="hc-calendar-controls" role="group" aria-label="Calendar range">
        {[7, 14].map(value => <button key={value} type="button" aria-pressed={range === value} onClick={() => setRange(value as 7 | 14)}>{value} days</button>)}
      </div>
    </header>

    {warnings.length > 0 && <aside className={`hc-plan-alert ${explicitInfeasible ? "is-infeasible" : ""}`} role="alert">
      <AlertTriangle size={18}/><div><strong>{explicitInfeasible ? "Optimizer reports an infeasible plan" : "Review plan warnings"}</strong><ul>{warnings.map((warning, index) => <li key={`${index}-${warning}`}>{warning}</li>)}</ul></div>
    </aside>}

    <div className="hc-calendar-summary" aria-label="Plan totals">
      <div><span>Expected net return</span><strong>{formatMoney(result.plan.totals.net_paise)}</strong></div>
      <div><span>Scheduled harvest</span><strong>{result.plan.allocations.reduce((sum, item) => sum + item.quantity_kg, 0).toLocaleString("en-IN")} kg</strong></div>
      <div><span>Plan status</span><strong className="hc-status">{result.plan.status}</strong></div>
    </div>

    <div className="hc-day-grid" data-range={range}>
      {days.map(day => <article className={`hc-day ${day.conflicts.length ? "has-conflict" : ""}`} key={day.date}>
        <header className="hc-day-heading"><div><span>{formatDay(day.date, { weekday: "short" })}</span><strong>{formatDay(day.date)}</strong></div>{day.weather && <span className={`hc-weather ${day.weather.frost_risk_pct > 0 || day.weather.rain_mm > 0 ? "risk" : ""}`} title={`${day.weather.frost_risk_pct}% frost risk · ${day.weather.rain_mm} mm rain`}><Snowflake size={14}/>{day.weather.frost_risk_pct}%{day.weather.rain_mm > 0 && <><CloudRain size={14}/>{day.weather.rain_mm} mm</>}</span>}</header>
        <div className="hc-day-stats"><span><Users size={14}/>{day.workers}/{farm.resources.workers}</span><span><Truck size={14}/>{day.soldKg}/{farm.resources.truck_kg_per_day} kg</span></div>
        {day.allocations.length ? <div className="hc-activities">{day.allocations.map((allocation, index) => {
          const crop = crops.get(allocation.crop_id)
          const market = marketsById.get(allocation.market_id)
          return <button className="hc-activity" type="button" key={`${allocation.crop_id}-${allocation.market_id}-${allocation.harvest_day}-${allocation.sale_day}-${index}`} onClick={() => selectActivity(allocation)} aria-label={`${crop?.name ?? allocation.crop_id}, ${allocation.quantity_kg} kilograms, ${allocation.harvest_day === day.date ? "harvest" : "sale"}`}>
            <span className="hc-activity-title">{crop?.name ?? allocation.crop_id}</span><span>{allocation.harvest_day === day.date && <>Harvest {allocation.quantity_kg.toLocaleString("en-IN")} kg</>}{allocation.harvest_day !== day.date && <>Sell {allocation.quantity_kg.toLocaleString("en-IN")} kg</>}</span><small>{allocation.harvest_day < allocation.sale_day ? allocation.harvest_day === day.date ? `Store ${allocation.quantity_kg.toLocaleString("en-IN")} kg until ${formatDay(allocation.sale_day)}` : `Harvested ${formatDay(allocation.harvest_day)}` : "Sell same day"} · {market?.name ?? allocation.market_id}</small>
          </button>
        })}</div> : <p className="hc-no-activity">No scheduled activity</p>}
        <div className="hc-day-footer"><span><Warehouse size={14}/>{day.storageKg} kg held</span><strong>{formatMoney(day.netPaise)}</strong></div>
        {day.conflicts.length > 0 && <ul className="hc-conflicts" aria-label="Schedule conflicts">{day.conflicts.map(item => <li key={item}>{item}</li>)}</ul>}
      </article>)}
    </div>

    <CalendarCharts days={days} workerCapacity={farm.resources.workers} truckCapacityKg={farm.resources.truck_kg_per_day} storageCapacityKg={farm.resources.storage.capacity_kg}/>

    {selected && <div className="hc-dialog-backdrop" role="presentation" onMouseDown={event => { if (event.target === event.currentTarget) setSelected(null) }}>
      <section className="hc-activity-dialog" role="dialog" aria-modal="true" aria-labelledby="hc-activity-title">
        <button type="button" className="hc-dialog-close" aria-label="Close activity details" onClick={() => setSelected(null)}><X size={19}/></button>
        <p className="eyebrow">SCHEDULED ACTIVITY · {selected.crop_id}</p><h2 id="hc-activity-title">{crops.get(selected.crop_id)?.name ?? selected.crop_id}</h2>
        <p className="hc-dialog-subtitle">Harvest {formatDay(selected.harvest_day, { year: "numeric" })} · Sale {formatDay(selected.sale_day, { year: "numeric" })}</p>
        <dl className="hc-detail-grid">
          <div><dt>Market destination</dt><dd>{marketsById.get(selected.market_id)?.name ?? selected.market_id}</dd></div>
          <div><dt>Quantity sold</dt><dd>{selected.quantity_kg.toLocaleString("en-IN")} kg</dd></div>
          <div><dt>Held overnight</dt><dd>{selected.sale_day > selected.harvest_day ? `${selected.quantity_kg.toLocaleString("en-IN")} kg · ${Math.round((Date.parse(selected.sale_day) - Date.parse(selected.harvest_day)) / 86400000)} night(s)` : "None"}</dd></div>
          <div><dt>Estimated returns</dt><dd>{formatMoney(selected.net_paise)} net</dd></div>
          <div><dt>Gross revenue</dt><dd>{formatMoney(selected.revenue_paise)}</dd></div>
          <div><dt>Operating costs</dt><dd>{formatMoney(selected.cost_paise)}</dd></div>
          <div><dt>Harvest workers</dt><dd>{selected.workers} worker(s)</dd></div>
          <div><dt>Truck allocation</dt><dd>{selected.quantity_kg.toLocaleString("en-IN")} kg on {formatDay(selected.sale_day)}</dd></div>
        </dl>
        <div className="hc-explanation"><h3>Optimizer explanation</h3><p>{result.explanation.summary}</p><ul>{result.explanation.reasons.map(reason => <li key={reason}>{reason}</li>)}</ul><p className="hc-assumptions">{result.explanation.assumptions.join(" ")}</p></div>
        {warnings.length > 0 && <p className="hc-dialog-warning"><AlertTriangle size={15}/>Plan contains warnings; review them before acting.</p>}
      </section>
    </div>}
  </section>
}
