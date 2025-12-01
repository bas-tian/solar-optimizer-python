import asyncio
import logging
from datetime import date

import sys, os
import psycopg2

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.append(ROOT)

from app.opcom.pyppeteer_client import fetch_opcom_15min_html
from app.opcom.parser import parse_15min_table



DB_CONFIG = {
    "host": "localhost",
    "port": 5432,
    "user": "postgres",
    "password": "",
    "dbname": "solarizer",
}


def save_qh_list_to_db(qh_list):
    conn = psycopg2.connect(**DB_CONFIG)
    cur = conn.cursor()

    sql = """
    INSERT INTO intraday_prices
      (source, delivery_day, qh_index, start, "end",
       price_low, price_high, price_last,
       price_ropex, price_vwap,
       buy_vol, sell_vol, price_final,
       created_at, updated_at)
    VALUES
      (%s, %s, %s, %s, %s,
       %s, %s, %s,
       %s, %s,
       %s, %s, %s,
       NOW(), NOW())
    ON CONFLICT (source, delivery_day, qh_index) DO UPDATE
      SET start       = EXCLUDED.start,
          "end"       = EXCLUDED."end",
          price_low   = EXCLUDED.price_low,
          price_high  = EXCLUDED.price_high,
          price_last  = EXCLUDED.price_last,
          price_ropex = EXCLUDED.price_ropex,
          price_vwap  = EXCLUDED.price_vwap,
          buy_vol     = EXCLUDED.buy_vol,
          sell_vol    = EXCLUDED.sell_vol,
          price_final = EXCLUDED.price_final,
          updated_at  = NOW();
    """

    for qh in qh_list:
        # qh is an IntradayQuarterHour Pydantic model
        delivery_day = qh.start.date()

        final_price = (
            qh.vwap1
            or qh.ropex_qh
            or qh.last
        )

        cur.execute(
            sql,
            (
                "opcom",        # source
                delivery_day,   # delivery_day (date)
                qh.index,       # qh_index
                qh.start,       # datetime
                qh.end,         # datetime
                qh.low,
                qh.high,
                qh.last,
                qh.ropex_qh,
                qh.vwap1,
                qh.buy_vol,
                qh.sell_vol,
                final_price,
            ),
        )

    conn.commit()
    cur.close()
    conn.close()


async def main():
    logging.basicConfig(
        filename="/Users/sb/Documents/WorkStuff/milpugi/solar-optimizer/opcom.log",
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s"
    )

    logging.info("OPCOM - Script started")

    html = await fetch_opcom_15min_html()
    # print('started parsing data')
    logging.info("OPCOM - Fetch completed")
    qh_list = parse_15min_table(html, delivery_day=date.today())
    # print('started insterting to db')
    if len(qh_list) != 96:
        print(f"Warning: expected 96 QH, got {len(qh_list)}")

    save_qh_list_to_db(qh_list)
    logging.info("OPCOM - Script finished")
    # logging.error("Failed to parse table", exc_info=True)


if __name__ == "__main__":
    asyncio.run(main())
