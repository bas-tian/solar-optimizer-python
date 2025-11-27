# app/opcom/parser_15min.py
import re
from datetime import date, datetime, timedelta
from typing import List, Optional

from bs4 import BeautifulSoup

from app.schemas.opcom import IntradayQuarterHour


def _to_float(value: str) -> Optional[float]:
    value = value.strip()
    if value == "-" or value == "":
        return None
    value = value.replace(",", "")
    try:
        return float(value)
    except ValueError:
        return None


def _combine_date_time(d: date, hhmm: str) -> datetime:
    """
    Combine delivery date + HH:MM into a datetime.
    Special case: 24:00 -> next day 00:00.
    """
    h, m = hhmm.split(":")
    h_i = int(h)
    m_i = int(m)

    if h_i == 24:
        return datetime(d.year, d.month, d.day, 0, m_i) + timedelta(days=1)

    return datetime(d.year, d.month, d.day, h_i, m_i)


def parse_15min_table(html: str, delivery_day: date) -> List[IntradayQuarterHour]:
    """
    Parse OPCOM intraday 15-min table rows from HTML into structured data.

    We look for rows like:
      <tr class="alb">
        <td>95 (23:30-23:45)</td>
        <td>73.40</td>
        <td>84.00</td>
        <td>84.00</td>
        <td>80.29</td>
        <td>-</td>
        <td>29.9</td>
        <td>3.5</td>
      </tr>

    Columns:
      0: "index (HH:MM-HH:MM)"
      1: low
      2: high
      3: last
      4: ROPEX_ID (quarter hour)
      5: VWAP_{1} (can be "-")
      6: Buy Vol [MWh]
      7: Sell Vol [MWh]
    """
    soup = BeautifulSoup(html, "lxml")

    # Only data rows have class "alb" or "color"
    rows = soup.select("tr.alb, tr.color")

    results: List[IntradayQuarterHour] = []

    pattern = re.compile(r"^(\d+)\s*\((\d{2}:\d{2})-(\d{2}:\d{2})\)")

    for tr in rows:
        tds = tr.find_all("td")
        if len(tds) < 8:
            continue

        first_text = tds[0].get_text(strip=True)
        m = pattern.match(first_text)
        if not m:
            # Not a quarter-hour row
            continue

        index = int(m.group(1))
        start_str = m.group(2)
        end_str = m.group(3)

        start_dt = _combine_date_time(delivery_day, start_str)
        end_dt = _combine_date_time(delivery_day, end_str)

        low = _to_float(tds[1].get_text())
        high = _to_float(tds[2].get_text())
        last = _to_float(tds[3].get_text())
        ropex_qh = _to_float(tds[4].get_text())
        vwap1 = _to_float(tds[5].get_text())
        buy_vol = _to_float(tds[6].get_text())
        sell_vol = _to_float(tds[7].get_text())

        results.append(
            IntradayQuarterHour(
                index=index,
                interval=first_text,
                start=start_dt,
                end=end_dt,
                low=low,
                high=high,
                last=last,
                ropex_qh=ropex_qh,
                vwap1=vwap1,
                buy_vol=buy_vol,
                sell_vol=sell_vol,
            )
        )

    # sort by index just in case
    results.sort(key=lambda r: r.index)
    return results
