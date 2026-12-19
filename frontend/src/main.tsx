import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react"
import { createRoot } from "react-dom/client"
import { BrowserRouter, Link, Navigate, Route, Routes, useNavigate, useSearchParams } from "react-router-dom"
import {
  api,
  auth,
  type Account,
  ApiError,
  cropInput,
  liveApi,
  type DataMode,
  type Farm,
  type FarmAdvisoriesResponse,
  type Markets,
  type OptimizationResult,
  type ReplanRequest,
  type SimulateRequest,
  type Snapshot,
  type WeatherForecast,
} from "./services/api"
import { AccountPage, FarmChooser } from "./pages/AccountPage"
import { Landing } from "./pages/Landing"
import { Onboarding } from "./pages/Onboarding"
import { Dashboard } from "./pages/Dashboard"
import { WEATHER_PLACES, type Intelligence } from "./services/weatherPlaces"
import { AssistantPage } from "./pages/AssistantPage"
import { FarmPage } from "./pages/FarmPage"
import { MarketsPage, type FeedState } from "./pages/MarketsPage"
import { SimulatorPage } from "./pages/SimulatorPage"
import { Workspace } from "./pages/Workspace"

import { Simulator } from "./features/simulation/Simulator"
import { WastePage } from "./pages/WastePage"
import { CrisisPage } from "./features/crisis"
import { IrrigationPage } from "./features/irrigation"
import { Empty } from "./components/shared"
import { CalendarView } from "./features/calendar"
import { Button } from "./components/ui/button"
import "./index.css"

const MODE_KEY = "harvestclock.mode.v1"
const FARM_KEY = "harvestclock.selectedBackendFarm"
const WEATHER_PLACE_KEY = "harvestclock.weatherPlace.v1"

function emptyFeed<T>(): FeedState<T> {
  return { data: null, loading: false, error: null, unavailable: false, lastUpdated: null }
}

function nowTimeLabel() {
  return new Date().toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", second: "2-digit" })
}

