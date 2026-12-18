import { Link } from "react-router-dom"
import {
  AlertTriangle,
  ArrowUpRight,
  Leaf,
  MapPin,
  RefreshCw,
  Snowflake,
} from "lucide-react"
import { Button } from "../components/ui/button"
import { FarmTwinSlot, Reveal } from "../components/visuals"
import { FarmDigitalTwin } from "../features/farm"
import {
  dateLabel,
  money,
  type DataMode,
  type FarmAdvisoriesResponse,
  type FarmService,
  type OptimizationResult,
  type ReplanRequest,
  type Snapshot,
  type WeatherForecast,
} from "../services/api"
import { Card } from "../components/shared"
import type { FeedState } from "./MarketsPage"

export type Intelligence = Awaited<ReturnType<FarmService["intelligence"]>>

export type WeatherPlace = {
  id: string
  label: string
  latitude: number
  longitude: number
}

export const WEATHER_PLACES: WeatherPlace[] = [
  { id: "nadia", label: "Nadia, West Bengal", latitude: 23.47, longitude: 88.56 },
  { id: "bardhaman", label: "Purba Bardhaman, West Bengal", latitude: 23.23, longitude: 87.86 },
  { id: "bankura", label: "Bankura, West Bengal", latitude: 23.23, longitude: 87.07 },
  { id: "medinipur", label: "Paschim Medinipur, West Bengal", latitude: 22.43, longitude: 87.32 },
  { id: "birbhum", label: "Birbhum, West Bengal", latitude: 23.84, longitude: 87.62 },
  { id: "murshidabad", label: "Murshidabad, West Bengal", latitude: 24.18, longitude: 88.27 },
  { id: "jalpaiguri", label: "Jalpaiguri, West Bengal", latitude: 26.54, longitude: 88.72 },
  { id: "darjeeling", label: "Darjeeling, West Bengal", latitude: 27.04, longitude: 88.26 },
  { id: "kolkata", label: "Kolkata, West Bengal", latitude: 22.57, longitude: 88.36 },
  { id: "patna", label: "Patna, Bihar", latitude: 25.59, longitude: 85.14 },
  { id: "nashik", label: "Nashik, Maharashtra", latitude: 19.99, longitude: 73.79 },
  { id: "ludhiana", label: "Ludhiana, Punjab", latitude: 30.9, longitude: 75.85 },
]

