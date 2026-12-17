import { useCallback, useEffect, useState } from "react"
import { createRoot } from "react-dom/client"
import { BrowserRouter, Navigate, Route, Routes, useNavigate } from "react-router-dom"
import {
  api,
  ApiError,
  liveApi,
  type DataMode,
  type Farm,
  type Markets,
  type OptimizationResult,
  type SimulateRequest,
  type Snapshot,
  type WeatherForecast,
} from "./services/api"
import { Landing } from "./pages/Landing"
import { Onboarding } from "./pages/Onboarding"
import { Dashboard, type Intelligence } from "./pages/Dashboard"
import { FarmPage } from "./pages/FarmPage"
import { MarketsPage, type FeedState } from "./pages/MarketsPage"
import { SimulatorPage } from "./pages/SimulatorPage"
import { Workspace } from "./pages/Workspace"
import { Card, Empty, IntegrationSlot } from "./components/shared"
import { Button } from "./components/ui/button"
import "./index.css"

const MODE_KEY = "harvestclock.mode.v1"

function emptyFeed<T>(): FeedState<T> {
  return { data: null, loading: false, error: null, unavailable: false, lastUpdated: null }
}

function nowTimeLabel() {
  return new Date().toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", second: "2-digit" })
}

export function App() {
  const navigate = useNavigate()
  const [mode, setMode] = useState<DataMode>(() =>
    localStorage.getItem(MODE_KEY) === "live" ? "live" : "demo"
  )
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null)
  const [data, setData] = useState<Intelligence | null>(null)
  const [preview, setPreview] = useState<Farm | null>(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")

  const [liveFarmId, setLiveFarmId] = useState<string>("farm-1")
  const [weatherFeed, setWeatherFeed] = useState<FeedState<WeatherForecast>>(emptyFeed)
  const [marketsFeed, setMarketsFeed] = useState<FeedState<Markets>>(emptyFeed)
  const [planFeed, setPlanFeed] = useState<FeedState<OptimizationResult>>(emptyFeed)

  const loadLiveFeeds = useCallback(async (farmId: string) => {
    setWeatherFeed(prev => ({ ...prev, loading: true, error: null, unavailable: false }))
    setMarketsFeed(prev => ({ ...prev, loading: true, error: null, unavailable: false }))

    const [weatherRes, marketsRes] = await Promise.allSettled([
      liveApi.getWeather(farmId),
      liveApi.getMarkets(farmId),
    ])

    if (weatherRes.status === "fulfilled") {
      setWeatherFeed({
        data: weatherRes.value,
        loading: false,
        error: null,
        unavailable: false,
        lastUpdated: nowTimeLabel(),
      })
    } else {
      const err = weatherRes.reason
      setWeatherFeed({
        data: null,
        loading: false,
        error: err instanceof Error ? err.message : "Failed to load weather",
        unavailable: err instanceof ApiError ? err.isUnavailable : true,
        lastUpdated: null,
      })
    }

    if (marketsRes.status === "fulfilled") {
      setMarketsFeed({
        data: marketsRes.value,
        loading: false,
        error: null,
        unavailable: false,
        lastUpdated: nowTimeLabel(),
      })
    } else {
      const err = marketsRes.reason
      setMarketsFeed({
        data: null,
        loading: false,
        error: err instanceof Error ? err.message : "Failed to load markets",
        unavailable: err instanceof ApiError ? err.isUnavailable : true,
        lastUpdated: null,
      })
    }
  }, [])

  useEffect(() => {
    let active = true
    setLoading(true)
    setError("")

    if (mode === "demo") {
      Promise.all([api.load(), api.intelligence(), api.preview()])
        .then(([s, d, p]) => {
          if (!active) return
          setSnapshot(s)
          setData(d)
          setPreview(p)
          setWeatherFeed({
            data: s?.pristine ? d.weather : null,
            loading: false,
            error: null,
            unavailable: false,
            lastUpdated: s?.pristine ? "Demo fixture" : null,
          })
          setMarketsFeed({
            data: s?.pristine ? d.markets : null,
            loading: false,
            error: null,
            unavailable: false,
            lastUpdated: s?.pristine ? "Demo fixture" : null,
          })
          setPlanFeed(emptyFeed())
        })
        .catch(e => {
          if (active) setError(String(e instanceof Error ? e.message : e))
        })
        .finally(() => {
          if (active) setLoading(false)
        })
    } else {
      // Real Data Mode: never read synthetic fixtures or localStorage business data.
      setData(null)
      setPreview(null)
      setPlanFeed(emptyFeed())
      liveApi
        .getFarm(liveFarmId)
        .then(farm => {
          if (!active) return
          setSnapshot({ farm, areaHa: null, pristine: false })
          return loadLiveFeeds(farm.id)
        })
        .catch(e => {
          if (!active) return
          setSnapshot(null)
          setError(e instanceof Error ? e.message : "Could not load farm from backend.")
        })
        .finally(() => {
          if (active) setLoading(false)
        })
    }

    return () => {
      active = false
    }
  }, [mode, liveFarmId, loadLiveFeeds])

  function handleModeChange(next: DataMode) {
    localStorage.setItem(MODE_KEY, next)
    setMode(next)
  }

  const today =
    mode === "demo" && snapshot?.farm.id === data?.plan.farm_id && data
      ? data.weather.as_of
      : mode === "live" && weatherFeed.data?.as_of
        ? weatherFeed.data.as_of
        : new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata" }).format(new Date())

  async function save(value: Snapshot) {
    setBusy(true)
    setError("")
    try {
      if (mode === "demo") {
        setSnapshot(await api.save(value))
      } else {
        const created = await liveApi.createFarm({
          name: value.farm.name,
          district: value.farm.district,
          state: value.farm.state,
          latitude: value.farm.latitude,
          longitude: value.farm.longitude,
          timezone: value.farm.timezone,
          currency: value.farm.currency,
          resources: value.farm.resources,
          source: "live",
        })
        setLiveFarmId(created.id)
        setSnapshot({ farm: created, areaHa: value.areaHa, pristine: false })
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save changes.")
      throw e
    } finally {
      setBusy(false)
    }
  }

  async function demo() {
    setBusy(true)
    setError("")
    try {
      localStorage.setItem(MODE_KEY, "demo")
      setMode("demo")
      setSnapshot(await api.demo())
      navigate("/app/dashboard")
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load demo.")
    } finally {
      setBusy(false)
    }
  }

  async function handleGeneratePlan() {
    if (!snapshot) return
    if (mode !== "live") return
    setPlanFeed(prev => ({ ...prev, loading: true, error: null, unavailable: false }))
    try {
      const throughDate = new Date(today + "T00:00:00+05:30")
      throughDate.setDate(throughDate.getDate() + 7)
      const through = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata" }).format(throughDate)
      const result = await liveApi.optimize({
        farm_id: snapshot.farm.id,
        as_of: today,
        through,
      })
      setPlanFeed({
        data: result,
        loading: false,
        error: null,
        unavailable: false,
        lastUpdated: nowTimeLabel(),
      })
    } catch (e) {
      setPlanFeed(prev => ({
        ...prev,
        loading: false,
        error: e instanceof Error ? e.message : "Optimization failed.",
        unavailable: e instanceof ApiError ? e.isUnavailable : true,
      }))
    }
  }

  async function handleSimulate(req: SimulateRequest) {
    if (mode !== "live") {
      throw new Error("Switch to Real Data Mode to run live backend simulations.")
    }
    return liveApi.simulate(req)
  }

  if (loading) {
    return (
      <div className="loading" role="status">
        <span className="spinner" />
        Preparing your farm workspace…
      </div>
    )
  }

  return (
    <>
      {error && (
        <div className="global-error" role="alert">
          {error}
          <Button variant="ghost" onClick={() => setError("")}>
            Dismiss
          </Button>
        </div>
      )}
      <Routes>
        <Route
          path="/"
          element={<Landing demo={() => void demo()} busy={busy} error={error} preview={preview} data={data} />}
        />
        <Route
          path="/onboarding"
          element={
            <Onboarding
              choices={preview?.crops}
              onComplete={async s => {
                await save(s)
                navigate("/app/dashboard")
              }}
            />
          }
        />
        <Route
          path="/app"
          element={
            snapshot || mode === "live" ? (
              <Workspace today={today} mode={mode} onModeChange={handleModeChange} />
            ) : (
              <Navigate to="/" replace />
            )
          }
        >
          <Route index element={<Navigate to="dashboard" replace />} />
          <Route
            path="dashboard"
            element={
              snapshot ? (
                <Dashboard
                  snapshot={snapshot}
                  data={data}
                  today={today}
                  mode={mode}
                  weatherFeed={weatherFeed}
                  planFeed={planFeed}
                  onRefreshWeather={() => void loadLiveFeeds(snapshot.farm.id)}
                  onGeneratePlan={() => void handleGeneratePlan()}
                />
              ) : (
                <Card>
                  <Empty title="No live farm loaded">
                    <p>{error || "Create a farm in onboarding or switch to Demo Mode."}</p>
                    <Button onClick={() => navigate("/onboarding")}>Set up farm</Button>
                  </Empty>
                </Card>
              )
            }
          />
          <Route
            path="farm"
            element={
              snapshot ? (
                <FarmPage snapshot={snapshot} save={save} busy={busy} today={today} data={data} />
              ) : (
                <Card>
                  <Empty title="No live farm loaded">
                    <p>Create a farm in onboarding or switch to Demo Mode.</p>
                  </Empty>
                </Card>
              )
            }
          />
          <Route
            path="calendar"
            element={
              <div className="page-stack">
                <div>
                  <p className="eyebrow">Every crop has a window</p>
                  <h1>Harvest Calendar</h1>
                  <p className="muted">A shared view of harvest days, dispatches and capacity.</p>
                </div>
                <IntegrationSlot kind="harvest-calendar" />
              </div>
            }
          />
          <Route
            path="markets"
            element={
              <MarketsPage
                mode={mode}
                crops={snapshot?.farm.crops ?? []}
                feed={marketsFeed}
                today={today}
                onRefresh={() => {
                  if (snapshot) void loadLiveFeeds(snapshot.farm.id)
                }}
              />
            }
          />
          <Route
            path="simulator"
            element={
              <SimulatorPage
                mode={mode}
                farmId={snapshot?.farm.id ?? liveFarmId}
                crops={snapshot?.farm.crops ?? []}
                markets={marketsFeed.data}
                today={today}
                onSimulate={handleSimulate}
              />
            }
          />
          {["crisis", "assistant"].map((path, i) => (
            <Route
              key={path}
              path={path}
              element={
                <div className="page-stack">
                  <div>
                    <p className="eyebrow">Your intelligence workspace</p>
                    <h1>{["Winter Crisis", "AI Assistant"][i]}</h1>
                  </div>
                  <Card>
                    <Empty title={["Prepare for the unexpected", "Grounded answers for your farm"][i]}>
                      <p>
                        {[
                          "Weather and resource disruptions will connect to replanning here.",
                          "Evidence-based explanations will connect here.",
                        ][i]}
                      </p>
                      <span className="badge">Service integration pending</span>
                    </Empty>
                  </Card>
                </div>
              }
            />
          ))}
        </Route>
        <Route
          path="*"
          element={
            <Empty title="This path is still unplanted">
              <Button onClick={() => navigate("/")}>Back to home</Button>
            </Empty>
          }
        />
      </Routes>
    </>
  )
}

createRoot(document.getElementById("root")!).render(
  <BrowserRouter>
    <App />
  </BrowserRouter>
)
