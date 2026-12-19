import type { Crop, Markets } from "./api"

export const wasteOutcomes = {
  undecided: "Undecided",
  exploring: "Exploring options",
  reused: "Reused",
  sold_or_collected: "Sold or collected",
  discarded: "Discarded",
} as const

export type WasteOutcome = keyof typeof wasteOutcomes
export type WasteInput = {
  material: string
  category: string
  quantity_kg: number
  recorded_on: string
  condition: "unknown" | "no_known_concerns" | "concern"
  notes: string
  outcome: WasteOutcome
}
export type WasteSplitPlan = { sale_kg: number; compost_kg: number; compost_confirmed: boolean }
export type WasteSplitActuals = { sold_kg: number; composted_kg: number }
export type WasteEntry = WasteInput & { id: string; farm_id: string; split?: (WasteSplitPlan & WasteSplitActuals) | null }

export type Tutorial = { title: string; id: string; language: "hi" | "bn" | "en" }

// Only distinct categories explicitly covered by the source are eligible.
const compostOptions = {
  leaves: {
    material: "Dry leaves",
    description: "Dry leaves can provide carbon-rich material for compost.",
    videos: [
      { title: "सूखे पत्तों की खाद कैसे बनाएं", id: "katETzFdHqY", language: "hi" },
      { title: "শুকনো পাতা থেকে জৈব সার", id: "_awBPSyXOZk", language: "bn" },
      { title: "Composting Fall Leaves", id: "uKotyxqQiZ8", language: "en" },
    ],
  },
  stems: {
    material: "Plant stalks and twigs",
    description: "Clean plant stalks and twigs can provide carbon-rich material for compost.",
    videos: [
      { title: "Composting Garden and Lawn Waste", id: "dvg2ZbwePM0", language: "en" },
      { title: "Composting at Home", id: "9Eg_Coct110", language: "en" },
    ],
  },
  fruit_vegetable_scraps: {
    material: "Fruit and vegetable scraps",
    description: "Clean fruit and vegetable scraps can provide nitrogen-rich material for compost.",
    videos: [
      { title: "किचन वेस्ट से खाद कैसे बनाएं", id: "THBd-AId4os", language: "hi" },
      { title: "রান্নাঘরের বর্জ্য থেকে কম্পোস্ট সার", id: "W2DtDef1R2w", language: "bn" },
      { title: "Getting Started with Composting", id: "JvJkr051I5M", language: "en" },
    ],
  },
} satisfies Record<string, { material: string; description: string; videos: Tutorial[] }>

export const produceScrapsCompostGuide = compostOptions.fruit_vegetable_scraps

export function reuseOption(entry: WasteEntry) {
  if (entry.condition !== "no_known_concerns" || !Object.hasOwn(compostOptions, entry.category)) return null
  return compostOptions[entry.category as keyof typeof compostOptions]
}

export const isOpenWaste = (entry: WasteEntry) => entry.outcome === "undecided" || entry.outcome === "exploring"

export type WasteSaleOffer = { name: string; day: string; pricePaisePerKg: number; capacityKg: number; source: "live" | "demo" | "farmer" }

export function datedWasteOffers(entry: WasteEntry, crops: Crop[], markets: Markets | null): WasteSaleOffer[] {
  if (entry.category !== "unsold_produce" || markets?.farm_id !== entry.farm_id) return []
  const cropIds = new Set(crops.filter(crop => crop.name.trim().toLowerCase() === entry.material.trim().toLowerCase()).map(crop => crop.id))
  return markets.markets.flatMap(market => market.quotes.filter(quote => cropIds.has(quote.crop_id)).map(quote => ({
    name: market.name, day: quote.day, pricePaisePerKg: quote.price_paise_per_kg,
    capacityKg: quote.demand_kg, source: market.source,
  })))
}

export type SaleAssumptions = {
  saleKg: number
  transportPaise: number
  storagePaisePerKgDay: number
  dailyLossPct: number
  start: string
  through: string
}

export function rankWasteSales(offers: WasteSaleOffer[], inputs: SaleAssumptions) {
  const { saleKg, transportPaise, storagePaisePerKgDay, dailyLossPct, start, through } = inputs
  const excluded: { offer: WasteSaleOffer; reason: string }[] = []
  const exclude = (offer: WasteSaleOffer, reason: string) => {
    excluded.push({ offer, reason })
    return []
  }
  const ranked = saleKg <= 0 ? [] : offers.flatMap(offer => {
    if (offer.day < start) return exclude(offer, "Before the sale window.")
    if (offer.day > through) return exclude(offer, "After your last sale date.")
    if (offer.pricePaisePerKg <= 0) return exclude(offer, "No positive price.")
    const days = (Date.parse(offer.day) - Date.parse(start)) / 86400000
    const saleableGrams = Math.floor(Math.round(saleKg * 1000) * Math.max(0, 1 - days * dailyLossPct / 100) + 1e-9)
    const saleableKg = saleableGrams / 1000
    if (!saleableKg) return exclude(offer, "No saleable quantity left under the weight loss assumption.")
    if (saleableKg > offer.capacityKg) return exclude(offer, `Estimated saleable quantity is ${saleableKg} kg. The offer covers up to ${offer.capacityKg} kg.`)
    const revenue = Math.round(saleableKg * offer.pricePaisePerKg)
    const storage = Math.round(saleKg * days * storagePaisePerKgDay)
    return [{ ...offer, days, saleableKg, revenue, storage, transport: transportPaise, net: revenue - storage - transportPaise }]
  }).sort((a, b) => b.net - a.net || a.day.localeCompare(b.day))
  return { ranked, excluded }
}

export function wasteTotals(entries: WasteEntry[]) {
  const grams = { recorded: 0, reused: 0, sold: 0, discarded: 0 }
  for (const entry of entries) {
    const weight = Math.round(entry.quantity_kg * 1000)
    grams.recorded += weight
    if (entry.split) {
      grams.reused += Math.round(entry.split.composted_kg * 1000)
      grams.sold += Math.round(entry.split.sold_kg * 1000)
    } else {
      if (entry.outcome === "reused") grams.reused += weight
      if (entry.outcome === "sold_or_collected") grams.sold += weight
      if (entry.outcome === "discarded") grams.discarded += weight
    }
  }
  return { recorded: grams.recorded / 1000, reused: grams.reused / 1000, sold: grams.sold / 1000, discarded: grams.discarded / 1000 }
}
