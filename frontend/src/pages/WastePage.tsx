import { useEffect, useState, type FormEvent } from "react"
import { CompostLifecycle, CompostVideos } from "./WasteCompostGuide"
import { WasteSplitPlanner } from "./WasteSplitPlanner"
import { Card, Field } from "../components/shared"
import { Button } from "../components/ui/button"
import { liveApi, type Crop, type DataMode, type Markets } from "../services/api"
import {
  isOpenWaste, reuseOption, wasteOutcomes, wasteTotals, type WasteEntry, type WasteInput, type WasteOutcome,
  type WasteSplitActuals, type WasteSplitPlan,
} from "../services/waste"

const categories: Record<string, string> = {
  leaves: "Dry leaves",
  stems: "Plant stalks and twigs",
  fruit_vegetable_scraps: "Fruit or vegetable scraps",
  unsold_produce: "Unsold produce",
}
const kg = (amount: number) => amount.toLocaleString("en-IN", { maximumFractionDigits: 3 }) + " kg"
const currentDay = () => new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata" }).format(new Date())

function OutcomeChoices() {
  return Object.entries(wasteOutcomes).map(([value, label]) => <option key={value} value={value}>{label}</option>)
}

const conditionLabels = {
  unknown: "Unknown or not checked",
  no_known_concerns: "Checked · no known concerns",
  concern: "There is a condition concern",
} satisfies Record<WasteInput["condition"], string>

function ConditionChoices() {
  return Object.entries(conditionLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)
}

function Guidance({ entry, busy, onSave, onSaveSplit, crops, markets, demo }: {
  entry: WasteEntry
  busy: boolean
  onSave: (event: FormEvent<HTMLFormElement>, entry: WasteEntry) => void
  onSaveSplit: (plan: WasteSplitPlan) => void
  crops: Crop[]
  markets: Markets | null
  demo: boolean
}) {
  const option = reuseOption(entry)
  const [advice, setAdvice] = useState<{ summary: string; provider: "rules" | "bedrock" } | null>(null)
  const [adviceLoading, setAdviceLoading] = useState(false)
  const [adviceError, setAdviceError] = useState("")

  async function explain() {
    setAdviceLoading(true)
    setAdviceError("")
    try {
      setAdvice(await liveApi.explainWaste(entry.farm_id, entry.id))
    } catch {
      setAdviceError("The extra summary is unavailable. The guidance below still applies.")
    } finally {
      setAdviceLoading(false)
    }
  }
  return <section id="waste-guidance" aria-label="Sourced reuse guidance"><Card title={`Reuse options for ${entry.material}`}>
    <p className="muted">{categories[entry.category] ?? entry.category.replace(/^other:/, "")} · {conditionLabels[entry.condition]}</p>
    {!demo && <div className="waste-condition-form">
      <Button variant="outline" disabled={adviceLoading || busy} onClick={() => void explain()}>
        {adviceLoading ? "Preparing guidance…" : "Summarize my next step"}
      </Button>
      {advice && <p role="status"><strong>{advice.provider === "bedrock" ? "Bedrock summary" : "Journal guidance"}</strong> · {advice.summary}</p>}
      {adviceError && <p role="alert">{adviceError}</p>}
    </div>}
    {entry.outcome === "discarded" && <p className="notice">This batch was marked discarded. Guidance here can help with a similar batch you still have.</p>}
    {entry.condition === "no_known_concerns" && isOpenWaste(entry) &&
      <WasteSplitPlanner entry={entry} crops={crops} markets={markets} demo={demo}
        today={currentDay()} saving={busy} onSave={onSaveSplit} />}
    {option ? <div className="form-stack">
      <strong>Composting · {option.material}</strong>
      <p>{option.description}</p>
      <p>Based on the condition you reported. Exclude diseased, pest-infested, chemically treated, spoiled or contaminated material. Ask your local agricultural extension office whether your intended setup can handle this material and quantity.</p>
      <p><a href="https://www.epa.gov/recycle/composting-home" target="_blank" rel="noreferrer">Source · U.S. EPA, Composting at Home</a></p>
      <CompostLifecycle reference={!isOpenWaste(entry)} />
      <CompostVideos material={option.material} videos={option.videos} />
    </div> : entry.category === "unsold_produce" && entry.condition === "no_known_concerns" ? null : <div className="form-stack">
      <p>No verified guidance available for this material yet.</p>
      <p>{entry.condition === "unknown"
        ? "Check the material first, then save what you found below. If you are unsure about disease, spoilage, treatment or contamination, ask your local agricultural extension office."
        : entry.condition === "concern"
          ? "Keep this batch separate from saleable produce and compost ingredients. Ask your local agricultural extension office about safe handling or disposal."
          : "This category has no supported option in the journal. Ask your local agricultural extension office about this material and quantity."}</p>
    </div>}
    <form className="form-stack waste-condition-form" onSubmit={event => onSave(event, entry)}>
      <Field label="Review saved material condition"><select name="condition" defaultValue={entry.condition}><ConditionChoices /></select></Field>
      <p className="muted">Choose a concern if you know of disease, pests, spoilage, chemical treatment, damage or contamination.</p>
      <Field label="Saved condition notes"><textarea name="notes" defaultValue={entry.notes} maxLength={1000} rows={2} /></Field>
      <Button disabled={busy}>Save condition</Button>
    </form>
  </Card></section>
}

