# Farm digital twin

Import `FarmDigitalTwin` from `src/features/farm`. A1 can mount it in the existing `FarmTwinSlot` on My Farm or the dashboard.

```tsx
<FarmTwinSlot farmName={snapshot.farm.name} crops={snapshot.farm.crops.length}>
  <FarmDigitalTwin
    farm={snapshot.farm}
    asOf={today}
    plan={snapshot.pristine ? intelligence?.plan : undefined}
    weather={snapshot.pristine ? intelligence?.weather : undefined}
  />
</FarmTwinSlot>
```

- Pass the current shared `Farm` DTO and an ISO date in Asia/Kolkata. Every crop ID gets its own plot, including multiple lots with the same name. Use `farm={null}` for an empty selection and `loading` during the initial request.
- Pass the latest valid `HarvestPlan` and `WeatherForecast`. Replace or clear a stale plan after editing a farm. The component ignores inputs for other farm IDs and reads updated props on each render.
- Pass `observations` by crop ID when maturity, crop-specific vulnerability, a confirmed harvested/stored state or a current recommendation is available. The v1 API has no corresponding fields. Missing measurements stay unknown. Farm-level forecast values appear separately in the details. Plan rows are scheduled actions and do not confirm that a crop was harvested or stored.
- Pass `simulatedEvents` using the shared `CrisisEvent` DTO. An empty affected crop list applies across the farm. Upcoming events inside each crop's window appear in its details. Simulated frost and heavy rain also have a striped badge, separate from observed risk status.
- The view gives confirmed harvested/stored state priority, followed by assessed weather risk and harvest scheduled for the selected date. The approaching status covers crops in their window or within three calendar days of it. “Healthy” is a neutral pre-window status outside that period when no risk is reported. It does not represent a crop health assessment.
- For a fixture-only preview, call `loadDemoFarmTwin()` from `src/features/farm/demo` and pass the returned props. It reads the existing fixture service without saving a farm. Crop-specific maturity and vulnerability are unavailable in the fixture.
