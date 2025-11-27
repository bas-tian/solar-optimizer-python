from datetime import datetime
from pydantic import BaseModel
from typing import Optional

class IntradayQuarterHour(BaseModel):
    index: int
    interval: str              # "95 (23:30-23:45)"
    start: datetime            # 2025-11-26T23:30:00
    end: datetime              # 2025-11-26T23:45:00
    low: Optional[float]
    high: Optional[float]
    last: Optional[float]
    ropex_qh: Optional[float]  # ROPEX_ID for quarter hour
    vwap1: Optional[float]
    buy_vol: Optional[float]
    sell_vol: Optional[float]
