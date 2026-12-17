import { createRoot } from "react-dom/client"
import type { components } from "./types/api"
import fixture from "../../contracts/fixtures/get_farm.response.json"
import "./index.css"

const farm = fixture as components["schemas"]["Farm"]

function App() {
  return (
    <main className="min-h-screen bg-stone-50 px-6 py-16 text-emerald-950">
      <section className="mx-auto max-w-2xl">
        <p className="font-semibold tracking-widest uppercase">HarvestClock · Demo data</p>
        <h1 className="my-4 text-4xl font-bold">{farm.name}</h1>
        <p>{farm.state} · December 2026 · {farm.resources.workers} workers</p>
        <ul className="mt-8 divide-y divide-stone-200 border-y border-stone-200">
          {farm.crops.map(crop => (
            <li className="flex justify-between py-4" key={crop.id}>
              <span>{crop.name}</span><strong>{crop.quantity_kg} kg</strong>
            </li>
          ))}
        </ul>
      </section>
    </main>
  )
}

createRoot(document.getElementById("root")!).render(<App />)
