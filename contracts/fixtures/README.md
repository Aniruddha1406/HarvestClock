# Frozen West Bengal demo

All JSON here is demonstration data. Locations, productivity, handling charges, storage costs, demand, prices, weather, risks, explanations and schedules are synthetic. No provider, model or solver produced these examples.

Load get_farm.response.json as the complete seed. Farm wb-01 in Hooghly has 4,900 kg, eight workers, a 1,000 kg/day truck, 800 kg of storage and ₹30,000 operating budget. Use 2026-12-19 through 2026-12-30 in Asia/Kolkata.

| Crop | kg | December 2026 inclusive | Starting ₹/kg at m0 |
| --- | ---: | --- | ---: |
| Potato | 2000 | 20–30 | 18 |
| Strawberry | 300 | 20–23 | 160 |
| Cauliflower | 800 | 21–26 | 24 |
| Green peas | 500 | 22–27 | 48 |
| Carrot | 600 | 20–29 | 22 |
| Tomato | 700 | 19–25 | 28 |

Daily prices rise 50 paise/kg. m1 and m2 pay ₹1 and ₹2 less per kg respectively. Each accepts up to 1,000 kg per crop daily. Assume 150 kg per worker-day, ₹3/kg total handling including labour and transport, ₹1/kg per storage night and zero spoilage. The crisis leaves two workers on 20 December. The comparison for 700 kg of tomatoes is independent of calendar bookings.

Files follow OpenAPI operationId.request.json and operationId.response.json. Only body-bearing operations have request files. Path parameters use wb-01 for farms, potato for crop edits and plan-1 for plan lookup and approval. Examples represent independent calls. create_farm starts empty. get_farm already includes all crops. Sources on standalone resource and health examples are implicit in this fixture directory.

Frontend example from frontend/src/main.tsx

```ts
import type { components } from "./types/api"
import example from "../../contracts/fixtures/optimize.response.json"
const result = example as components["schemas"]["OptimizationResult"]
```

Use the checked-in JSON directly. Pytest validates every request and response against its operation and checks both reference schedules.
