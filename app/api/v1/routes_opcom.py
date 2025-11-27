from fastapi import APIRouter, Response, HTTPException
from datetime import date
from typing import List

from app.opcom.pyppeteer_client import fetch_opcom_15min_html
from app.opcom.parser import parse_15min_table
from app.schemas.opcom import IntradayQuarterHour

router = APIRouter(prefix="/opcom", tags=["opcom"])


# @router.get(
#     "/intraday/html",
#     summary="Fetch OPCOM intraday page in 15-min mode (raw HTML)",
# )
# async def get_opcom_intraday_15min_html():
#     try:
#         html = await fetch_opcom_15min_html()
#         qh_list = parse_15min_table(html, delivery_day=date.today())
#     except Exception as e:
#         raise HTTPException(status_code=500, detail=f"OPCOM fetch failed: {e}")
#     return Response(content=qh_list, media_type="text/html")

@router.get("/intraday/json",
    response_model=List[IntradayQuarterHour],
    summary="Get OPCOM intraday 15-min prices as JSON",
)
async def get_opcom_intraday_15min():
    try:
        html = await fetch_opcom_15min_html()
        print('finished fetching opcom data')
        qh_list = parse_15min_table(html, delivery_day=date.today())
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"OPCOM fetch failed: {e}")
    return qh_list

    # Dummy response
    # return [
    #     IntradayQuarterHour(
    #         index=1,
    #         interval="1 (00:00-00:15)",
    #         start=date.today(),
    #         end=date.today(),
    #         low=100.0,
    #         high=120.0,
    #         last=110.0,
    #         ropex_qh=115.0,
    #         vwap1=112.5,
    #         buy_vol=10.0,
    #         sell_vol=12.0,
    #     )
    # ]
