from typing import List, Optional
from pydantic import BaseModel, Field



class BatteryParams(BaseModel):
    capacity_kwh: float
    p_charge_max_kw: float
    p_discharge_max_kw: float
    soc_min: float
    soc_max: float
    soc_init: float
    eta_charge: float = Field(..., description="η_charge, between 0 and 1")
    eta_discharge: float = Field(..., description="η_discharge, between 0 and 1")


class OptimizationRequest(BaseModel):
    prices: List[float]
    pv_profile: List[float]
    battery: BatteryParams
    delta_t_hours: float = 1.0


class OptimizationResult(BaseModel):
    objective_value: float
    p_charge: List[float]
    p_discharge: List[float]
    p_export: List[float]
    soc: List[float]


# ---- NEW: pentru endpoint-ul high-level day-ahead ----

class DayAheadOptimizationRequest(BaseModel):
    bidding_zone: str = Field(..., example="10YRO-TEL------P")
    # folosim string, ca la endpointul ENTSO-E existent
    date: str = Field(..., example="2025-11-11")
    pv_profile: List[float] = Field(
        ...,
        description="Profil PV forecast, 96 valori (15 minute) aliniate cu prețurile ENTSO-E",
    )
    battery: BatteryParams
    # Pentru day-ahead folosim un grid fix de 96 × 15 minute => 0.25 h.
    delta_t_hours: float = Field(
        0.25,
        description="Rezoluția orizontului (ore). Pentru day-ahead folosim 0.25 (96 × 15 minute).",
    )

class DayAheadOptimizationResult(BaseModel):
    bidding_zone: str
    date: str
    # întotdeauna 0.25 pentru day-ahead în setup-ul curent
    delta_t_hours: float

    # Timestamp ISO pe fiecare pas de timp (96 puncte)
    timestamps: List[str]

    prices: List[float]
    pv_profile: List[float]

    objective_value: float
    p_charge: List[float]
    p_discharge: List[float]
    p_export: List[float]
    soc: List[float]

class IntradayOptimizationRequest(BaseModel):
    bidding_zone: str = Field(..., example="10YRO-TEL------P")

    # Momentul la care rulezi re-optimizarea (intraday)
    now: str = Field(..., example="2025-11-11T12:15:00+00:00")

    # Timestamps pentru orizontul rămas (de la 'now' încolo)
    timestamps: List[str] = Field(
        ...,
        description="Timestamps ISO pentru fiecare pas de timp, de la now la finalul orizontului",
    )

    # Prețuri intraday pentru aceleași timestamps
    prices: List[float] = Field(
        ..., description="Prețuri intraday (EUR/MWh) pentru fiecare timestamp"
    )

    # Profil PV forecast pentru orizontul rămas
    pv_profile: List[float] = Field(
        ..., description="Profil PV forecast aliniat cu timestamps (kW)"
    )

    battery: BatteryParams

    soc_current: float = Field(
        ...,
        description="SOC curent la momentul 'now' (aceleași unități ca soc_min/soc_max)",
    )

    delta_t_hours: Optional[float] = Field(
        None,
        description="Dacă e null, se calculează din diferența dintre primele două timestamps",
    )


class IntradayOptimizationResult(BaseModel):
    bidding_zone: str
    now: str
    delta_t_hours: float

    timestamps: List[str]

    prices: List[float]
    pv_profile: List[float]

    objective_value: float
    p_charge: List[float]
    p_discharge: List[float]
    p_export: List[float]
    soc: List[float]

class PlantDayAheadOptimizationRequest(BaseModel):
    """
    Request for optimizing a whole plant in day-ahead mode.

    Laravel will typically fill this from solarplant_profiles.
    We generate the 96-point PV profile server-side based on installed_power_kw.
    """
    bidding_zone: str = Field(..., example="10YRO-TEL------P")
    date: str = Field(..., example="2025-11-09")

    # Peak PV plant power (AC) in kW (e.g. 1000 for a 1 MW plant)
    installed_power_kw: float = Field(
        ...,
        description="Installed PV capacity in kW, used to generate dummy 96-point PV profile.",
    )

    # Same structure as before; Laravel can map your solarplant_profiles row into this
    battery: BatteryParams

    # Forwarded into the underlying day-ahead optimization
    debug: Optional[bool] = False

