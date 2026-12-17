# HarvestClock visual redesign

## Initial inspection

The existing pages used abstract farmland artwork, small secondary text and repeated rectangular cards. Estimated returns had the same visual weight as minor metrics. Crop rows did not communicate harvest windows visually. Onboarding had functional validation and persistence that needed to be preserved.

## Changes

| Files | Result |
| --- | --- |
| src/index.css | Requested five-color palette, Fraunces/Manrope hierarchy, asymmetric dashboard, crop collection, responsive styles and accessible focus states |
| src/pages/Landing.tsx | Photographic winter hero, demo-first CTA, actual fixture preview and three product capability sections |
| src/pages/Dashboard.tsx | Prominent net returns, atmospheric weather, digital-twin integration area, crop readiness, resource usage and activity timeline |
| src/pages/FarmPage.tsx | Photo crop cards, harvest-window progress, explicitly unknown crop weather risk and preserved editing/deletion/resource forms |
| src/pages/Onboarding.tsx | Photographic guide, animated progress, step transitions, crop suggestions and farm summary |
| src/pages/Workspace.tsx | Route entrance transitions while preserving routing and responsive navigation |
| src/components/visuals.tsx | Reusable Reveal, CropPhoto, HarvestWindow, RiskLabel and FarmTwinSlot |
| src/components/forms.tsx | Optional accessible crop selection, preserving manual entry and validation |
| src/services/api.ts | Read-only preview method through the fixture adapter |
| src/main.tsx | Pass preview data into landing and onboarding without changing saved-farm behavior |
| public/images/*.webp, public/images/ASSETS.md | Seven compressed photographs and source/license credits |
| package.json, package-lock.json | Self-hosted font packages and explicit Node development types |
| tsconfig.json | Type-check browser checks and QA configuration alongside the app |
| checks/foundation.spec.ts | Preserve behavioral assertions using crop-card selectors |
| checks/visual.spec.ts | Rendered page verification at desktop, tablet and mobile widths |
| README.md, ../docs/PROGRESS.md | Updated integration guidance and A1 task status |

## Verification

Six Playwright scenarios passed in installed headless Edge. These include the existing functional flows and rendered-page checks at 1440, 900 and 390 pixels. Fifteen screenshots cover landing, dashboard, crop management, onboarding and crop selection. Browser exceptions, image loading and document overflow are checked. The screenshots were visually inspected across the four requested pages at desktop and mobile sizes, with tablet layout additionally exercised.

TypeScript, ESLint and the production build passed. Vite emits dependency warnings about ignored use-client directives. No cloud deployment was performed.

The browser review led to a corrected crop-button accessible name, restored mobile header CTA, improved headline wrapping and larger crop action targets.

## Integration limits

Financial values remain direct displays of the demonstration plan. Crop maturity indicators represent entered harvest windows and do not claim biological measurements. Current storage inventory and crop-specific weather risk remain unknown. FarmTwinSlot exposes the A2 integration area and accepts children, without drawing or simulating farm plots. The existing calendar and service integration placeholders remain available.

The redesign preserves the local farm adapter, integer-paise representation, validation and persistence. Backend files, shared schemas and A2-owned directories were not modified. Stock photography illustrates the product and does not show the demonstration farm.
