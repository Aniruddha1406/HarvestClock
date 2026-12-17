import { useState, type FormEvent } from "react"
import type { Crop, Resource } from "../services/api"
import { Field } from "./shared"
import { Button } from "./ui/button"
import { CropPhoto } from "./visuals"

const integer = (value: number, min = 0) => Number.isSafeInteger(value) && value >= min
export function CropForm({ initial, onSave, onCancel, choices }: { initial?: Crop; onSave: (crop: Crop) => void; onCancel: () => void; choices?: Crop[] }) {
  const [error, setError] = useState("")
  const [name, setName] = useState(initial?.name ?? "")
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const f = new FormData(event.currentTarget)
    const name = String(f.get("name")).trim(), quantity = Number(f.get("quantity")), rate = Number(f.get("rate"))
    const start = String(f.get("start")), end = String(f.get("end"))
    if (!name || !integer(quantity, 1) || !integer(rate, 1) || !start || !end || end < start) { setError("Enter a crop name, positive whole kilograms and an end date on or after the start."); return }
    onSave({ id: initial?.id ?? crypto.randomUUID(), name, quantity_kg: quantity, window_start: start, window_end: end, kg_per_worker_day: rate, source: "demo" })
  }
  return <form onSubmit={submit} className="form-stack">{choices && <div className="crop-choice-grid" aria-label="Suggested crops">{choices.map(c => <button type="button" key={c.id} aria-label={c.name} aria-pressed={name === c.name} onClick={() => setName(c.name)}><CropPhoto name={c.name}/><span>{c.name}</span></button>)}</div>}<div className="form-grid">
    <Field label="Crop name"><input name="name" required maxLength={2000} value={name} onChange={e => setName(e.target.value)}/></Field>
    <Field label="Quantity (kg)"><input name="quantity" type="number" min="1" step="1" required defaultValue={initial?.quantity_kg}/></Field>
    <Field label="Harvest window starts"><input name="start" type="date" required defaultValue={initial?.window_start}/></Field>
    <Field label="Harvest window ends"><input name="end" type="date" required defaultValue={initial?.window_end}/></Field>
    <Field label="Productivity (kg / worker / day)"><input name="rate" type="number" min="1" step="1" required defaultValue={initial?.kg_per_worker_day}/></Field>
  </div><p className="muted small">Use your own estimate for productivity. Local planning data is saved in this browser.</p>
  {error && <p role="alert" className="error">{error}</p>}<div className="actions"><Button type="submit">Save crop</Button><Button type="button" variant="outline" onClick={onCancel}>Cancel</Button></div></form>
}
export function ResourceForm({ value, onSave, label = "Save resources" }: { value: Resource; onSave: (resource: Resource) => void; label?: string }) {
  const [error, setError] = useState("")
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const f = new FormData(event.currentTarget)
    const workers = Number(f.get("workers")), truck = Number(f.get("truck")), storage = Number(f.get("storage"))
    const budget = Math.round(Number(f.get("budget")) * 100), cost = Math.round(Number(f.get("cost")) * 100)
    if (![workers, truck, storage, budget, cost].every(n => integer(n))) { setError("Use nonnegative whole capacities and valid INR amounts."); return }
    onSave({ workers, truck_kg_per_day: truck, operating_budget_paise: budget, storage: { capacity_kg: storage, cost_paise_per_kg_day: cost } })
  }
  return <form className="form-stack" onSubmit={submit}><div className="form-grid">
    {([["workers", "Available workers", value.workers, "1"], ["truck", "Truck capacity (kg / day)", value.truck_kg_per_day, "1"], ["storage", "Cold storage capacity (kg)", value.storage.capacity_kg, "1"], ["budget", "Operating budget (INR)", value.operating_budget_paise / 100, "0.01"], ["cost", "Storage cost (INR / kg / day)", value.storage.cost_paise_per_kg_day / 100, "0.01"]] as const).map(([name, title, defaultValue, step]) => <Field key={name} label={title}><input name={name} type="number" min="0" step={step} required defaultValue={defaultValue}/></Field>)}
  </div>{error && <p role="alert" className="error">{error}</p>}<Button type="submit">{label}</Button></form>
}
