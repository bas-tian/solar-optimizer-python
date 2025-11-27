from fastapi import FastAPI
from app.api.v1.routes_optimization import router as optimization_router
from app.api.v1.routes_entsoe import router as entsoe_router
from app.api.v1.routes_opcom import router as opcom_router

app = FastAPI(
    title="Solar Optimizer MILP API",
    version="0.1.0",
)

app.include_router(optimization_router, prefix="/api/v1", tags=["optimization"])
app.include_router(entsoe_router, prefix="/api/v1", tags=["entsoe"])
app.include_router(opcom_router, prefix="/api/v1", tags=["opcom"])


