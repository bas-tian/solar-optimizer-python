from fastapi import APIRouter, HTTPException

from app.schemas.optimization import (
    OptimizationRequest,
    OptimizationResult,
    DayAheadOptimizationRequest,
    DayAheadOptimizationResult,
    IntradayOptimizationRequest,
    IntradayOptimizationResult,
)
from app.models.optimization import (
    optimize_battery_operation,
    run_dayahead_optimization,
    run_intraday_optimization,
)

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

