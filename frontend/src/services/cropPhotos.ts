const CUSTOM_PHOTOS_KEY = "harvestclock.cropPhotos.v1"

function readCustomPhotos(): Record<string, string> {
  if (typeof window === "undefined") return {}
  try {
    const raw = window.localStorage.getItem(CUSTOM_PHOTOS_KEY)
    return raw ? (JSON.parse(raw) as Record<string, string>) : {}
  } catch {
    return {}
  }
}

export function getCustomCropPhoto(cropId?: string, name?: string): string | null {
  const photos = readCustomPhotos()
  if (cropId && photos[cropId]) return photos[cropId]
  const key = name?.trim().toLowerCase()
  return key && photos[`name:${key}`] ? photos[`name:${key}`] : null
}

export function saveCustomCropPhoto(cropId: string, dataUrl: string | null) {
  if (typeof window === "undefined") return
  try {
    const photos = readCustomPhotos()
    if (dataUrl) photos[cropId] = dataUrl
    else delete photos[cropId]
    window.localStorage.setItem(CUSTOM_PHOTOS_KEY, JSON.stringify(photos))
  } catch {
    // ignore storage quota errors
  }
}

