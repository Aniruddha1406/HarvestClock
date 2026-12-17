# HarvestClock frontend

Run npm ci and npm run dev from this directory. The app opens at http://localhost:5173. The landing page offers onboarding and a demo farm. All seven workspace routes support direct navigation after a farm has been saved.

## Development checks

- npm run typecheck
- npm run lint
- npm run build
- npm run e2e

Playwright uses Chromium by default. Install it with npx playwright install chromium. To use installed Edge in PowerShell, set $env:PW_CHANNEL='msedge'. The frontend suite lives in checks/ and covers demo entry, invalid date windows, crop CRUD, resource persistence, stale plan handling, full onboarding, empty crops, mobile navigation and corrupt saved-data recovery. qa.config.ts starts Vite. The prior A6 smoke test under e2e/ describes the original fixture-only landing screen and should be migrated by A6.

## Data and integration

services/api.ts exports FarmService and the fixture/localStorage adapter. Pages never import JSON. Replace the adapter with HTTP calls without changing page inputs. Keep errors visible and never silently substitute demo intelligence for failed live data. The current implementation saves one active farm per browser. Opening the demo or completing another onboarding replaces it.

Snapshot wraps the shared Farm DTO with local areaHa and pristine metadata. All entered data is labelled local planning. Farm source remains demo while using this adapter. Area has no shared contract field and is deliberately kept outside Farm. No backend or shared contracts were changed.

The reference date comes from the weather fixture for the demo farm, including after editing. Other farms use the current Asia/Kolkata calendar date. Net returns are displayed directly from the reference plan without frontend financial calculation. Changing crops or resources hides that plan and its activities. INR conversions only translate form/display values to integer paise.

Current storage occupancy is unavailable in the contract. The dashboard shows capacity and an unknown utilization value. The weather card shows fixture frost risk, rainfall and temperatures without inventing an alert. User-created farms show a weather empty state.

## Handoff

A2 can pass FarmMap as children to FarmTwinSlot in pages/FarmPage.tsx and pages/Dashboard.tsx, using snapshot.farm. The shared wrapper lives in components/visuals.tsx. Calendar integration uses IntegrationSlot kind="harvest-calendar" in main.tsx. Both wrappers accept children and expose data-integration-slot attributes. No A2-owned files were modified.

A3 needs to implement farm creation, crop CRUD and resource replacement behind FarmService. Coordinate area support and current inventory with A0. Live onboarding will need create-farm followed by crop writes, including partial-failure recovery.

A4 and A5 can connect the simulator, markets, crisis and assistant routes, currently explicit integration empty states. No optimizer or financial algorithm is implemented in the UI. A6 should configure SPA history rewrites for production hosting and integrate the new browser scenarios with CI.

## Design system

The palette combines forest green, warm ivory, muted amber and winter blue. index.css defines shared layout and responsive styling. components/ui/button.tsx follows shadcn/ui Button composition with Radix Slot, CVA and Tailwind class merging. Shared cards, labelled fields, badges, empty states and integration slots support new modules. Forms provide native input constraints plus date-order and integer validation. Navigation includes active states, a keyboard skip link, mobile dismissal and reduced-motion support.

## Visual redesign

Landing, dashboard, crop management and onboarding use the requested forest, leaf, ivory, amber and frost palette. Fraunces and Manrope are self-hosted. Framer Motion handles section reveals, crop hover feedback, route entrances and step transitions. All motion respects reduced-motion preferences.

The landing preview uses api.preview() and api.intelligence() through the existing fixture service. It never writes a farm until the demo action is chosen. Farm editing, routing, form validation and browser persistence remain intact.

Crop readiness is based solely on entered harvest dates. Timeline progress represents the elapsed harvest window, not measured biological maturity. Crop weather risk is explicitly unassessed. Resource bars show today's allocations from the unchanged demo plan. A striped track represents unavailable inventory, not zero occupancy.

Optimized WebP imagery is local under public/images/. Source links and license details are in public/images/ASSETS.md. These images are decorative stock photography and do not depict the demo farm.

checks/visual.spec.ts visits the landing page, dashboard, crop management and onboarding at 1440, 900 and 390 pixels. It also tests crop suggestion selection, checks horizontal overflow, verifies image loading and records browser exceptions. Rendered captures are saved under test-results/redesign/. The existing behavioral checks still cover crop CRUD, resources, persistence, onboarding, date validation and error recovery.
