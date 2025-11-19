from fastapi import APIRouter, HTTPException

from app.schemas.optimization import (
    OptimizationRequest,
    OptimizationResult,
    DayAheadOptimizationRequest,
    DayAheadOptimizationResult,
    IntradayOptimizationRequest,
    IntradayOptimizationResult,
    PlantDayAheadOptimizationRequest,
)
from app.models.optimization import (
    optimize_battery_operation,
    run_dayahead_optimization,
    run_intraday_optimization,
)

def _dummy_pv_profile_96(
    p_max_kw: float,
    sunrise_local: float = 7.0,
    sunset_local: float = 17.0,
    utc_offset: float = 2.0,  # RO winter time (local ≈ UTC+2)
) -> list[float]:
    """
    Generate a simple 96-point (15-min) PV power profile for one day.

    - Bell-shaped curve between sunrise and sunset (local time).
    - Peak is approximately p_max_kw around local noon.
    - Zero at night.

    This is just for testing; later you can replace it with a real forecast.
    """
    import math

    pv: list[float] = []

    for i in range(96):
        # 4 intervals per hour -> index → UTC hour
        utc_hour = i / 4.0
        local_hour = (utc_hour + utc_offset) % 24.0

        if local_hour <= sunrise_local or local_hour >= sunset_local:
            pv.append(0.0)
            continue

        # Normalize between sunrise and sunset: 0 → sunrise, 1 → sunset
        t = (local_hour - sunrise_local) / (sunset_local - sunrise_local)

        # Smooth bell using sine, slightly sharpened
        shape = math.sin(math.pi * t) ** 1.3
        pv.append(max(0.0, shape) * float(p_max_kw))

    return pv


router = APIRouter()


@router.post("/optimize", response_model=OptimizationResult)
async def optimize_endpoint(payload: OptimizationRequest):
    try:
        result = optimize_battery_operation(payload)
        return OptimizationResult(**result)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/optimize/dayahead", response_model=DayAheadOptimizationResult)
async def optimize_dayahead_endpoint(payload: DayAheadOptimizationRequest):
    try:
        result = run_dayahead_optimization(payload)
        return result
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.post("/optimize/intraday", response_model=IntradayOptimizationResult)
async def optimize_intraday(payload: IntradayOptimizationRequest):
    try:
        return run_intraday_optimization(payload)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Unexpected error: {e}")

@router.post("/optimize/dayahead/plant", response_model=DayAheadOptimizationResult)
async def optimize_dayahead_plant(payload: PlantDayAheadOptimizationRequest):
    """
    Endpoint used when Laravel sends the full plant config.

    Laravel payload example:
    {
      "bidding_zone": "10YRO-TEL------P",
      "date": "2025-11-09",
      "installed_power_kw": 800,
      "battery": {
        "capacity_kwh": 200,
        "p_charge_max_kw": 50,
        "p_discharge_max_kw": 50,
        "soc_min": 20,
        "soc_max": 180,
        "soc_init": 100,
        "eta_charge": 0.95,
        "eta_discharge": 0.95
      },
      "debug": true
    }

    The PV profile is generated server-side based on installed_power_kw,
    and we delegate to the existing run_dayahead_optimization().
    """
    try:
        # 1) Generate a 96×15-min dummy PV profile from plant size
        pv_profile = _dummy_pv_profile_96(payload.installed_power_kw)

        # 2) Wrap into the existing DayAheadOptimizationRequest
        dayahead_request = DayAheadOptimizationRequest(
            bidding_zone=payload.bidding_zone,
            date=payload.date,
            pv_profile=pv_profile,
            battery=payload.battery,
            # In your current setup, day-ahead runs on a fixed 0.25h grid.
            delta_t_hours=0.25,
        )

        # 3) Reuse your existing day-ahead pipeline
        result = run_dayahead_optimization(dayahead_request)

        # 4) Optionally you can augment result.debug here based on payload.debug
        # (for now, we just return the result as-is)
        return result
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
