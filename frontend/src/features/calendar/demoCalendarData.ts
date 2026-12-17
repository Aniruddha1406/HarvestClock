import type { components } from "../../types/api"
import farm from "../../../../contracts/fixtures/get_farm.response.json"
import markets from "../../../../contracts/fixtures/get_markets.response.json"
import result from "../../../../contracts/fixtures/optimize.response.json"
import weather from "../../../../contracts/fixtures/get_weather.response.json"

/** Frozen, explicitly synthetic API response examples for calendar previews. */
export const demoCalendarData = {
  farm: farm as components["schemas"]["Farm"],
  markets: markets as components["schemas"]["Markets"],
  result: result as components["schemas"]["OptimizationResult"],
  weather: weather as components["schemas"]["WeatherForecast"],
}
