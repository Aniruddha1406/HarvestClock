import type { Crop, Markets, Resource } from "../../services/api"

const DEFAULT_HARVEST_PAISE_PER_KG = 200
const DEFAULT_TRANSPORT_PAISE_PER_KG = 100

export type SimulationValidationInput = {
  crop: Crop | undefined
  market: Markets["markets"][number] | undefined
  resources: Resource | undefined
  asOf: string
  compareDay: string
  quantityStr: string
  priceStr: string
  transportStr?: string
  storageStr: string
  lossStr: string
  workersStr: string
}

export type StrategyAvailability = {
  harvestNow: boolean
  wait: boolean
  store: boolean
}

export type SimulationValidationResult = {
  effectiveQty: number
  maxFeasibleQty: number
  maxByWorkers: number
  maxByTruck: number
  maxByStorage: number
  maxByDemand: number | null
  maxByBudget: number
  missingAsOfQuote: boolean
  missingCompareQuote: boolean
  needsExpectedPrice: boolean
  blockingErrors: string[]
  fieldWarnings: {
    dates?: string
    quantity?: string
    price?: string
    workers?: string
    storage?: string
    loss?: string
  }
  strategyAvailability: StrategyAvailability
}

export function validateSimulationInputs(
  input: SimulationValidationInput,
): SimulationValidationResult {
  const {
    crop,
    market,
    resources,
    asOf,
    compareDay,
    quantityStr,
    priceStr,
    transportStr = "",
    storageStr,
    lossStr,
    workersStr,
  } = input

  const blockingErrors: string[] = []
  const fieldWarnings: SimulationValidationResult["fieldWarnings"] = {}

  if (!crop || !resources) {
    return {
      effectiveQty: 0,
      maxFeasibleQty: 0,
      maxByWorkers: 0,
      maxByTruck: 0,
      maxByStorage: 0,
      maxByDemand: null,
      maxByBudget: 0,
      missingAsOfQuote: true,
      missingCompareQuote: true,
      needsExpectedPrice: false,
      blockingErrors: ["Select a crop lot with farm resources configured."],
      fieldWarnings,
      strategyAvailability: { harvestNow: false, wait: false, store: false },
    }
  }

  const lossPct = lossStr.trim() === "" ? 0 : Number(lossStr)
  const validLoss = Number.isInteger(lossPct) && lossPct >= 0 && lossPct <= 100
  if (lossStr.trim() !== "" && !validLoss) {
    fieldWarnings.loss = "Enter a whole percentage between 0 and 100."
    blockingErrors.push("Expected harvest-day loss must be between 0% and 100%.")
  } else if (validLoss && lossPct === 100) {
    fieldWarnings.loss = "At 100% harvest-day loss, 0 kg survives to sell on the starting date."
  }

  const effWorkers =
    workersStr.trim() === "" ? resources.workers : Number(workersStr)
  const validWorkers = Number.isInteger(effWorkers) && effWorkers >= 0
  if (workersStr.trim() !== "" && !validWorkers) {
    fieldWarnings.workers = "Workers must be a whole number (0 or more)."
    blockingErrors.push("Available workers must be a whole number (0 or more).")
  }

  const effStoragePaise =
    storageStr.trim() === ""
      ? resources.storage.cost_paise_per_kg_day
      : Math.round(Number(storageStr) * 100)
  if (storageStr.trim() !== "" && (Number.isNaN(Number(storageStr)) || Number(storageStr) < 0)) {
    fieldWarnings.storage = "Storage cost must be ₹0 or higher."
    blockingErrors.push("Cold storage cost must be ₹0 or higher.")
  }

  const effTransportPaise =
    transportStr.trim() === ""
      ? DEFAULT_TRANSPORT_PAISE_PER_KG
      : Math.round(Number(transportStr) * 100)
  if (transportStr.trim() !== "" && (Number.isNaN(Number(transportStr)) || Number(transportStr) < 0)) {
    blockingErrors.push("Transport cost must be ₹0 or higher.")
  }

  const hasPriceInput = priceStr.trim() !== ""
  const priceNum = Number(priceStr)
  if (hasPriceInput && (Number.isNaN(priceNum) || priceNum < 0)) {
    fieldWarnings.price = "Expected mandi price must be ₹0 or higher."
    blockingErrors.push("Expected mandi price must be ₹0 or higher.")
  }

  const safeLoss = validLoss ? lossPct : 0
  const safeWorkers = validWorkers ? effWorkers : resources.workers
  const maxByWorkers = safeWorkers * crop.kg_per_worker_day
  const maxByTruck =
    safeLoss >= 100
      ? crop.quantity_kg
      : Math.floor((resources.truck_kg_per_day * 100) / Math.max(1, 100 - safeLoss))
  const maxByStorage =
    resources.storage.capacity_kg <= 0
      ? 0
      : safeLoss >= 100
        ? crop.quantity_kg
        : Math.floor((resources.storage.capacity_kg * 100) / Math.max(1, 100 - safeLoss))

  const asOfQuote = market?.quotes.find(q => q.crop_id === crop.id && q.day === asOf)
  const compareQuote = market?.quotes.find(q => q.crop_id === crop.id && q.day === compareDay)
  const missingAsOfQuote = !asOfQuote
  const missingCompareQuote = !compareQuote
  const needsExpectedPrice = missingAsOfQuote && missingCompareQuote && !hasPriceInput

  const demands = [asOfQuote?.demand_kg, compareQuote?.demand_kg].filter(
    (d): d is number => typeof d === "number",
  )
  const minQuoteDemand = demands.length > 0 ? Math.min(...demands) : null
  const maxByDemand =
    minQuoteDemand === null
      ? null
      : safeLoss >= 100
        ? crop.quantity_kg
        : Math.floor((minQuoteDemand * 100) / Math.max(1, 100 - safeLoss))

  const unitHandlingPaise =
    DEFAULT_HARVEST_PAISE_PER_KG +
    Math.floor((effTransportPaise * (100 - safeLoss)) / 100)
  const maxByBudget =
    unitHandlingPaise > 0
      ? Math.floor(resources.operating_budget_paise / unitHandlingPaise)
      : crop.quantity_kg

  const caps = [crop.quantity_kg, maxByWorkers, maxByTruck, maxByBudget]
  if (maxByDemand !== null) caps.push(maxByDemand)
  const maxFeasibleQty = Math.max(0, Math.min(...caps))

  const rawQty = quantityStr.trim() === "" ? crop.quantity_kg : Number(quantityStr)
  const validQty = Number.isInteger(rawQty) && rawQty >= 1 && rawQty <= crop.quantity_kg
  if (quantityStr.trim() !== "" && !validQty) {
    fieldWarnings.quantity = `Enter a whole number between 1 and ${crop.quantity_kg.toLocaleString("en-IN")} kg.`
    blockingErrors.push(`Quantity to test must be between 1 and ${crop.quantity_kg.toLocaleString("en-IN")} kg.`)
  }
  const effectiveQty = validQty ? rawQty : crop.quantity_kg
  const usableQty = Math.floor((effectiveQty * (100 - safeLoss)) / 100)

  // Date & harvest window checks
  const asOfInWindow = Boolean(asOf && asOf >= crop.window_start && asOf <= crop.window_end)
  const compareInWindow = Boolean(compareDay && compareDay >= crop.window_start && compareDay <= crop.window_end)
  if (!asOf || !compareDay || compareDay <= asOf) {
    fieldWarnings.dates = "Comparison date must be at least 1 day after the starting harvest date."
    blockingErrors.push("Choose a comparison date at least 1 day after the starting date.")
  } else if (!asOfInWindow) {
    fieldWarnings.dates = `${asOf} is outside ${crop.name}'s harvest window (${crop.window_start} to ${crop.window_end}).`
    blockingErrors.push(
      `Starting date must be within ${crop.name}'s harvest window (${crop.window_start} to ${crop.window_end}).`,
    )
  } else if (!compareInWindow) {
    fieldWarnings.dates = `Comparison date ${compareDay} is after ${crop.name}'s harvest window (${crop.window_end}), so Wait will not be available.`
  }

  // Worker checks
  if (safeWorkers === 0) {
    fieldWarnings.workers = "0 workers available. Add at least 1 worker to harvest."
    blockingErrors.push("At least 1 worker is required to harvest.")
  } else if (effectiveQty > maxByWorkers) {
    const needed = Math.ceil(effectiveQty / crop.kg_per_worker_day)
    fieldWarnings.workers = `${safeWorkers} worker(s) can pick up to ${maxByWorkers.toLocaleString("en-IN")} kg/day (${crop.kg_per_worker_day} kg/worker). Need ${needed} workers for ${effectiveQty.toLocaleString("en-IN")} kg, or reduce quantity to ${maxByWorkers.toLocaleString("en-IN")} kg.`
  }

  // Quantity / Truck / Demand / Budget checks
  const qtyIssues: string[] = []
  if (usableQty > resources.truck_kg_per_day) {
    qtyIssues.push(
      `Truck limit is ${resources.truck_kg_per_day.toLocaleString("en-IN")} kg/day (reduce quantity to ${maxByTruck.toLocaleString("en-IN")} kg).`,
    )
  }
  if (maxByDemand !== null && effectiveQty > maxByDemand && minQuoteDemand !== null) {
    qtyIssues.push(
      `${market?.name ?? "Market"} demand is ${minQuoteDemand.toLocaleString("en-IN")} kg (reduce quantity to ${maxByDemand.toLocaleString("en-IN")} kg).`,
    )
  }
  if (effectiveQty > maxByBudget) {
    qtyIssues.push(
      `Operating budget (₹${Math.round(resources.operating_budget_paise / 100).toLocaleString("en-IN")}) supports up to ${maxByBudget.toLocaleString("en-IN")} kg.`,
    )
  }
  if (qtyIssues.length > 0 && !fieldWarnings.quantity) {
    fieldWarnings.quantity = qtyIssues.join(" ")
  }

  // Storage check (affects Harvest & Store only)
  const nights =
    asOf && compareDay && compareDay > asOf
      ? Math.round((Date.parse(compareDay + "T00:00:00Z") - Date.parse(asOf + "T00:00:00Z")) / 86_400_000)
      : 1
  const storeCostPaise =
    effectiveQty * DEFAULT_HARVEST_PAISE_PER_KG +
    usableQty * effTransportPaise +
    usableQty * nights * (Number.isFinite(effStoragePaise) ? effStoragePaise : 0)

  if (resources.storage.capacity_kg <= 0) {
    fieldWarnings.storage =
      "Your cold storage has 0 kg capacity, so Harvest & Store is unavailable (Harvest Now and Wait can still run)."
  } else if (usableQty > resources.storage.capacity_kg) {
    fieldWarnings.storage = `Your storage can hold only ${resources.storage.capacity_kg.toLocaleString("en-IN")} kg. Reduce the quantity to ${maxByStorage.toLocaleString("en-IN")} kg or use Harvest Now / Wait.`
  } else if (storeCostPaise > resources.operating_budget_paise) {
    fieldWarnings.storage = `Storing ${usableQty.toLocaleString("en-IN")} kg for ${nights} night(s) costs ₹${Math.round(storeCostPaise / 100).toLocaleString("en-IN")}, exceeding your ₹${Math.round(resources.operating_budget_paise / 100).toLocaleString("en-IN")} budget.`
  }

  // Price check
  if (needsExpectedPrice) {
    fieldWarnings.price = `No mandi price is available for ${crop.name} at ${market?.name ?? "this market"} on these dates. Enter an expected mandi price (₹/kg) to continue.`
    blockingErrors.push(fieldWarnings.price)
  } else if ((missingAsOfQuote || missingCompareQuote) && !hasPriceInput) {
    const missingLabel = missingAsOfQuote ? asOf : compareDay
    fieldWarnings.price = `No mandi quote on ${missingLabel}. Enter an expected price (₹/kg) to include that date.`
  }

  const fitsHarvestAndDispatch =
    safeWorkers > 0 &&
    effectiveQty <= maxByWorkers &&
    usableQty <= resources.truck_kg_per_day &&
    effectiveQty <= maxByBudget

  const harvestNowOk =
    asOfInWindow &&
    fitsHarvestAndDispatch &&
    usableQty > 0 &&
    (!missingAsOfQuote || hasPriceInput) &&
    (!asOfQuote || usableQty <= asOfQuote.demand_kg)

  const waitOk =
    compareInWindow &&
    fitsHarvestAndDispatch &&
    effectiveQty > 0 &&
    (!missingCompareQuote || hasPriceInput) &&
    (!compareQuote || effectiveQty <= compareQuote.demand_kg)

  const storeOk =
    asOfInWindow &&
    fitsHarvestAndDispatch &&
    usableQty > 0 &&
    resources.storage.capacity_kg > 0 &&
    usableQty <= resources.storage.capacity_kg &&
    storeCostPaise <= resources.operating_budget_paise &&
    (!missingCompareQuote || hasPriceInput) &&
    (!compareQuote || usableQty <= compareQuote.demand_kg)

  if (blockingErrors.length === 0 && !harvestNowOk && !waitOk && !storeOk) {
    blockingErrors.push(
      `No strategy fits ${effectiveQty.toLocaleString("en-IN")} kg with your current limits. Reduce quantity to ${maxFeasibleQty.toLocaleString("en-IN")} kg or adjust workers/dates.`,
    )
  }

  return {
    effectiveQty,
    maxFeasibleQty,
    maxByWorkers,
    maxByTruck,
    maxByStorage,
    maxByDemand,
    maxByBudget,
    missingAsOfQuote,
    missingCompareQuote,
    needsExpectedPrice,
    blockingErrors,
    fieldWarnings,
    strategyAvailability: {
      harvestNow: harvestNowOk,
      wait: waitOk,
      store: storeOk,
    },
  }
}