export function WastePage({ farmId, farmName, mode, farmCrops, markets }: {
  farmId: string
  farmName: string
  mode: DataMode
  farmCrops: Crop[]
  markets: Markets | null
}) {
  const [entries, setEntries] = useState<WasteEntry[]>([])
  const [selectedId, setSelectedId] = useState("")
  const [category, setCategory] = useState("leaves")
  const [materialChoice, setMaterialChoice] = useState("")
  const [loading, setLoading] = useState(true)
  const [retry, setRetry] = useState(0)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [loadFailed, setLoadFailed] = useState(false)
  const [confirmation, setConfirmation] = useState("")
  const demo = mode === "demo"
  const localKey = "harvestclock.waste.v1." + farmId
  const selected = entries.find(entry => entry.id === selectedId) ?? entries[0]
  const totals = wasteTotals(entries)
  const crops = [...new Set(farmCrops.map(crop => crop.name.trim()).filter(Boolean))]
    .sort((a, b) => a.localeCompare(b))
  const needsReview = entries.filter(entry => isOpenWaste(entry) && entry.condition !== "no_known_concerns").length
  const forMarket = entries.filter(entry => isOpenWaste(entry) && entry.category === "unsold_produce" && entry.condition === "no_known_concerns").length

  useEffect(() => {
    let active = true
    async function load() {
      setLoading(true)
      setLoadFailed(false)
      setError("")
      try {
        const result: WasteEntry[] = demo ? JSON.parse(localStorage.getItem(localKey) ?? "[]") : await liveApi.listWaste(farmId)
        if (active) setEntries(result)
      } catch (cause) {
        if (active) {
          setLoadFailed(true)
          setError(cause instanceof Error ? cause.message : "Could not load the Waste Journal.")
        }
      } finally {
        if (active) setLoading(false)
      }
    }
    void load()
    return () => { active = false }
  }, [demo, farmId, localKey, retry])

  function saveEntries(next: WasteEntry[]) {
    if (demo) localStorage.setItem(localKey, JSON.stringify(next))
    setEntries(next)
  }

  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const formElement = event.currentTarget
    const fields = new FormData(formElement)
    const input: WasteInput = {
      material: materialChoice === "other"
        ? String(fields.get("custom-material") ?? "").trim()
        : materialChoice.slice("crop:".length),
      category: category === "custom" ? "other:" + String(fields.get("custom") ?? "").trim() : category,
      quantity_kg: Number(fields.get("quantity")),
      recorded_on: String(fields.get("date")),
      condition: fields.get("condition") as WasteInput["condition"],
      notes: String(fields.get("notes") ?? "").trim(),
      outcome: fields.get("outcome") as WasteOutcome,
    }
    setConfirmation("")
    if (!input.material || input.category === "other:" || !Number.isFinite(input.quantity_kg) || input.quantity_kg < 0.001 || !input.outcome) {
      setError("Enter the material, category and a positive quantity in kilograms, then choose an outcome.")
      return
    }
    if (input.material.length > 120) {
      setError("Use Other material to enter a shorter name of up to 120 characters.")
      return
    }
    setError("")
    setBusy(true)
    try {
      const entry = demo ? { ...input, id: crypto.randomUUID(), farm_id: farmId } : await liveApi.createWaste(farmId, input)
      saveEntries([entry, ...entries].sort((a, b) => b.recorded_on.localeCompare(a.recorded_on)))
      setSelectedId(entry.id)
      formElement.reset()
      setCategory("leaves")
      setMaterialChoice("")
      setConfirmation("Material recorded.")
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not save this entry.")
    } finally {
      setBusy(false)
    }
  }

  async function update(event: FormEvent<HTMLFormElement>, entry: WasteEntry) {
    event.preventDefault()
    const outcome = new FormData(event.currentTarget).get("outcome") as WasteOutcome
    setError("")
    setConfirmation("")
    setBusy(true)
    try {
      const saved = demo ? { ...entry, outcome } : await liveApi.updateWaste(farmId, entry.id, outcome)
      saveEntries(entries.map(item => item.id === saved.id ? saved : item))
      setConfirmation("Outcome saved.")
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not update this outcome.")
    } finally {
      setBusy(false)
    }
  }

  async function updateCondition(event: FormEvent<HTMLFormElement>, entry: WasteEntry) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    const details = {
      condition: fields.get("condition") as WasteInput["condition"],
      notes: String(fields.get("notes") ?? "").trim(),
    }
    setError("")
    setConfirmation("")
    setBusy(true)
    try {
      const saved = demo ? { ...entry, ...details } : await liveApi.updateWasteCondition(farmId, entry.id, details)
      saveEntries(entries.map(item => item.id === saved.id ? saved : item))
      setConfirmation("Condition saved. Reuse guidance has been updated.")
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not save the material condition.")
    } finally {
      setBusy(false)
    }
  }

  async function saveSplit(entry: WasteEntry, plan: WasteSplitPlan) {
    setError("")
    setConfirmation("")
    setBusy(true)
    try {
      const saved: WasteEntry = demo ? {
        ...entry, outcome: "exploring", split: { ...plan, sold_kg: entry.split?.sold_kg ?? 0, composted_kg: entry.split?.composted_kg ?? 0 },
      } : await liveApi.saveWasteSplit(farmId, entry.id, plan)
      saveEntries(entries.map(item => item.id === saved.id ? saved : item))
      setConfirmation("Split saved. Confirm actual amounts in the Waste Journal when completed.")
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not save the split.")
    } finally {
      setBusy(false)
    }
  }

  async function saveActuals(event: FormEvent<HTMLFormElement>, entry: WasteEntry) {
    event.preventDefault()
    if (!entry.split) return
    const fields = new FormData(event.currentTarget)
    const actuals: WasteSplitActuals = { sold_kg: Number(fields.get("sold")), composted_kg: Number(fields.get("composted")) }
    setError("")
    setConfirmation("")
    setBusy(true)
    try {
      const saved = demo ? { ...entry, split: { ...entry.split, ...actuals } } : await liveApi.confirmWasteSplit(farmId, entry.id, actuals)
      saveEntries(entries.map(item => item.id === saved.id ? saved : item))
      setConfirmation("Confirmed quantities saved.")
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not save confirmed quantities.")
    } finally {
      setBusy(false)
    }
  }

  return <div className="page-stack waste-page">
    <div className="page-heading"><div><p className="eyebrow">After harvest · {farmName}</p><h1>Waste-to-Value</h1>
      <p>Record crop leftovers, check whether sourced guidance applies, and save what happened in your Waste Journal.</p>
      {demo && <p className="muted">Demo Mode journal entries are stored in this browser.</p>}</div></div>
    {error && <p className="error" role="alert">{error}</p>}
    {confirmation && <p role="status">{confirmation}</p>}
    {loading ? <p role="status">Loading your Waste Journal…</p> : loadFailed ? <Button onClick={() => setRetry(value => value + 1)}>Retry loading journal</Button> :
      <>
        <div className="farm-lower-grid">
          <Card title="Record leftover material">
            <form className="form-stack" onSubmit={event => void create(event)}>
              <Field label="Crop or material">
                <select required value={materialChoice} onChange={event => setMaterialChoice(event.target.value)}>
                  <option value="" disabled>Choose a crop or material</option>
                  {crops.map(name => <option key={name} value={`crop:${name}`}>{name}</option>)}
                  <option value="other">Other material</option>
                </select>
              </Field>
              {materialChoice === "other" && <Field label="Material name">
                <input name="custom-material" required maxLength={120} />
              </Field>}
              <Field label="Material category"><select value={category} onChange={event => setCategory(event.target.value)}>
                {Object.entries(categories).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                <option value="custom">Other material</option>
              </select></Field>
              {category === "custom" && <Field label="Describe the material type"><input name="custom" required maxLength={114} /></Field>}
              <div className="form-grid">
                <Field label="Estimated quantity (kg)"><input name="quantity" type="number" inputMode="decimal" min={0.001} max={1000000000} step={0.001} placeholder="e.g. 2.5" required /></Field>
                <Field label="Date recorded"><input name="date" type="date" defaultValue={currentDay()} required /></Field>
              </div>
              <Field label="Material condition"><select name="condition" defaultValue="unknown">
                <ConditionChoices />
              </select></Field>
              <p className="muted">Choose a concern if you know of disease, pests, spoilage, chemical treatment, damage or contamination.</p>
              <Field label="Condition notes (optional)"><textarea name="notes" maxLength={1000} rows={3} /></Field>
              <Field label="Current outcome"><select name="outcome" defaultValue="" required>
                <option value="" disabled>Choose an outcome</option><OutcomeChoices />
              </select></Field>
              <Button disabled={busy}>Record material</Button>
            </form>
          </Card>
          <div className="page-stack">
            {selected ? <Guidance key={JSON.stringify([selected.id, selected.condition, selected.outcome, selected.notes])}
              entry={selected} busy={busy} crops={farmCrops} markets={markets}
              demo={demo} onSaveSplit={plan => void saveSplit(selected, plan)}
              onSave={(event, entry) => void updateCondition(event, entry)} /> : <Card title="Sourced reuse options"><p>Record material to check what guidance applies.</p></Card>}
          </div>
        </div>
        <Card title="Waste Journal">
          <div className="waste-totals"><p><strong>{kg(totals.recorded)}</strong> recorded</p><p><strong>{kg(totals.reused)}</strong> confirmed reused</p><p><strong>{kg(totals.sold)}</strong> confirmed sold or collected</p><p><strong>{kg(totals.discarded)}</strong> discarded</p></div>
          <p className="muted">Based on your recorded quantities and confirmed outcomes.</p>
          {entries.length > 0 && <p>{needsReview} {needsReview === 1 ? "open batch needs" : "open batches need"} a condition review · {forMarket} eligible for a market check</p>}
          {!entries.length ? <p>Nothing recorded yet.</p> : <div className="page-stack">{entries.map(entry => <article className="waste-journal-entry" key={entry.id}>
            <h3>{entry.material} · {kg(entry.quantity_kg)}</h3>
            <p>{categories[entry.category] ?? entry.category.replace(/^other:/, "")} · <time dateTime={entry.recorded_on}>{entry.recorded_on}</time> · {wasteOutcomes[entry.outcome]}</p>
            {entry.notes && <p>Your notes · {entry.notes}</p>}
            {entry.split ? <div className="form-stack">
              <p>Saved split · Sell {kg(entry.split.sale_kg)} · Compost {kg(entry.split.compost_kg)} · {kg(entry.quantity_kg - entry.split.sale_kg - entry.split.compost_kg)} unassigned</p>
              <p>Confirmed · {kg(entry.split.sold_kg)} sold · {kg(entry.split.composted_kg)} composted</p>
              <form key={`${entry.split.sold_kg}:${entry.split.composted_kg}`} className="actions"
                onSubmit={event => void saveActuals(event, entry)}>
                <Field label={`Total sold for ${entry.material} (kg)`}><input name="sold" type="number" min="0" step="0.001" max={entry.split.sale_kg} defaultValue={entry.split.sold_kg} required /></Field>
                <Field label={`Total composted for ${entry.material} (kg)`}><input name="composted" type="number" min="0" step="0.001" max={entry.split.compost_kg} defaultValue={entry.split.composted_kg} required /></Field>
                <Button disabled={busy}>Save actual quantities</Button>
              </form>
            </div> : <form key={entry.outcome} className="actions" onSubmit={event => void update(event, entry)}>
              <Field label={`New outcome for ${entry.material}`}><select name="outcome" defaultValue={entry.outcome}><OutcomeChoices /></select></Field>
              <Button disabled={busy}>Save outcome</Button>
            </form>}
            <a className="text-action" href="#waste-guidance" onClick={() => setSelectedId(entry.id)}>Review condition and reuse options</a>
          </article>)}</div>}
        </Card>
      </>}
  </div>
}
