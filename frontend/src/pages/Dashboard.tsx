import { Link } from "react-router-dom"
import {
  ArrowUpRight,
  Snowflake,
  Users,
  Truck,
  Warehouse,
  ArrowRight,
  MapPin,
  CalendarDays,
  Leaf,
  RefreshCw,
  AlertTriangle,
  Sparkles,
} from "lucide-react"
import { Empty } from "../components/shared"
import { Button } from "../components/ui/button"
import { CropPhoto, FarmTwinSlot, Reveal } from "../components/visuals"
import { FarmDigitalTwin } from "../features/farm"
import {
  dateLabel,
  money,
  type DataMode,
  type FarmService,
  type OptimizationResult,
  type Snapshot,
  type WeatherForecast,
} from "../services/api"
import type { FeedState } from "./MarketsPage"

export type Intelligence = Awaited<ReturnType<FarmService["intelligence"]>>

export function Dashboard({
  snapshot,
  data,
  today,
  mode,
  weatherFeed,
  planFeed,
  onRefreshWeather,
  onGeneratePlan,
}: {
  snapshot: Snapshot
  data: Intelligence | null
  today: string
  mode: DataMode
  weatherFeed: FeedState<WeatherForecast>
  planFeed: FeedState<OptimizationResult>
  onRefreshWeather: () => void
  onGeneratePlan: () => void
}) {
  const { farm } = snapshot
  const plan =
    mode === "live"
      ? planFeed.data?.plan ?? null
      : snapshot.pristine && data?.plan.farm_id === farm.id
        ? data.plan
        : null
  const weather =
    mode === "live" ? weatherFeed.data : snapshot.pristine ? data?.weather ?? null : null
  const weatherStale = Boolean(weather && weather.as_of < today)

  const approaching = farm.crops
    .filter(c => c.window_end >= today)
    .sort((a, b) => a.window_start.localeCompare(b.window_start))
  const todayRows = plan?.allocations.filter(a => a.harvest_day === today) ?? []
  const usedWorkers = todayRows.reduce((sum, row) => sum + row.workers, 0)
  const usedTruck =
    plan?.allocations
      .filter(a => a.sale_day === today)
      .reduce((sum, row) => sum + row.quantity_kg, 0) ?? 0

  return (
    <div className="page-stack command-centre">
      <Reveal className="page-heading">
        <div>
          <p className="eyebrow">
            <span className="status-dot" />{" "}
            {mode === "live" ? "REAL DATA MODE" : "DEMO MODE"}
          </p>
          <h1>A good day to plan ahead.</h1>
          <p className="muted">
            <MapPin size={14} />
            {farm.name} <span> / </span> {farm.district}, {farm.state}
          </p>
        </div>
        <div className="heading-actions">
          {mode === "live" && (
            <Button onClick={onGeneratePlan} disabled={planFeed.loading}>
              <Sparkles size={15} />{" "}
              {planFeed.loading ? "Generating plan…" : "Generate Harvest Plan"}
            </Button>
          )}
          <Button asChild variant="outline">
            <Link to="/app/farm">
              View my farm <ArrowUpRight size={16} />
            </Link>
          </Button>
        </div>
      </Reveal>

      <div className="command-overview">
        <Reveal className="returns-panel">
          <div className="section-top">
            <span>THE BIGGER PICTURE</span>
            <Leaf size={22} strokeWidth={1.2} />
          </div>
          <h2>Estimated net returns</h2>
          <strong className={"returns-number " + (!plan ? "no-plan" : "")}>
            {plan ? money(plan.totals.net_paise) : "Awaiting plan"}
          </strong>
          {planFeed.error && mode === "live" ? (
            <p className="error" role="alert">
              {planFeed.unavailable ? "Optimizer unavailable: " : "Optimization failed: "}
              {planFeed.error}
            </p>
          ) : (
            <p>
              {mode === "live"
                ? plan
                  ? `Live backend plan · Source: ${plan.source}${planFeed.lastUpdated ? ` · Updated ${planFeed.lastUpdated}` : ""}`
                  : "Click Generate Harvest Plan to run backend optimization"
                : plan
                  ? "Illustrative plan · Demo Mode"
                  : "A fresh backend plan is needed"}
            </p>
          )}
          <div className="returns-bottom">
            <div>
              <span>Approaching harvest</span>
              <strong>
                {approaching.length} <small>crop lots</small>
              </strong>
            </div>
            <div>
              <span>Operating budget</span>
              <strong>{money(farm.resources.operating_budget_paise)}</strong>
            </div>
            <Link to="/app/calendar" aria-label="View harvest plan">
              <ArrowUpRight size={23} />
            </Link>
          </div>
        </Reveal>

        <Reveal className="winter-outlook" delay={0.08}>
          <img
            src="/images/winter.webp"
            alt=""
            width="600"
            height="400"
            loading="lazy"
          />
          <div className="weather-content">
            <div className="section-top">
              <span>WINTER WATCH</span>
              {mode === "live" ? (
                <button
                  type="button"
                  className="icon-button"
                  onClick={onRefreshWeather}
                  disabled={weatherFeed.loading}
                  aria-label="Refresh weather"
                >
                  <RefreshCw size={16} />
                </button>
              ) : (
                <Snowflake size={20} />
              )}
            </div>
            {weatherFeed.loading && !weather ? (
              <div className="weather-empty" role="status">
                <h3>Loading weather…</h3>
                <p>Fetching forecast from backend.</p>
              </div>
            ) : weatherFeed.error && mode === "live" ? (
              <div className="weather-empty" role="alert">
                <h3>
                  {weatherFeed.unavailable
                    ? "Weather service unavailable"
                    : "Weather request failed"}
                </h3>
                <p>{weatherFeed.error}</p>
                <Button variant="outline" onClick={onRefreshWeather}>
                  Retry
                </Button>
              </div>
            ) : weather ? (
              <>
                <div className="weather-temperature">
                  <strong>{weather.days[0]?.min_temp_c}°</strong>
                  <div>
                    <span>Minimum temperature</span>
                    <span>
                      {dateLabel(weather.as_of)} · Source: {weather.source}
                      {weatherFeed.lastUpdated ? ` · ${weatherFeed.lastUpdated}` : ""}
                    </span>
                  </div>
                </div>
                {weatherStale && (
                  <div className="notice" role="status">
                    <AlertTriangle size={14} /> Stale forecast (as of{" "}
                    {dateLabel(weather.as_of)})
                  </div>
                )}
                <div className="weather-days">
                  {weather.days.slice(0, 3).map(day => (
                    <div key={day.day}>
                      <span>{dateLabel(day.day)}</span>
                      <Snowflake size={16} />
                      <strong>{day.min_temp_c}°</strong>
                      <small>Frost {day.frost_risk_pct}%</small>
                      <small>Rain {day.rain_mm} mm</small>
                    </div>
                  ))}
                </div>
              </>
            ) : (
              <div className="weather-empty">
                <h3>Weather not connected</h3>
                <p>Your location forecast will appear here.</p>
              </div>
            )}
          </div>
        </Reveal>
      </div>

      <div className="farm-command-grid">
        <Reveal>
          <FarmTwinSlot farmName={farm.name} crops={farm.crops.length}>
            <FarmDigitalTwin
              farm={farm}
              asOf={today}
              plan={plan}
              weather={weather ?? undefined}
            />
          </FarmTwinSlot>
        </Reveal>
        <Reveal className="readiness-panel" delay={0.12}>
          <div className="section-top">
            <div>
              <p className="eyebrow">COMING INTO SEASON</p>
              <h2>The next harvest windows</h2>
            </div>
            <CalendarDays size={19} />
          </div>
          {approaching.length ? (
            approaching.slice(0, 4).map(c => (
              <Link className="ready-crop" to="/app/farm" key={c.id}>
                <CropPhoto name={c.name} />
                <div>
                  <strong>{c.name}</strong>
                  <span>
                    {dateLabel(c.window_start)} – {dateLabel(c.window_end)}
                  </span>
                </div>
                <span
                  className={
                    c.window_start <= today ? "ready-label" : "maturing-label"
                  }
                >
                  {c.window_start <= today ? "In window" : "Maturing"}
                </span>
              </Link>
            ))
          ) : (
            <Empty title="No upcoming crops">
              <p>Add a crop lot to see its window here.</p>
            </Empty>
          )}
          <Link className="text-action" to="/app/farm">
            See all {farm.crops.length} crop lots <ArrowRight size={15} />
          </Link>
        </Reveal>
      </div>

      <Reveal className="resource-strip">
        <div className="resource-strip-title">
          <p className="eyebrow">WHAT YOU CAN WORK WITH</p>
          <h2>Resources today</h2>
          <Link to="/app/farm">
            Edit configuration <ArrowUpRight size={14} />
          </Link>
        </div>
        {[
          {
            icon: Users,
            title: "Available workers",
            value: farm.resources.workers,
            unit: "people",
            used: usedWorkers,
            capacity: farm.resources.workers,
            note: plan
              ? `${usedWorkers} assigned by ${mode === "live" ? "live" : "demo"} plan`
              : "Configured daily capacity",
          },
          {
            icon: Truck,
            title: "Daily transport",
            value: farm.resources.truck_kg_per_day,
            unit: "kg",
            used: usedTruck,
            capacity: farm.resources.truck_kg_per_day,
            note: plan
              ? `${usedTruck} kg scheduled today`
              : "Configured truck capacity",
          },
          {
            icon: Warehouse,
            title: "Cold storage",
            value: farm.resources.storage.capacity_kg,
            unit: "kg",
            used: null,
            capacity: farm.resources.storage.capacity_kg,
            note: "Current inventory not connected",
          },
        ].map(({ icon: Icon, ...r }) => (
          <div className="resource-item" key={r.title}>
            <div>
              <Icon size={19} />
              <span>{r.title}</span>
            </div>
            <strong>
              {r.value.toLocaleString("en-IN")} <small>{r.unit}</small>
            </strong>
            <div
              className={
                "resource-track " +
                (!plan || r.used === null ? "unknown-track" : "")
              }
              aria-label={r.title + " usage"}
            >
              <span
                style={{
                  width:
                    plan && r.used !== null && r.capacity
                      ? Math.min(100, (r.used / r.capacity) * 100) + "%"
                      : "0%",
                }}
              />
            </div>
            <small>{r.note}</small>
          </div>
        ))}
      </Reveal>

      <div className="activity-grid">
        <Reveal className="harvest-timeline">
          <div className="section-top">
            <div>
              <p className="eyebrow">THE DAYS AHEAD</p>
              <h2>Upcoming harvest activities</h2>
            </div>
            <Link to="/app/calendar">
              <ArrowUpRight size={20} />
            </Link>
          </div>
          {plan ? (
            <ol>
              {plan.allocations.map((a, i) => (
                <li key={i}>
                  <div className="activity-date">
                    <strong>{dateLabel(a.harvest_day).split(" ")[0]}</strong>
                    <span>
                      {dateLabel(a.harvest_day).split(" ").slice(1).join(" ")}
                    </span>
                  </div>
                  <div className="activity-line">
                    <span />
                  </div>
                  <div className="activity-description">
                    <strong>
                      Harvest{" "}
                      {farm.crops.find(c => c.id === a.crop_id)?.name ??
                        a.crop_id}
                    </strong>
                    <span>
                      {a.quantity_kg.toLocaleString("en-IN")} kg · {a.workers}{" "}
                      workers · {mode === "live" ? "Live schedule" : "Demo schedule"}
                    </span>
                  </div>
                  <ArrowUpRight size={15} />
                </li>
              ))}
            </ol>
          ) : (
            <Empty title="A fresh plan is needed">
              <p>
                Activities will appear after the planning service creates a
                schedule for this farm.
              </p>
            </Empty>
          )}
        </Reveal>

        <Reveal className="recommendation-panel" delay={0.08}>
          <span className="recommendation-icon">
            <Leaf size={23} />
          </span>
          <p className="eyebrow">A MOMENT TO CONSIDER</p>
          <h2>
            {approaching[0]
              ? approaching[0].name + " is on the horizon."
              : "Make space for your next crop."}
          </h2>
          <p>
            {mode === "live" && planFeed.data?.explanation?.summary
              ? planFeed.data.explanation.summary
              : approaching[0]
                ? "Its harvest window opens " +
                  dateLabel(approaching[0].window_start) +
                  ". Check your people and transport before confirming a schedule."
                : "Keep crop lots and resources up to date so your next plan starts with a clear picture."}
          </p>
          <div className="recommendation-note">
            {mode === "live" && plan
              ? "Backend optimization result"
              : "Window-based guidance · no optimization performed"}
          </div>
          <Button asChild variant="outline">
            <Link to="/app/farm">
              Review farm readiness <ArrowUpRight size={16} />
            </Link>
          </Button>
        </Reveal>
      </div>
    </div>
  )
}
