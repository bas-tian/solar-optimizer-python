from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from typing import List
from datetime import datetime

from app.entsoe.client import get_intraday_series
from app.schemas.entsoe import IntradayPricesResponse
from app.entsoe.client import get_day_ahead_series, EntsoeClientError


router = APIRouter()


class DayAheadPricesResponse(BaseModel):
    bidding_zone: str
    date: str
    prices: List[float]
    count: int
    timestamps: List[str] | None = None         # 👈 NEW (optional)
    delta_t_hours: float | None = None          # 👈 NEW (optional)

@router.get("/dayahead-prices", response_model=DayAheadPricesResponse)
async def dayahead_prices(bidding_zone: str, date: str):
    """
    Example:
    GET /api/v1/dayahead-prices?bidding_zone=10YRO-TEL------P&date=2025-11-15
    """
    try:
        timestamps, prices = get_day_ahead_series(
            bidding_zone=bidding_zone,
            date_str=date,
        )

        n = len(prices)
        if n == 0:
            raise EntsoeClientError("ENTSO-E returned 0 prices")

        delta_t_hours = None
        if n > 1:
            delta_t_hours = (timestamps[1] - timestamps[0]).total_seconds() / 3600.0

        return DayAheadPricesResponse(
            bidding_zone=bidding_zone,
            date=date,
            prices=prices,
            count=n,
            timestamps=[ts.isoformat() for ts in timestamps],
            delta_t_hours=delta_t_hours,
        )

    except EntsoeClientError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Unexpected error: {e}")


router = APIRouter(prefix="/entsoe", tags=["entsoe"])

@router.get("/intraday-prices", response_model=IntradayPricesResponse)
def intraday_prices(
    bidding_zone: str = Query(...),
    start: datetime = Query(...),
    end: datetime = Query(...),
):
    (
        timestamps,
        prices,
        resolution_minutes,
        product_code,
    ) = get_intraday_series(bidding_zone, start, end)

    return IntradayPricesResponse(
        bidding_zone=bidding_zone,
        market="intraday",
        product=product_code,
        source="entsoe",
        currency="EUR",
        resolution_minutes=resolution_minutes,
        start=start,
        end=end,
        timestamps=timestamps,
        prices=prices,
    )