function FarmApp({ account, restoring }: { account: Account | null; restoring: boolean }) {
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const liveOnboarding = params.get("mode") === "live"
  const [mode, setMode] = useState<DataMode>(() =>
    localStorage.getItem(MODE_KEY) === "live" ? "live" : "demo"
  )
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null)
  const [data, setData] = useState<Intelligence | null>(null)
  const [preview, setPreview] = useState<Farm | null>(null)
  const [previewData, setPreviewData] = useState<Intelligence | null>(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")

  const farmKey = account ? `${FARM_KEY}.${account.id}` : ""
  const [liveFarmId, setLiveFarmId] = useState(() => farmKey ? localStorage.getItem(farmKey) ?? "" : "")
  function openFarm(farm: Farm) {
    localStorage.setItem(farmKey, farm.id)
    setLiveFarmId(farm.id)
    localStorage.setItem(MODE_KEY, "live")
    farmRevision.current += 1
    workspaceRevision.current += 1
    setPlanStale(false)
    setMode("live")
    navigate("/app/dashboard")
  }
  const [planStale, setPlanStale] = useState(false)
  const farmRevision = useRef(0)
  const workspaceRevision = useRef(0)
  const pendingOnboarding = useRef<{ localId: string; backendId: string } | null>(null)
  const [weatherFeed, setWeatherFeed] = useState<FeedState<WeatherForecast>>(emptyFeed)
  const [marketsFeed, setMarketsFeed] = useState<FeedState<Markets>>(emptyFeed)
  const [advisories, setAdvisories] = useState<FarmAdvisoriesResponse | null>(null)
  const [planFeed, setPlanFeed] = useState<FeedState<OptimizationResult>>(emptyFeed)
  const [confirmedCrisisEvents, setConfirmedCrisisEvents] = useState<ReplanRequest["event"][]>([])
  const [weatherPlaceId, setWeatherPlaceId] = useState(() => localStorage.getItem(WEATHER_PLACE_KEY) ?? "farm")

  const weatherCoordsFor = useCallback((placeId: string) => {
    const place = WEATHER_PLACES.find(p => p.id === placeId)
    return place ? { latitude: place.latitude, longitude: place.longitude } : undefined
  }, [])

  useEffect(() => {
    let active = true
    void Promise.all([api.preview(), api.intelligence()]).then(([farm, intelligence]) => {
      if (active) {
        setPreview(farm)
        setPreviewData(intelligence)
      }
    }).catch(() => {
      if (active) {
        setPreview(null)
        setPreviewData(null)
      }
    })
    return () => { active = false }
  }, [])

  const loadLiveFeeds = useCallback(async (farmId: string, placeId = weatherPlaceId) => {
    const workspace = workspaceRevision.current
    setWeatherFeed(prev => ({ ...prev, loading: true, error: null, unavailable: false }))
    setMarketsFeed(prev => ({ ...prev, loading: true, error: null, unavailable: false }))

    const [weatherRes, marketsRes, advisoriesRes] = await Promise.allSettled([
      liveApi.getWeather(farmId, weatherCoordsFor(placeId)),
      liveApi.getMarkets(farmId),
      liveApi.getAdvisories(farmId, weatherCoordsFor(placeId)),
    ])
    if (workspace !== workspaceRevision.current) return
    if (advisoriesRes.status === "fulfilled") {
      setAdvisories(advisoriesRes.value)
    }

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
  }, [weatherCoordsFor, weatherPlaceId])

  useEffect(() => {
    let active = true
    setLoading(true)
    setError("")

    if (mode === "demo") {
      Promise.all([api.load(), api.intelligence()])
        .then(([s, d]) => {
          if (!active) return
          setSnapshot(s)
          setData(d)
          setWeatherFeed({ ...emptyFeed<WeatherForecast>(), data: s?.pristine ? d.weather : null })
          setAdvisories(null)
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
    } else if (!account || !liveFarmId) {
      setSnapshot(null)
      setLoading(false)
    } else {
      // Real Data Mode: never read synthetic fixtures or localStorage business data.
      setData(null)
      setPlanFeed(emptyFeed())
      liveApi
        .getFarm(liveFarmId)
        .then(async farm => {
          if (!active) return
          setSnapshot({ farm, areaHa: null, pristine: false })
          const [, savedRes] = await Promise.allSettled([
            loadLiveFeeds(farm.id),
            liveApi.listPlans(farm.id),
          ])
          if (!active || savedRes.status !== "fulfilled") return
          const plans = savedRes.value.plans
          if (!plans.length) return
          const chosen = plans.find(p => p.status === "approved") ?? plans[0]
          setPlanFeed(prev =>
            prev.data?.plan.farm_id === farm.id
              ? prev
              : {
                  ...emptyFeed<OptimizationResult>(),
                  data: {
                    plan: chosen.plan,
                    explanation: chosen.explanation,
                    warnings: chosen.warnings,
                  },
                  lastUpdated: nowTimeLabel(),
                },
          )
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
  }, [mode, liveFarmId, loadLiveFeeds, account])

  function handleModeChange(next: DataMode) {
    if (next === "live" && (!account || !liveFarmId)) {
      navigate(account ? "/farms" : "/login")
      return
    }
    if (next !== mode) {
      farmRevision.current += 1
      workspaceRevision.current += 1
    }
    localStorage.setItem(MODE_KEY, next)
    setMode(next)
    setPlanStale(false)
  }

  const today =
    mode === "demo" && snapshot?.farm.id === data?.plan.farm_id && data
      ? data.weather.as_of
      : mode === "live" && weatherFeed.data?.as_of
        ? weatherFeed.data.as_of
        : new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata" }).format(new Date())

  async function save(value: Snapshot) {
    const workspace = workspaceRevision.current
    setBusy(true)
    setError("")
    try {
      if (mode === "demo") {
        const saved = await api.save(value)
        if (workspace === workspaceRevision.current) setSnapshot(saved)
        return
      }
      if (!snapshot || snapshot.farm.id !== value.farm.id) throw new Error("No active backend farm.")
      const current = snapshot.farm
      const next = value.farm
      let farm: Farm
      if (JSON.stringify(current.resources) !== JSON.stringify(next.resources)) {
        const resources = await liveApi.replaceResources(current.id, next.resources)
        farm = { ...current, resources }
      } else {
        const removed = current.crops.find(crop => !next.crops.some(item => item.id === crop.id))
        const changedList = next.crops.filter(crop =>
          JSON.stringify(crop) !== JSON.stringify(current.crops.find(item => item.id === crop.id)))
        if (removed) {
          farm = await liveApi.deleteCrop(current.id, removed.id)
        } else if (changedList.length) {
          let updatedCrops = [...current.crops]
          for (const changed of changedList) {
            const exists = updatedCrops.some(item => item.id === changed.id)
            const body = cropInput(changed, current.source)
            const crop = exists
              ? await liveApi.replaceCrop(current.id, changed.id, body)
              : await liveApi.addCrop(current.id, body)
            updatedCrops = exists ? updatedCrops.map(item => item.id === crop.id ? crop : item) : [...updatedCrops, crop]
          }
          farm = { ...current, crops: updatedCrops }
        } else {
          return
        }
      }
      if (workspace !== workspaceRevision.current) return
      setSnapshot({ ...value, farm })
      farmRevision.current += 1
      setPlanStale(true)
      void loadLiveFeeds(farm.id)
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save changes.")
      throw e
    } finally {
      setBusy(false)
    }
  }

  async function finishOnboarding(value: Snapshot) {
    if (!liveOnboarding && mode === "demo") {
      await save(value)
    } else {
      const { id, crops, ...fields } = value.farm
      const pending = pendingOnboarding.current
      const farm = pending?.localId === id
        ? await liveApi.getFarm(pending.backendId)
        : await liveApi.createFarm({ ...fields, source: "live" })
      pendingOnboarding.current = { localId: id, backendId: farm.id }
      for (const crop of crops) {
        if (!farm.crops.some(item => item.name.toLowerCase() === crop.name.toLowerCase())) {
          await liveApi.addCrop(farm.id, cropInput(crop, "live"))
        }
      }
      pendingOnboarding.current = null
      openFarm(farm)
      return
    }
    navigate("/app/dashboard")
  }

  async function demo() {
    setBusy(true)
    setError("")
    try {
      handleModeChange("demo")
      setSnapshot(await api.demo())
      navigate("/app/dashboard")
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load demo.")
    } finally {
      setBusy(false)
    }
  }

  function selectPlan(result: OptimizationResult, stale = false) {
    setPlanFeed({ ...emptyFeed<OptimizationResult>(), data: result, lastUpdated: nowTimeLabel() })
    setPlanStale(stale)
  }

  async function handleGeneratePlan() {
    if (!snapshot) return
    if (mode !== "live") return
    const revision = farmRevision.current
    const workspace = workspaceRevision.current
    setPlanFeed(prev => ({ ...prev, loading: true, error: null, unavailable: false }))
    try {
      const throughDate = new Date(today + "T00:00:00+05:30")
      throughDate.setDate(throughDate.getDate() + 7)
      const maxWindowEnd = snapshot.farm.crops.reduce((latest, c) => (c.window_end > latest ? c.window_end : latest), today)
      const maxHorizonDate = new Date(today + "T00:00:00+05:30")
      maxHorizonDate.setDate(maxHorizonDate.getDate() + 14)
      const minThrough = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata" }).format(throughDate)
      const maxThrough = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata" }).format(maxHorizonDate)
      const through = maxWindowEnd > minThrough ? (maxWindowEnd < maxThrough ? maxWindowEnd : maxThrough) : minThrough
      const result = await liveApi.optimize({
        farm_id: snapshot.farm.id,
        as_of: today,
        through,
      })
      if (workspace === workspaceRevision.current) selectPlan(result, revision !== farmRevision.current)
    } catch (e) {
      setPlanFeed(prev => ({
        ...prev,
        loading: false,
        error: e instanceof Error ? e.message : "Optimization failed.",
        unavailable: e instanceof ApiError ? e.isUnavailable : true,
      }))
    }
  }

  function handleApproveRevisedPlan(
    result: OptimizationResult,
    event: ReplanRequest["event"],
  ) {
    setPlanFeed({
      data: result,
      loading: false,
      error: null,
      unavailable: false,
      lastUpdated: nowTimeLabel(),
    })
    if (mode === "demo") {
      setData(prev => (prev ? { ...prev, plan: result.plan, result } : prev))
    }
    setConfirmedCrisisEvents(prev => [...prev, event])
  }

  async function handleApprovePlan(planId: string) {
    if (!snapshot || mode !== "live") return
    setPlanFeed(prev => ({ ...prev, loading: true, error: null }))
    try {
      const approved = await liveApi.approvePlan(planId, snapshot.farm.id)
      setPlanFeed(prev =>
        prev.data
          ? { ...prev, loading: false, data: { ...prev.data, plan: approved }, lastUpdated: nowTimeLabel() }
          : { ...prev, loading: false }
      )
    } catch (e) {
      setPlanFeed(prev => ({
        ...prev,
        loading: false,
        error: e instanceof Error ? e.message : "Could not approve plan.",
        unavailable: e instanceof ApiError ? e.isUnavailable : false,
      }))
    }
  }
  if (loading || (restoring && mode === "live")) return <div className="loading" role="status"><span className="spinner"/>Preparing your farm workspace…</div>
  return <>{error && <div className="global-error" role="alert">{error}<Button variant="ghost" onClick={() => setError("")}>Dismiss</Button></div>}<Routes>
    <Route path="/" element={<Landing demo={() => void demo()} busy={busy} error={error}
      preview={preview} data={previewData} signedIn={Boolean(account)}/>}/>
    <Route path="/login" element={restoring ? <p role="status">Checking your session…</p> : <AccountPage key="login" action="login" account={account}/>}/>
    <Route path="/signup" element={restoring ? <p role="status">Checking your session…</p> : <AccountPage key="signup" action="register" account={account}/>}/>
    <Route path="/logout" element={restoring ? <p role="status">Checking your session…</p> : <AccountPage key="logout" action="logout" account={account}/>}/>
    <Route path="/farms" element={restoring ? <p role="status">Checking your session…</p> : account ? <FarmChooser onSelect={openFarm}/> : <Navigate to="/login" replace/>}/>
    <Route path="/onboarding" element={(liveOnboarding || mode === "live") && !account
      ? (restoring ? <p role="status">Checking your session…</p> : <Navigate to="/login" replace/>)
      : <Onboarding choices={preview?.crops} live={liveOnboarding || mode === "live"} onComplete={finishOnboarding}/>}/>
    <Route path="/app" element={mode === "live" && !account ? <Navigate to="/login" replace/>
      : snapshot ? <Workspace today={today} mode={mode} source={snapshot.farm.source} onModeChange={handleModeChange} signedIn={Boolean(account)}/>
      : <Navigate to={mode === "live" ? "/farms" : "/"} replace/>}>
      <Route index element={<Navigate to="dashboard" replace/>}/>
      <Route path="dashboard" element={snapshot && <Dashboard
        snapshot={snapshot}
        data={data}
        today={today}
        mode={mode}
        weatherFeed={weatherFeed}
        planFeed={planStale ? { ...planFeed, data: null } : planFeed}
        advisories={advisories}
        weatherPlaceId={weatherPlaceId}
        onSelectWeatherPlace={mode === "live" ? placeId => {
          localStorage.setItem(WEATHER_PLACE_KEY, placeId)
          setWeatherPlaceId(placeId)
        } : undefined}
        onRefreshWeather={mode === "live" ? () => void loadLiveFeeds(snapshot.farm.id) : undefined}
        onGeneratePlan={() => void handleGeneratePlan()}
        onApprovePlan={planId => void handleApprovePlan(planId)}
        simulatedEvents={confirmedCrisisEvents}
      />}/>
      <Route path="farm" element={snapshot && <FarmPage snapshot={snapshot} save={save} busy={busy} today={today} data={data}/>}/>
      <Route path="simulator" element={snapshot && (mode === "live"
        ? <SimulatorPage
            mode={mode}
            source={snapshot.farm.source}
            farmId={snapshot.farm.id}
            crops={snapshot.farm.crops}
            resources={snapshot.farm.resources}
            markets={marketsFeed.data}
            today={today}
            activePlan={planFeed.data?.plan.farm_id === snapshot.farm.id ? planFeed.data.plan : null}
            planStale={planStale}
            onSimulate={(request: SimulateRequest) => liveApi.simulate(request)}
          />
        : <Simulator snapshot={snapshot} today={today} data={data}/>
      )}/>
      <Route path="markets" element={snapshot && <MarketsPage
        mode={mode}
        crops={snapshot.farm.crops}
        feed={marketsFeed}
        today={today}
        onRefresh={() => { if (mode === "live") void loadLiveFeeds(snapshot.farm.id) }}
      />}/>
      <Route path="calendar" element={snapshot && <CalendarView
        snapshot={snapshot} connected={mode === "live"} result={planFeed.data ?? data?.result ?? null}
        today={today}
        stale={mode === "live" ? planStale : !snapshot.pristine}
        markets={marketsFeed.data ?? data?.markets} weather={weatherFeed.data ?? data?.weather}
        onSelectPlan={selectPlan}
        onPlanDeleted={planId => {
          setPlanFeed(prev => (prev.data?.plan.id === planId ? emptyFeed<OptimizationResult>() : prev))
        }}/>}/>
      <Route path="irrigation" element={snapshot && <IrrigationPage farmId={snapshot.farm.id}/>}/>
      <Route path="crisis" element={snapshot && <CrisisPage
        key={snapshot.farm.id} farm={snapshot.farm} result={planFeed.data} stale={planStale}
        markets={marketsFeed.data} weather={weatherFeed.data ?? data?.weather} today={today} connected={mode === "live"}
        onConnect={() => handleModeChange("live")} onGenerate={() => void handleGeneratePlan()}
        generating={planFeed.loading} planError={planFeed.error} onApproved={handleApproveRevisedPlan}/>}/>
      <Route path="waste" element={snapshot && <WastePage key={mode + ":" + snapshot.farm.id}
        farmId={snapshot.farm.id} farmName={snapshot.farm.name} mode={mode}
        farmCrops={snapshot.farm.crops} markets={mode === "demo" && snapshot.pristine ? data?.markets ?? null : null}/>}/>
      <Route path="assistant" element={snapshot && (mode === "live" ? <AssistantPage farm={snapshot.farm}/> : <Empty title="AI Assistant"><p>Open a private farm to use the assistant.</p><Link to={account ? "/farms" : "/login"}>{account ? "Your farms" : "Sign in"}</Link></Empty>)}/>
    </Route>
    <Route path="*" element={<Empty title="This path is still unplanted"><Button onClick={() => navigate("/")}>Back to home</Button></Empty>}/>
  </Routes></>
}

export function App() {
  const account = useSyncExternalStore(auth.subscribe, auth.account)
  const [restoring, setRestoring] = useState(true)
  useEffect(() => {
    void auth.restore().catch(() => null).finally(() => setRestoring(false))
  }, [])
  return <FarmApp key={account?.id ?? "guest"} account={account} restoring={restoring}/>
}

createRoot(document.getElementById("root")!).render(
  <BrowserRouter>
    <App />
  </BrowserRouter>
)
