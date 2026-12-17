import { useEffect, useState } from "react"
import { createRoot } from "react-dom/client"
import { BrowserRouter, Navigate, Route, Routes, useNavigate } from "react-router-dom"
import { api, type Farm, type Snapshot } from "./services/api"
import { Landing } from "./pages/Landing"
import { Onboarding } from "./pages/Onboarding"
import { Dashboard, type Intelligence } from "./pages/Dashboard"
import { FarmPage } from "./pages/FarmPage"
import { Workspace } from "./pages/Workspace"
import { Simulator } from "./features/simulation/Simulator"
import { Card, Empty, IntegrationSlot } from "./components/shared"
import { Button } from "./components/ui/button"
import "./index.css"

export function App() {
  const navigate = useNavigate()
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null), [data, setData] = useState<Intelligence | null>(null)
  const [preview, setPreview] = useState<Farm | null>(null)
  const [loading, setLoading] = useState(true), [busy, setBusy] = useState(false), [error, setError] = useState("")
  useEffect(() => { Promise.all([api.load(), api.intelligence(), api.preview()]).then(([s,d,p]) => { setSnapshot(s); setData(d); setPreview(p) }).catch(e => setError(String(e.message))).finally(() => setLoading(false)) }, [])
  const today = snapshot?.farm.id === data?.plan.farm_id && data ? data.weather.as_of : new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata" }).format(new Date())
  async function save(value: Snapshot) {
    setBusy(true); setError("")
    try { setSnapshot(await api.save(value)) } catch (e) { setError(e instanceof Error ? e.message : "Could not save changes."); throw e } finally { setBusy(false) }
  }
  async function demo() {
    setBusy(true); setError("")
    try { setSnapshot(await api.demo()); navigate("/app/dashboard") } catch (e) { setError(e instanceof Error ? e.message : "Could not load demo.") } finally { setBusy(false) }
  }
  if (loading) return <div className="loading" role="status"><span className="spinner"/>Preparing your farm workspace…</div>
  return <>{error && <div className="global-error" role="alert">{error}<Button variant="ghost" onClick={() => setError("")}>Dismiss</Button></div>}<Routes>
    <Route path="/" element={<Landing demo={() => void demo()} busy={busy} error={error} preview={preview} data={data}/>}/>
    <Route path="/onboarding" element={<Onboarding choices={preview?.crops} onComplete={async s => { await save(s); navigate("/app/dashboard") }}/>}/>
    <Route path="/app" element={snapshot ? <Workspace today={today} demo={snapshot.pristine}/> : <Navigate to="/" replace/>}>
      <Route index element={<Navigate to="dashboard" replace/>}/>
      <Route path="dashboard" element={snapshot && <Dashboard snapshot={snapshot} data={data} today={today}/>}/>
      <Route path="farm" element={snapshot && <FarmPage snapshot={snapshot} save={save} busy={busy} today={today} data={data}/>}/>
      <Route path="simulator" element={snapshot && <Simulator snapshot={snapshot} today={today} data={data}/>}/>
      <Route path="calendar" element={<div className="page-stack"><div><p className="eyebrow">Every crop has a window</p><h1>Harvest Calendar</h1><p className="muted">A shared view of harvest days, dispatches and capacity.</p></div><IntegrationSlot kind="harvest-calendar"/></div>}/>
      {["markets","crisis","assistant"].map((path,i) => <Route key={path} path={path} element={<div className="page-stack"><div><p className="eyebrow">Your intelligence workspace</p><h1>{["Markets","Winter Crisis","AI Assistant"][i]}</h1></div><Card><Empty title={["Understand your markets","Prepare for the unexpected","Grounded answers for your farm"][i]}><p>{["Dated market prices and demand will connect here.","Weather and resource disruptions will connect to replanning here.","Evidence-based explanations will connect here."][i]}</p><span className="badge">Service integration pending</span></Empty></Card></div>}/>)}
    </Route>
    <Route path="*" element={<Empty title="This path is still unplanted"><Button onClick={() => navigate("/")}>Back to home</Button></Empty>}/>
  </Routes></>
}
createRoot(document.getElementById("root")!).render(<BrowserRouter><App/></BrowserRouter>)