export function Dashboard({
  snapshot,
  data,
  today,
  mode,
  weatherFeed,
  planFeed,
  advisories,
  weatherPlaceId,
  onSelectWeatherPlace,
  onRefreshWeather,
  onGeneratePlan,
  onApprovePlan,
  simulatedEvents,
}: {
  snapshot: Snapshot
  data: Intelligence | null
  today: string
  mode: DataMode
  weatherFeed: FeedState<WeatherForecast>
  planFeed: FeedState<OptimizationResult>
  advisories?: FarmAdvisoriesResponse | null
  weatherPlaceId?: string
  onSelectWeatherPlace?: (placeId: string) => void
  onRefreshWeather: () => void
  onGeneratePlan: () => void
  onApprovePlan?: (planId: string) => void
  simulatedEvents?: readonly ReplanRequest["event"][]
}) {
  const { farm } = snapshot
  const plan =
    mode === "live"
      ? planFeed.data?.plan ?? null
      : snapshot.pristine && data?.plan.farm_id === farm.id
        ? data.plan
        : null
  const weather = weatherFeed.data
  const weatherStale = Boolean(weather && weather.as_of < today)
  const activePlaceLabel =
    WEATHER_PLACES.find(p => p.id === weatherPlaceId)?.label ?? `${farm.district}, ${farm.state}`

  const approaching = farm.crops
    .filter(c => c.window_end >= today)
    .sort((a, b) => a.window_start.localeCompare(b.window_start))
  const todayRows = plan?.allocations.filter(a => a.harvest_day === today) ?? []
  const usedWorkers = todayRows.reduce((sum, row) => sum + row.workers, 0)
  const usedTruck = plan?.allocations.filter(a => a.sale_day === today).reduce((sum, row) => sum + row.quantity_kg, 0) ?? 0
  return (
    <div className="page-stack command-centre">
    <Reveal className="page-heading"><div><p className="eyebrow"><span className="status-dot"/> YOUR WINTER WORKSPACE</p><h1>A good day to plan ahead.</h1><p className="muted"><MapPin size={14}/>{farm.name} <span> / </span> {farm.district}, {farm.state}</p></div><Button asChild variant="outline"><Link to="/app/farm">View my farm <ArrowUpRight size={16}/></Link></Button></Reveal>
    <div className="actions">
      <Button asChild variant="outline"><Link to="/app/simulator">Compare harvest strategies <ArrowUpRight size={16}/></Link></Button>
      {mode === "live" && <Button onClick={onGeneratePlan} disabled={planFeed.loading || !farm.crops.length}>
        {planFeed.loading ? "Generating plan…" : "Generate harvest plan"}
      </Button>}
      {mode === "live" && plan && plan.status === "draft" && onApprovePlan && (
        <Button variant="outline" onClick={() => onApprovePlan(plan.id)} disabled={planFeed.loading}>
          Approve plan
        </Button>
      )}
      {planFeed.error && <p role="alert" className="error">{planFeed.error}</p>}
    </div>
    {weatherStale && <div className="notice" role="status"><AlertTriangle size={15}/> Weather is from {dateLabel(weather!.as_of)} (stale relative to {today}).</div>}
    <div className="command-overview">
      <Reveal className="returns-panel"><div className="section-top"><span>THE BIGGER PICTURE</span><Leaf size={22} strokeWidth={1.2}/></div><h2>Estimated net returns</h2><strong className={"returns-number " + (!plan ? "no-plan" : "")}>{plan ? money(plan.totals.net_paise) : "Awaiting plan"}</strong><p>{plan ? (plan.source === "live" ? "Live backend plan" : "Illustrative plan · not a live estimate") : "A fresh backend plan is needed"}</p><div className="returns-bottom"><div><span>Approaching harvest</span><strong>{approaching.length} <small>crop lots</small></strong></div><div><span>Operating budget</span><strong>{money(farm.resources.operating_budget_paise)}</strong></div><Link to="/app/calendar" aria-label="View harvest plan"><ArrowUpRight size={23}/></Link></div>{plan && <p className="muted">Today: {usedWorkers} workers · {usedTruck.toLocaleString("en-IN")} kg dispatched</p>}</Reveal>
      <Reveal className="winter-outlook" delay={0.08}><img src="/images/winter.webp" alt="" width="600" height="400" loading="lazy"/><div className="weather-content"><div className="section-top"><span>WINTER WATCH</span>{onSelectWeatherPlace && <select aria-label="Weather location" value={weatherPlaceId ?? "farm"} onChange={e => onSelectWeatherPlace(e.target.value)} style={{ fontSize: "0.8rem", padding: "0.2rem 0.45rem", borderRadius: "0.4rem", border: "1px solid rgba(255,255,255,0.28)", background: "rgba(18,32,26,0.65)", color: "inherit", maxWidth: "11.5rem" }}><option value="farm">{farm.district} (Farm)</option>{WEATHER_PLACES.map(p => <option key={p.id} value={p.id}>{p.label}</option>)}</select>}<Snowflake size={20}/>{(mode === "live" || snapshot.pristine) && <Button variant="ghost" aria-label="Refresh weather" onClick={onRefreshWeather} disabled={weatherFeed.loading}><RefreshCw size={15}/></Button>}</div>{weather?.days.length ? <><div className="weather-temperature"><strong>{weather.days[0]?.min_temp_c}°</strong><div><span>Minimum temperature</span><span>{dateLabel(weather.as_of)} · {weather.source === "live" ? "Open-Meteo" : "Demo"} · {activePlaceLabel}</span></div></div><div className="weather-days">{weather.days.slice(0,3).map(day => <div key={day.day}><span>{dateLabel(day.day)}</span><Snowflake size={16}/><strong>{day.min_temp_c}°</strong><small>Frost {day.frost_risk_pct}%</small><small>Rain {day.rain_mm} mm</small></div>)}</div></> : weatherFeed.error ? <div className="weather-empty"><h3>Weather unavailable</h3><p role="alert">{weatherFeed.error}</p></div> : <div className="weather-empty"><h3>Weather unavailable</h3><p>Your location forecast will appear here.</p></div>}</div></Reveal>
    </div>
    <FarmTwinSlot farmName={farm.name} crops={farm.crops.length}>
      <FarmDigitalTwin farm={farm} asOf={today} plan={plan} weather={weather} simulatedEvents={simulatedEvents}/>
    </FarmTwinSlot>
    {advisories && advisories.advisories.length > 0 && (
      <Card title="Today's farm advisories">
        <p className="muted">{advisories.weather_summary}</p>
        <div className="review-list">
          {advisories.advisories.map(item => (
            <div key={item.id}>
              <div>
                <span className={`badge ${item.severity === "alert" ? "badge-amber" : "badge-green"}`}>
                  {item.category.toUpperCase()}
                </span>{" "}
                <strong>{item.title}</strong>
                <p className="small muted">{item.detail}</p>
              </div>
            </div>
          ))}
        </div>
        <div className="actions mt">
          <Button asChild variant="outline">
            <Link to="/app/assistant">Ask AI Assistant <ArrowUpRight size={15}/></Link>
          </Button>
        </div>
      </Card>
    )}
    </div>
  )
}
