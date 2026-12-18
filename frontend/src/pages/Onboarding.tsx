import { useState, type FormEvent } from "react"
import { Link } from "react-router-dom"
import { ArrowLeft, Check } from "lucide-react"
import { AnimatePresence, motion, useReducedMotion } from "framer-motion"
import { Brand, Card, Field } from "../components/shared"
import { Button } from "../components/ui/button"
import { CropForm, ResourceForm } from "../components/forms"
import type { Snapshot, Farm, Crop } from "../services/api"
import { money } from "../services/api"

export function Onboarding({ onComplete, choices, live = false }: { onComplete: (value: Snapshot) => Promise<void>; choices?: Crop[]; live?: boolean }) {
  const reduced = useReducedMotion()
  const [step, setStep] = useState(0), [adding, setAdding] = useState(false), [error, setError] = useState(""), [busy, setBusy] = useState(false)
  const [farm, setFarm] = useState<Farm>({ id: crypto.randomUUID(), name: "", state: "", district: "", latitude: 0, longitude: 0, timezone: "Asia/Kolkata", currency: "INR", source: "demo", crops: [], resources: { workers: 0, truck_kg_per_day: 0, operating_budget_paise: 0, storage: { capacity_kg: 0, cost_paise_per_kg_day: 0 } } })
  const [area, setArea] = useState<number | null>(null)
  function location(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const f = new FormData(event.currentTarget)
    const name = String(f.get("name")).trim(), state = String(f.get("state")).trim(), district = String(f.get("district")).trim()
    if (!name || !state || !district) { setError("Enter your farm name, state and district."); return }
    setFarm({ ...farm, name, state, district, latitude: Number(f.get("latitude")), longitude: Number(f.get("longitude")) }); setArea(Number(f.get("area"))); setError(""); setStep(1)
  }
  async function finish() {
    setBusy(true); setError("")
    try { await onComplete({ farm, areaHa: area, pristine: false }) } catch (e) { setError(e instanceof Error ? e.message : "Could not save your farm.") } finally { setBusy(false) }
  }
  return <div className="onboarding"><header className="public-header"><Link to="/"><Brand/></Link><Link to="/" className="text-link"><ArrowLeft size={16}/> Back home</Link></header>
    <div className="onboarding-layout"><aside className="onboarding-aside"><img src="/images/winter.webp" alt="Quiet winter fields in the morning mist" width="600" height="1000"/><div><p className="eyebrow">A SEASON OF POSSIBILITIES</p><h2>Know your land.<br/>Find your moment.</h2><p>A thoughtful plan starts with the farm you know best.</p><div className="onboarding-aside-summary"><span>{farm.name || "Your next chapter"}</span><strong>{farm.crops.length} crop lots added</strong><span>{farm.district || "Your farm, in focus"}</span></div></div><small>Illustrative winter landscape</small></aside><main className="onboarding-main"><p className="eyebrow">LET’S GROW A CLEARER PICTURE</p><h1>Make room for a smarter season.</h1><p className="muted">Set up your farm in four small steps. You can edit everything later.</p>
    <ol className="steps">{["Your farm", "Your crops", "Resources", "Review"].map((name, i) => <li key={name} className={i === step ? "active" : ""}><span>{i < step ? <Check size={14}/> : i + 1}</span>{name}</li>)}</ol>
    <div className="step-progress" aria-hidden="true"><motion.span animate={{ width: ((step + 1) / 4 * 100) + "%" }} transition={{ duration: reduced ? 0 : 0.25 }}/></div>
    <AnimatePresence mode="wait" initial={false}><motion.div key={step} initial={reduced ? false : { opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: reduced ? 0 : 0.15 }}><Card title={["Tell us about your farm", "What are you growing?", "What can you work with?", "Ready for the season"][step]}>
    {step === 0 && <form onSubmit={location} className="form-stack"><div className="form-grid">
      <Field label="Farm name"><input name="name" maxLength={2000} required defaultValue={farm.name}/></Field>
      <Field label="Area (hectares)"><input name="area" type="number" min="0.01" step="0.01" required defaultValue={area ?? ""}/></Field>
      <Field label="State"><input name="state" maxLength={2000} required defaultValue={farm.state}/></Field>
      <Field label="District"><input name="district" maxLength={2000} required defaultValue={farm.district}/></Field>
      <Field label="Latitude"><input name="latitude" type="number" min="-90" max="90" step="any" required defaultValue={farm.latitude}/></Field>
      <Field label="Longitude"><input name="longitude" type="number" min="-180" max="180" step="any" required defaultValue={farm.longitude}/></Field>
    </div><p className="small muted">{live ? "Coordinates are saved for weather lookup. Farm area is recorded only in this setup screen." : "Area is stored locally. Coordinates support weather integration."}</p><Button>Continue to crops</Button></form>}
    {step === 1 && <><p className="muted">Add each crop lot with its own quantity and harvest window.</p><div className="review-list">{farm.crops.map(c => <div key={c.id}><span>{c.name} · {c.quantity_kg} kg</span><Button variant="ghost" onClick={() => setFarm({ ...farm, crops: farm.crops.filter(x => x.id !== c.id) })}>Remove</Button></div>)}</div>{adding ? <CropForm choices={choices} onCancel={() => setAdding(false)} onSave={crop => { setFarm({ ...farm, crops: [...farm.crops, crop] }); setAdding(false) }}/> : <Button variant="outline" onClick={() => setAdding(true)}>Add a crop</Button>}<div className="actions mt"><Button disabled={!farm.crops.length || adding} onClick={() => setStep(2)}>Continue to resources</Button></div></>}
    {step === 2 && <ResourceForm value={farm.resources} label="Review farm" onSave={resources => { setFarm({ ...farm, resources }); setStep(3) }}/>}
    {step === 3 && <><div className="review-list"><div><strong>{farm.name}</strong><span>{farm.district}, {farm.state}</span></div><div><span>Farm area</span><strong>{area} ha</strong></div><div><span>Crop lots</span><strong>{farm.crops.length}</strong></div><div><span>Workers / truck / storage</span><strong>{farm.resources.workers} / {farm.resources.truck_kg_per_day} kg / {farm.resources.storage.capacity_kg} kg</strong></div><div><span>Operating budget</span><strong>{money(farm.resources.operating_budget_paise)}</strong></div></div><p className="notice">{live ? "Your farm, crops and resources will be saved to the backend." : "Your farm is saved on this device in demo mode."}</p><Button disabled={busy} onClick={finish}>{busy ? "Saving farm…" : "Confirm & open dashboard"}</Button></>}
    {error && <p role="alert" className="error">{error}</p>}
    </Card></motion.div></AnimatePresence>{step > 0 && <Button variant="ghost" className="mt" disabled={busy} onClick={() => { setError(""); setStep(step - 1) }}><ArrowLeft size={16}/> Previous step</Button>}</main></div></div>
}
