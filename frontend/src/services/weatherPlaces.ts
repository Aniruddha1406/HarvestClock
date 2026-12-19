import type { FarmService } from "./api"

export type Intelligence = Awaited<ReturnType<FarmService["intelligence"]>>

export type WeatherPlace = {
  id: string
  label: string
  latitude: number
  longitude: number
}

export const WEATHER_PLACES: WeatherPlace[] = [
  { id: "nadia", label: "Nadia, West Bengal", latitude: 23.47, longitude: 88.56 },
  { id: "bardhaman", label: "Purba Bardhaman, West Bengal", latitude: 23.23, longitude: 87.86 },
  { id: "bankura", label: "Bankura, West Bengal", latitude: 23.23, longitude: 87.07 },
  { id: "medinipur", label: "Paschim Medinipur, West Bengal", latitude: 22.43, longitude: 87.32 },
  { id: "birbhum", label: "Birbhum, West Bengal", latitude: 23.84, longitude: 87.62 },
  { id: "murshidabad", label: "Murshidabad, West Bengal", latitude: 24.18, longitude: 88.27 },
  { id: "jalpaiguri", label: "Jalpaiguri, West Bengal", latitude: 26.54, longitude: 88.72 },
  { id: "darjeeling", label: "Darjeeling, West Bengal", latitude: 27.04, longitude: 88.26 },
  { id: "kolkata", label: "Kolkata, West Bengal", latitude: 22.57, longitude: 88.36 },
  { id: "patna", label: "Patna, Bihar", latitude: 25.59, longitude: 85.14 },
  { id: "nashik", label: "Nashik, Maharashtra", latitude: 19.99, longitude: 73.79 },
  { id: "ludhiana", label: "Ludhiana, Punjab", latitude: 30.9, longitude: 75.85 },
]

