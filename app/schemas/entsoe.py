from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel


class IntradayPricesResponse(BaseModel):
    bidding_zone: str
    market: str
    product: Optional[str]
    source: str
    currency: str
    resolution_minutes: int
    start: datetime
    end: datetime
    timestamps: List[datetime]
    prices: List[float]
