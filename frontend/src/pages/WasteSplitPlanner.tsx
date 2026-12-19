import { useEffect, useState, type FormEvent } from "react"
import { Field } from "../components/shared"
import { CompostLifecycle, CompostVideos } from "./WasteCompostGuide"
import { Button } from "../components/ui/button"
import { liveApi, type Crop, type Markets } from "../services/api"
import { datedWasteOffers, produceScrapsCompostGuide, rankWasteSales, reuseOption, type WasteEntry, type WasteSaleOffer, type WasteSplitPlan } from "../services/waste"

const kg = (value: number) => value.toLocaleString("en-IN", { maximumFractionDigits: 3 }) + " kg"
const rupees = (paise: number) => (paise / 100).toLocaleString("en-IN", { style: "currency", currency: "INR" })
const sources = { live: "AGMARKNET observation", demo: "Demonstration quote", farmer: "Your buyer offer" }

export function WasteSplitPlanner({ entry, crops, markets, demo, today, saving, onSave }: {
  entry: WasteEntry
  crops: Crop[]
  markets: Markets | null
  demo: boolean
  today: string
  saving: boolean
  onSave: (plan: WasteSplitPlan) => void
}) {
  const [sale, setSale] = useState(entry.split ? String(entry.split.sale_kg) : entry.category === "unsold_produce" ? String(entry.quantity_kg) : "")
  const [compost, setCompost] = useState(entry.split ? String(entry.split.compost_kg) : "")
  const [compostConfirmed, setCompostConfirmed] = useState(entry.split?.compost_confirmed ?? false)
  const [offerCount, setOfferCount] = useState(1)
  const [result, setResult] = useState<ReturnType<typeof rankWasteSales> | null>(null)
  const [error, setError] = useState("")
  const [marketResponse, setMarketResponse] = useState<{ key: string; data: Markets | null; error: string } | null>(null)
  const [retry, setRetry] = useState(0)
  const [useDemoQuotes, setUseDemoQuotes] = useState(false)
  const wantsLive = !demo && entry.category === "unsold_produce"
  const farmId = entry.farm_id
  const requestKey = JSON.stringify([farmId, retry])
  const response = marketResponse?.key === requestKey ? marketResponse : null
  const liveMarkets = wantsLive ? response?.data ?? null : null
  const marketError = wantsLive ? response?.error ?? "" : ""
  const loading = wantsLive && !response
  useEffect(() => {
    if (!wantsLive) return
    let active = true
    void liveApi.getWasteMarketQuotes(farmId).then(data => {
      if (active) setMarketResponse({ key: requestKey, data, error: "" })
    }).catch(cause => {
      if (active) setMarketResponse({
        key: requestKey,
        data: null,
        error: cause instanceof Error ? cause.message : "AGMARKNET observations could not be loaded.",
      })
    })
    return () => { active = false }
  }, [farmId, wantsLive, requestKey])
  const start = today > entry.recorded_on ? today : entry.recorded_on
  const offers = datedWasteOffers(entry, crops, demo ? (useDemoQuotes ? markets : null) : liveMarkets)
    .filter(offer => demo ? offer.source === "demo" : offer.source === "live")
  const latest = offers.filter(offer => offer.day <= today && offer.pricePaisePerKg > 0)
    .sort((a, b) => b.day.localeCompare(a.day))[0]
  const saleKg = Number(sale)
  const compostKg = Number(compost)
  const remainingSaleKg = (Math.round(saleKg * 1000) - Math.round((entry.split?.sold_kg ?? 0) * 1000)) / 1000
  const openGrams = Math.round(entry.quantity_kg * 1000) - Math.round(saleKg * 1000) - Math.round(compostKg * 1000)
  const needsCompostCheck = compostKg > 0 && !reuseOption(entry)
  const canConfirmCompost = entry.category === "unsold_produce"

  function validateSplit() {
    const validWeight = (value: number) => Number.isFinite(value) && value >= 0 && Math.abs(value * 1000 - Math.round(value * 1000)) < 0.000001
    if (!validWeight(saleKg) || !validWeight(compostKg) || openGrams < 0 || saleKg + compostKg === 0) {
      setError("Choose a positive split that fits within the recorded batch, using up to three decimal places.")
      return false
    }
    if (remainingSaleKg < 0 || compostKg < (entry.split?.composted_kg ?? 0)) {
      setError("Planned quantities cannot be smaller than confirmed quantities.")
      return false
    }
    if (needsCompostCheck && (!canConfirmCompost || !compostConfirmed)) {
      setError("Confirm suitable vegetable scraps before allocating any of this material to compost.")
      return false
    }
    return true
  }

  function compare(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError("")
    setResult(null)
    const form = new FormData(event.currentTarget)
    if (!validateSplit()) return
    const manual: WasteSaleOffer[] = []
    for (let index = 0; index < offerCount; index++) {
      const name = String(form.get(`buyer-${index}`) ?? "").trim()
      const day = String(form.get(`day-${index}`) ?? "")
      const price = String(form.get(`price-${index}`) ?? "")
      const capacity = String(form.get(`capacity-${index}`) ?? "")
      if (!name && !day && !price && !capacity) continue
      if (!name || !day || Number(price) <= 0 || Number(capacity) <= 0) {
        setError("Complete the name, date, price and capacity for each buyer offer you enter.")
        return
      }
      manual.push({ name, day, pricePaisePerKg: Math.round(Number(price) * 100), capacityKg: Number(capacity), source: "farmer" })
    }
    const candidates = [...offers, ...manual]
    const hasNonDemoOffers = candidates.some(offer => offer.source !== "demo")
    setResult(rankWasteSales(candidates.filter(offer => !hasNonDemoOffers || offer.source !== "demo"), {
      saleKg: remainingSaleKg, start, through: String(form.get("through") ?? ""),
      transportPaise: Math.round(Number(form.get("transport")) * 100),
      storagePaisePerKgDay: Math.round(Number(form.get("storage")) * 100),
      dailyLossPct: Number(form.get("loss")),
    }))
  }

  const best = result?.ranked[0]
  return <div className="waste-condition-form form-stack">
    <div><h3>Split this batch and compare sale dates</h3>
      <p>Plan how to use {kg(entry.quantity_kg)}. Save the split, then record actual amounts in the journal once you sell or compost them.</p></div>
    <form className="form-stack" onSubmit={compare} onChange={() => { setResult(null); setError("") }}>
      <div className="form-grid">
        <Field label="To sell (kg)"><input type="number" min="0" step="0.001" max={entry.quantity_kg} value={sale} onChange={e => setSale(e.target.value)} /></Field>
        <Field label="To compost (kg)"><input type="number" min="0" step="0.001" max={entry.quantity_kg} value={compost}
          disabled={!reuseOption(entry) && !canConfirmCompost} onChange={e => { setCompost(e.target.value); setCompostConfirmed(false) }} /></Field>
      </div>
      <p>{openGrams < 0 ? "Split exceeds the recorded batch." : `${kg(openGrams / 1000)} left unassigned.`}</p>
      {needsCompostCheck && canConfirmCompost && <label><input name="check-compost" type="checkbox" checked={compostConfirmed} onChange={e => setCompostConfirmed(e.target.checked)} required /> I checked that this portion is suitable, clean vegetable scraps for my compost setup.</label>}
      {needsCompostCheck && canConfirmCompost && <p><a href="https://www.epa.gov/recycle/composting-home" target="_blank" rel="noreferrer">Check which materials are suitable for backyard composting</a></p>}
      {needsCompostCheck && compostConfirmed && openGrams >= 0 && <section className="form-stack" aria-label="Guide for your compost portion">
        <p><strong>Compost guidance for your {kg(compostKg)} portion</strong></p>
        <CompostLifecycle reference={false} />
        <CompostVideos material={produceScrapsCompostGuide.material} videos={produceScrapsCompostGuide.videos} />
      </section>}
      {remainingSaleKg > 0 && <>
        <div className="form-grid">
          <Field label="Last date the batch can be sold"><input name="through" type="date" min={start} required /></Field>
          <Field label="Transport per sale trip (₹)"><input name="transport" type="number" min="0" step="0.01" defaultValue="0" required /></Field>
          <Field label="Storage (₹/kg/day)"><input name="storage" type="number" min="0" step="0.01" defaultValue="0" required /></Field>
          <Field label="Expected daily saleable weight loss (%)"><input name="loss" type="number" min="0" max="100" step="0.01" defaultValue="0" required /></Field>
        </div>
        <p className="muted">Replace zero costs or loss with your estimates. Waiting is measured from {start}. Loss is a daily percentage of the original sale portion.</p>
        {entry.category === "unsold_produce" && demo && <div>
          <p>Demo Mode uses sample market data. Open Backend Mode to check AGMARKNET.</p>
          {markets && <label><input type="checkbox" checked={useDemoQuotes}
            onChange={event => setUseDemoQuotes(event.target.checked)} /> Include demonstration quotes in a sample comparison</label>}
          {useDemoQuotes && <p className="muted">If you enter buyer offers, the comparison uses those offers and leaves out sample prices.</p>}
        </div>}
        {wantsLive && !loading && <div>
          {marketError ? <>
            <p role="alert">{marketError} You can still compare offers you received.</p>
            <Button variant="outline" type="button" onClick={() => { setResult(null); setRetry(value => value + 1) }}>Retry AGMARKNET</Button>
          </> : liveMarkets && <p>{offers.length ? "AGMARKNET observations loaded. Listed capacity is an estimate." : "AGMARKNET has no matching observation for this crop."}</p>}
          {latest && <p>Latest AGMARKNET observation · {latest.day} · {latest.name} · {rupees(latest.pricePaisePerKg)}/kg. Past prices are shown for reference.</p>}
        </div>}
        {entry.category !== "unsold_produce" && <p>Produce market prices do not cover this residue. Enter offers you received for this exact material.</p>}
        <details><summary>Add buyer offers you received</summary>
          {Array.from({ length: offerCount }, (_, index) => <fieldset key={index} className="form-grid">
            <legend>Offer {index + 1}</legend>
            <Field label="Buyer name"><input name={`buyer-${index}`} maxLength={120} /></Field>
            <Field label="Offer date"><input name={`day-${index}`} type="date" min={start} /></Field>
            <Field label="Offer price (₹/kg)"><input name={`price-${index}`} type="number" min="0.01" step="0.01" /></Field>
            <Field label="Quantity accepted (kg)"><input name={`capacity-${index}`} type="number" min="0.001" step="0.001" /></Field>
          </fieldset>)}
          <Button variant="outline" type="button" onClick={() => setOfferCount(offerCount + 1)}>Add another offer</Button>
        </details>
        {loading && <p role="status">Checking market observations…</p>}
      </>}
      <div className="actions">
        <Button disabled={saving || openGrams < 0 || saleKg + compostKg === 0 || (loading && remainingSaleKg > 0)}>Compare this split</Button>
        <Button type="button" variant="outline" disabled={saving} onClick={() => {
          setError("")
          if (validateSplit()) onSave({ sale_kg: saleKg, compost_kg: compostKg, compost_confirmed: compostConfirmed })
        }}>{saving ? "Saving…" : "Save planned split"}</Button>
      </div>
      {error && <p role="alert" className="error">{error}</p>}
    </form>
    {result && <div className="notice" role="status">
      <p>Planned split · Sell {kg(saleKg)} · Compost {kg(compostKg)}</p>
      {best ? <>
        <strong>{best.net < 0 ? "All comparable sales show an estimated loss" : "Highest estimated net return among available quotes"}</strong>
        <p>{best.day} · {best.name} · {sources[best.source]}</p>
        <p>{kg(best.saleableKg)} estimated saleable at {rupees(best.pricePaisePerKg)}/kg</p>
        <p>Revenue {rupees(best.revenue)} · Transport {rupees(best.transport)} · Storage {rupees(best.storage)} · <strong>Net {rupees(best.net)}</strong></p>
        <p>Confirm price, demand, transport and condition before selling. The estimate excludes any costs you did not enter.</p>
        {result.ranked.length > 1 && <div><strong>Other eligible offers</strong><ul>{result.ranked.slice(1).map((offer, index) =>
          <li key={index}>{offer.day} · {offer.name} · {sources[offer.source]} · {rupees(offer.net)} net</li>)}</ul></div>}
      </> : remainingSaleKg > 0 ? <>
        <p>No dated offer fits this portion and sale window. Try a smaller sale portion or enter a buyer offer.</p>
        {latest && <p>Past reference · {latest.day} · {latest.name} · {rupees(latest.pricePaisePerKg)}/kg · {sources[latest.source]}</p>}
      </> : <p>No remaining sale portion to compare.</p>}
      {result.excluded.some(row => row.offer.source === "farmer") && <div>
        <strong>Buyer offers outside this comparison</strong>
        <ul>{result.excluded.filter(row => row.offer.source === "farmer").map(({ offer, reason }, index) =>
          <li key={index}>{offer.name} · {offer.day}. {reason}</li>)}</ul>
      </div>}
    </div>}
  </div>
}
