import { useState } from "react"
import { Pencil, Plus, Trash2, MapPin, Leaf, SlidersHorizontal } from "lucide-react"
import { Button } from "../components/ui/button"
import { Card, Empty } from "../components/shared"
import { CropPhoto, HarvestWindow, FarmTwinSlot, Reveal, RiskLabel } from "../components/visuals"
import { CropForm, ResourceForm } from "../components/forms"
import { FarmDigitalTwin } from "../features/farm"
import { type Intelligence } from "../services/weatherPlaces"
import { type Crop, type Snapshot } from "../services/api"

function shiftIsoDate(iso: string, days: number): string {
  const date = new Date(iso + "T00:00:00+05:30")
  date.setDate(date.getDate() + days)
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata" }).format(date)
}

export function FarmPage({ snapshot, save, busy, today, data }: { snapshot: Snapshot; save: (value: Snapshot) => Promise<void>; busy: boolean; today: string; data?: Intelligence | null }) {
  const [editing, setEditing] = useState<Crop | "new" | null>(null), [removing, setRemoving] = useState<string | null>(null)
  const [message, setMessage] = useState("")
  const farm = snapshot.farm
  async function crops(next: Crop[], note = "Crop collection updated.") {
    await save({ ...snapshot, farm: { ...farm, crops: next }, pristine: false })
    setEditing(null)
    setRemoving(null)
    setMessage(note)
  }
  function widenTestWindows() {
    const next = farm.crops.map(crop => {
      const start = crop.window_start > today ? today : crop.window_start
      const baseEnd = crop.window_end < today ? today : crop.window_end
      return { ...crop, window_start: start, window_end: shiftIsoDate(baseEnd, 14) }
    })
    void crops(next, "Extended all harvest windows by 14 days for testing.").catch(() => {})
  }
  return <div className="page-stack farm-page"><Reveal className="page-heading"><div><p className="eyebrow">YOUR LAND, YOUR POSSIBILITIES</p><h1>My Farm</h1><p className="muted"><MapPin size={14}/>{farm.name} · {farm.district}, {farm.state}{snapshot.areaHa ? " · " + snapshot.areaHa + " ha" : ""}</p></div><div className="actions">{farm.crops.length > 0 && <Button variant="outline" onClick={widenTestWindows} disabled={busy}>Extend windows (+14d)</Button>}<Button onClick={() => setEditing("new")} disabled={busy}><Plus size={16}/> Add crop</Button></div></Reveal>
    <div className="farm-collection-heading"><div><h2>Your crop collection <span>{farm.crops.length.toString().padStart(2,"0")}</span></h2><p>Every lot has its own rhythm. Keep each harvest window in view.</p></div><span className="date-caption">As of {today} · IST</span></div>
    {editing && <fieldset disabled={busy} className="form-panel crop-editor"><h3>{editing === "new" ? "Add a crop lot" : "Edit crop lot"}</h3><CropForm key={editing === "new" ? "new" : editing.id} initial={editing === "new" ? undefined : editing} onCancel={() => setEditing(null)} onSave={crop => { void crops(editing === "new" ? [...farm.crops, crop] : farm.crops.map(c => c.id === crop.id ? crop : c)).catch(() => {}) }}/></fieldset>}
    {!farm.crops.length ? <Empty title="Your first crop belongs here"><p>Add a crop to begin planning your harvest.</p></Empty> : <div className="crop-collection">{farm.crops.map((c,i) => <Reveal hover key={c.id} delay={Math.min(i*0.04,0.2)}><article className="crop-card" data-crop-card aria-label={c.name + " crop lot"}><div className="crop-card-photo"><CropPhoto name={c.name} cropId={c.id}/><span className="crop-lot-index">LOT {String(i+1).padStart(2,"0")}</span></div><div className="crop-card-body"><div className="section-top"><h3>{c.name}</h3><Leaf size={17}/></div><div className="crop-yield"><strong>{c.quantity_kg.toLocaleString("en-IN")}<small> kg</small></strong><span>Expected harvest quantity</span></div><HarvestWindow crop={c} today={today}/><RiskLabel/><div className="crop-card-actions">{removing === c.id ? <><span className="small">Remove this lot?</span><Button disabled={busy} variant="destructive" onClick={() => { void crops(farm.crops.filter(x => x.id !== c.id)).catch(() => {}) }}>Remove</Button><Button variant="ghost" onClick={() => setRemoving(null)}>Keep</Button></> : <><Button variant="ghost" aria-label={"Edit " + c.name} onClick={() => setEditing(c)}><Pencil size={14}/> Edit lot</Button><Button variant="ghost" aria-label={"Remove " + c.name} onClick={() => setRemoving(c.id)}><Trash2 size={15}/></Button></>}</div></div></article></Reveal>)}</div>}
    <div className="farm-lower-grid"><FarmTwinSlot farmName={farm.name} crops={farm.crops.length}><FarmDigitalTwin farm={farm} asOf={today} plan={snapshot.pristine ? data?.plan : undefined} weather={snapshot.pristine ? data?.weather : undefined}/></FarmTwinSlot><Card title="Resources, working together" className="resource-editor"><SlidersHorizontal className="resource-editor-icon" size={20}/><p className="muted">Set the capacity available to your farm each day.</p><fieldset disabled={busy}><ResourceForm key={JSON.stringify(farm.resources)} value={farm.resources} onSave={resources => { void save({ ...snapshot, farm: { ...farm, resources }, pristine: false }).then(() => setMessage("Resources saved.")).catch(() => {}) }}/></fieldset></Card></div><p role="status" className="success">{busy ? "Saving changes…" : message}</p>
  </div>
}
