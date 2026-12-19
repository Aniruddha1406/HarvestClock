"""FAO-56 crop coefficients, soil water capacities, and irrigation efficiency constants.

All Kc, root-depth, and depletion-fraction values are standard reference assumptions
adapted from FAO Irrigation and Drainage Paper No. 56 (Allen et al., 1998) for winter
(Rabi) crops. They are planning estimates, not local field sensor calibrations.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

CropKey = Literal["wheat", "mustard", "peas", "potato", "cauliflower", "spinach"]
GrowthStage = Literal["initial", "development", "mid_season", "late_season"]
SoilType = Literal["sandy", "sandy_loam", "loam", "clay_loam", "clay", "black_cotton"]
IrrigationMethod = Literal["drip", "sprinkler", "furrow", "flood"]

LITRES_PER_MM_ACRE = 4046.856  # 1 acre = 4046.856 m^2; 1 mm depth = 1 L/m^2


@dataclass(frozen=True)
class CropProfile:
    key: CropKey
    name: str
    kc: dict[GrowthStage, float]
    root_depth_m: dict[GrowthStage, float]
    depletion_fraction: float  # FAO-56 p (readily available fraction of TAW)
    frost_threshold_c: float
    cold_wave_threshold_c: float
    frost_sensitive: bool
    cold_advisory: str
    notes: str


@dataclass(frozen=True)
class SoilProfile:
    key: SoilType
    name: str
    fc_mm_per_m: float  # Field capacity (mm water per m soil depth)
    wp_mm_per_m: float  # Permanent wilting point (mm water per m soil depth)
    infiltration_note: str

    @property
    def available_water_mm_per_m(self) -> float:
        return self.fc_mm_per_m - self.wp_mm_per_m


@dataclass(frozen=True)
class MethodProfile:
    key: IrrigationMethod
    name: str
    efficiency: float  # Application efficiency (0–1)
    energy_cost_inr_per_1000l: float  # Default pumping/electricity estimate (INR / 1000 L)
    description: str


GROWTH_STAGE_LABELS: dict[GrowthStage, str] = {
    "initial": "Initial (germination / establishment)",
    "development": "Development (vegetative growth)",
    "mid_season": "Mid-season (flowering / tuber / head formation)",
    "late_season": "Late-season (maturity / pre-harvest)",
}

CROP_PROFILES: dict[CropKey, CropProfile] = {
    "wheat": CropProfile(
        key="wheat",
        name="Wheat",
        kc={"initial": 0.30, "development": 0.75, "mid_season": 1.15, "late_season": 0.40},
        root_depth_m={"initial": 0.30, "development": 0.65, "mid_season": 1.00, "late_season": 1.00},
        depletion_fraction=0.55,
        frost_threshold_c=1.0,
        cold_wave_threshold_c=4.0,
        frost_sensitive=False,
        cold_advisory=(
            "Rabi wheat tolerates mild frost; avoid excess standing water during cold spells to prevent root hypoxia. "
            "Prioritize critical stages (CRI, tillering, flowering, grain fill) rather than stopping irrigation solely for cold."
        ),
        notes="FAO-56 winter wheat reference Kc; crown root initiation (CRI) is sensitive to moisture stress.",
    ),
    "mustard": CropProfile(
        key="mustard",
        name="Mustard",
        kc={"initial": 0.35, "development": 0.75, "mid_season": 1.10, "late_season": 0.35},
        root_depth_m={"initial": 0.25, "development": 0.55, "mid_season": 0.85, "late_season": 0.85},
        depletion_fraction=0.50,
        frost_threshold_c=2.0,
        cold_wave_threshold_c=5.0,
        frost_sensitive=True,
        cold_advisory=(
            "Mustard flowering and pod-filling stages are vulnerable to radiative frost. "
            "Only consider light soil-moisture maintenance before confirmed sub-2°C frost nights; avoid heavy flooding."
        ),
        notes="Winter oilseed reference Kc; key irrigations at pre-flowering and pod development.",
    ),
    "peas": CropProfile(
        key="peas",
        name="Peas",
        kc={"initial": 0.50, "development": 0.85, "mid_season": 1.15, "late_season": 1.10},
        root_depth_m={"initial": 0.25, "development": 0.45, "mid_season": 0.65, "late_season": 0.65},
        depletion_fraction=0.35,
        frost_threshold_c=2.0,
        cold_wave_threshold_c=5.0,
        frost_sensitive=True,
        cold_advisory=(
            "Green peas have shallow roots and sensitive blooms. Avoid waterlogging in cold weather; "
            "maintain even moisture around flowering and pod set, and watch closely when nights drop near 2°C."
        ),
        notes="FAO-56 fresh pea Kc; sensitive to both moisture deficit and waterlogging.",
    ),
    "potato": CropProfile(
        key="potato",
        name="Potato",
        kc={"initial": 0.50, "development": 0.85, "mid_season": 1.15, "late_season": 0.75},
        root_depth_m={"initial": 0.25, "development": 0.40, "mid_season": 0.55, "late_season": 0.55},
        depletion_fraction=0.35,
        frost_threshold_c=2.0,
        cold_wave_threshold_c=5.0,
        frost_sensitive=True,
        cold_advisory=(
            "Potato foliage is highly frost-sensitive below 2°C. Moist soil holds heat slightly better than bone-dry soil, "
            "but do not apply heavy frost-protection irrigation unless clear sub-2°C radiative frost is forecast and drainage is adequate."
        ),
        notes="FAO-56 potato Kc; tuber bulking requires steady moisture without saturation.",
    ),
    "cauliflower": CropProfile(
        key="cauliflower",
        name="Cauliflower",
        kc={"initial": 0.70, "development": 0.90, "mid_season": 1.05, "late_season": 0.95},
        root_depth_m={"initial": 0.20, "development": 0.35, "mid_season": 0.50, "late_season": 0.50},
        depletion_fraction=0.45,
        frost_threshold_c=2.0,
        cold_wave_threshold_c=5.0,
        frost_sensitive=True,
        cold_advisory=(
            "Curd initiation benefits from consistent soil moisture. In cold waves, prefer root-zone irrigation "
            "(drip/furrow) in the morning rather than overhead wetting near freezing nights."
        ),
        notes="FAO-56 crucifer reference Kc; shallow root zone dries faster in sandy soils.",
    ),
    "spinach": CropProfile(
        key="spinach",
        name="Spinach",
        kc={"initial": 0.70, "development": 0.85, "mid_season": 1.00, "late_season": 0.95},
        root_depth_m={"initial": 0.15, "development": 0.25, "mid_season": 0.35, "late_season": 0.35},
        depletion_fraction=0.20,
        frost_threshold_c=0.0,
        cold_wave_threshold_c=3.0,
        frost_sensitive=False,
        cold_advisory=(
            "Spinach is comparatively cold-hardy in Indian winters, but its very shallow roots need frequent light watering. "
            "Avoid irrigating late evening during freezing conditions to reduce leaf-surface ice damage."
        ),
        notes="FAO-56 spinach Kc; frequent light applications perform best.",
    ),
}

SOIL_PROFILES: dict[SoilType, SoilProfile] = {
    "sandy": SoilProfile("sandy", "Sandy", 120.0, 50.0, "Drains quickly; needs lighter, more frequent irrigation."),
    "sandy_loam": SoilProfile("sandy_loam", "Sandy loam", 180.0, 80.0, "Balanced drainage; common in alluvial plains."),
    "loam": SoilProfile("loam", "Loam", 250.0, 120.0, "Ideal water-holding capacity and aeration."),
    "clay_loam": SoilProfile("clay_loam", "Clay loam", 310.0, 170.0, "Good retention; watch for cold-season waterlogging."),
    "clay": SoilProfile("clay", "Clay", 360.0, 220.0, "High retention, slow drainage; space irrigations further apart."),
    "black_cotton": SoilProfile("black_cotton", "Black cotton soil", 380.0, 210.0, "High capacity; cracks when dry, waterlogs if over-irrigated."),
}

METHOD_PROFILES: dict[IrrigationMethod, MethodProfile] = {
    "drip": MethodProfile("drip", "Drip irrigation", 0.90, 0.95, "Delivers water directly to roots; lowest evaporation and fungal risk."),
    "sprinkler": MethodProfile("sprinkler", "Sprinkler", 0.75, 1.35, "Uniform coverage; avoid overhead spraying on freezing nights."),
    "furrow": MethodProfile("furrow", "Furrow", 0.60, 1.15, "Gravity channels between ridges; good for potato and cauliflower."),
    "flood": MethodProfile("flood", "Flood / basin", 0.50, 1.25, "Highest conveyance and runoff loss; common baseline method."),
}


def effective_rainfall_mm(rain_mm: float) -> float:
    """Estimate effective rainfall entering the root zone.

    Light winter drizzle (<2 mm) mostly evaporates off foliage/surface.
    Moderate rainfall (2–25 mm) assumes 80% effectiveness.
    Heavy rainfall (>25 mm) applies higher runoff losses.
    """
    if rain_mm < 2.0:
        return 0.0
    if rain_mm <= 25.0:
        return round(0.80 * rain_mm, 2)
    return round(20.0 + 0.60 * (rain_mm - 25.0), 2)


def crop_water_mm(et0_mm: float, kc: float) -> float:
    """FAO-56 single crop coefficient equation: ETc = ET0 × Kc."""
    return round(max(0.0, et0_mm) * max(0.0, kc), 2)


def gross_irrigation_mm(net_mm: float, efficiency: float) -> float:
    """Account for application efficiency: gross = net / efficiency."""
    if net_mm <= 0:
        return 0.0
    eff = max(0.1, min(1.0, efficiency))
    return round(net_mm / eff, 2)


def mm_to_litres(depth_mm: float, acreage: float) -> float:
    """Convert water depth in mm across acreage into litres."""
    return round(max(0.0, depth_mm) * max(0.0, acreage) * LITRES_PER_MM_ACRE, 1)


def serialize_reference() -> dict:
    return {
        "methodology": (
            "Crop water requirement uses FAO-56 ETc = ET0 × Kc with stage-specific coefficients "
            "and a daily root-zone soil-water balance (TAW, RAW, effective rainfall, and method efficiency). "
            "All default coefficients are reference assumptions, not local field sensor calibrations."
        ),
        "crops": [
            {
                "key": c.key,
                "name": c.name,
                "kc": c.kc,
                "root_depth_m": c.root_depth_m,
                "depletion_fraction": c.depletion_fraction,
                "frost_threshold_c": c.frost_threshold_c,
                "cold_wave_threshold_c": c.cold_wave_threshold_c,
                "frost_sensitive": c.frost_sensitive,
                "cold_advisory": c.cold_advisory,
                "notes": c.notes,
            }
            for c in CROP_PROFILES.values()
        ],
        "growth_stages": [{"key": k, "label": v} for k, v in GROWTH_STAGE_LABELS.items()],
        "soils": [
            {
                "key": s.key,
                "name": s.name,
                "fc_mm_per_m": s.fc_mm_per_m,
                "wp_mm_per_m": s.wp_mm_per_m,
                "available_water_mm_per_m": s.available_water_mm_per_m,
                "infiltration_note": s.infiltration_note,
            }
            for s in SOIL_PROFILES.values()
        ],
        "methods": [
            {
                "key": m.key,
                "name": m.name,
                "efficiency": m.efficiency,
                "efficiency_pct": int(round(m.efficiency * 100)),
                "energy_cost_inr_per_1000l": m.energy_cost_inr_per_1000l,
                "description": m.description,
            }
            for m in METHOD_PROFILES.values()
        ],
    }
