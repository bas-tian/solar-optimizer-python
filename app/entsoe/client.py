import requests
from datetime import datetime, timedelta, timezone
from lxml import etree
from typing import List, Tuple

from app.core.config import settings


class EntsoeClientError(Exception):
    pass


def get_day_ahead_series(
    bidding_zone: str,
    date_str: str,
) -> tuple[list[datetime], list[float]]:
    """
    Fetch Day-Ahead prices and corresponding timestamps for a single UTC day.

    Returns:
        (timestamps, prices) where both have length 96 (15-min resolution).
    """
    if not settings.entsoe_api_key:
        raise EntsoeClientError("ENTSOE_API_KEY not set in environment")

    # Parse date
    try:
        day = datetime.strptime(date_str, "%Y-%m-%d")
    except ValueError:
        raise EntsoeClientError("Invalid date format, expected YYYY-MM-DD")

    # Query exactly one UTC day [00:00, 23:59:59] → should yield 96 × 15min points
    start = datetime(day.year, day.month, day.day, 0, 0, tzinfo=timezone.utc)
    end = start + timedelta(hours=23, minutes=59, seconds=59)

    fmt = "%Y%m%d%H00"

    params = {
        "securityToken": settings.entsoe_api_key,
        "documentType": "A44",  # Day-Ahead Prices
        "in_Domain": bidding_zone,
        "out_Domain": bidding_zone,
        "periodStart": start.strftime(fmt),
        "periodEnd": end.strftime(fmt),
    }

    url = "https://web-api.tp.entsoe.eu/api"

    # --- HTTP call ---
    try:
        response = requests.get(url, params=params, timeout=30)
    except requests.RequestException as e:
        raise EntsoeClientError(f"Request error: {e}")

    if response.status_code != 200:
        snippet = response.text[:500]
        raise EntsoeClientError(
            f"ENTSO-E API returned status {response.status_code}: {snippet}"
        )

    # --- Parse XML ---
    try:
        root = etree.fromstring(response.content)
    except etree.XMLSyntaxError as e:
        raise EntsoeClientError(f"Failed to parse XML: {e}")

    ns = {"ns": root.nsmap.get(None, "")}

    timestamps: list[datetime] = []
    prices: list[float] = []

    for ts in root.findall(".//ns:TimeSeries", namespaces=ns):
        for period in ts.findall(".//ns:Period", namespaces=ns):
            # timeInterval start
            ti = period.find("ns:timeInterval", namespaces=ns)
            if ti is None:
                continue
            start_el = ti.find("ns:start", namespaces=ns)
            if start_el is None or not start_el.text:
                continue

            # ENTSO-E uses ISO timestamps, often with trailing Z for UTC
            start_dt = datetime.fromisoformat(start_el.text.replace("Z", "+00:00"))

            # resolution: PT60M, PT30M, PT15M, etc.
            res_el = period.find("ns:resolution", namespaces=ns)
            if res_el is None or not res_el.text:
                continue

            res_str = res_el.text
            if res_str == "PT60M":
                step_minutes = 60
            elif res_str == "PT30M":
                step_minutes = 30
            elif res_str == "PT15M":
                step_minutes = 15
            else:
                raise EntsoeClientError(f"Unknown resolution: {res_str}")

            for point in period.findall("ns:Point", namespaces=ns):
                pos_el = point.find("ns:position", namespaces=ns)
                price_el = point.find("ns:price.amount", namespaces=ns)
                if pos_el is None or price_el is None:
                    continue
                if pos_el.text is None or price_el.text is None:
                    continue

                try:
                    price = float(price_el.text)
                    pos = int(pos_el.text)
                except ValueError:
                    continue

                ts_dt = start_dt + timedelta(minutes=step_minutes * (pos - 1))

                timestamps.append(ts_dt)
                prices.append(price)

    if not prices:
        raise EntsoeClientError("No prices found in ENTSO-E response")

    # 🔒 Hard constraint: exactly 96 × 15min points
    if len(prices) != 96:
        raise EntsoeClientError(
            f"Expected 96 day-ahead prices for {date_str}, but got {len(prices)}."
        )

    if len(timestamps) != len(prices):
        raise EntsoeClientError(
            f"Mismatched lengths: {len(timestamps)} timestamps vs {len(prices)} prices."
        )

    return timestamps, prices


def get_day_ahead_prices(bidding_zone: str, date_str: str) -> list[float]:
    """
    Backwards-compatible wrapper returning only prices.
    """
    _, prices = get_day_ahead_series(bidding_zone, date_str)
    return prices

    
def format_entsoe_datetime(dt: datetime) -> str:
    """Format datetime as ENTSO-E expects: YYYYMMDDHHMM"""
    return dt.strftime("%Y%m%d%H%M")


def get_intraday_series(
    bidding_zone: str,
    start: datetime,
    end: datetime,
) -> Tuple[List[datetime], List[float], int, str]:
    """
    Fetch intraday prices from ENTSO-E (DocumentType A13).
    Returns:
        timestamps: list[datetime]
        prices: list[float]
        resolution_minutes: int
        product_code: str
    """

    if settings.entsoe_api_key is None:
        raise RuntimeError("Missing ENTSOE_API_KEY")

    url = "https://transparency.entsoe.eu/api"

    params = {
        "securityToken": settings.entsoe_api_key,
        "documentType": "A13",       # Intraday prices
        "in_Domain": bidding_zone,
        "out_Domain": bidding_zone,
        "periodStart": format_entsoe_datetime(start),
        "periodEnd": format_entsoe_datetime(end),
    }

    resp = requests.get(url, params=params)
    if resp.status_code != 200:
        raise RuntimeError(f"ENTSO-E intraday HTTP {resp.status_code}: {resp.text}")

    xml = resp.text

    try:
        root = etree.fromstring(xml.encode())
    except Exception as e:
        raise RuntimeError(f"Failed to parse ENTSO-E intraday XML: {e}\n{xml}")

    ns = {
        "ns": "urn:iec62325.351:tc57wg16:451-3:publicationdocument:7:3"
    }

    # Extract TimeSeries elements
    ts_elements = root.findall(".//ns:TimeSeries", ns)
    if not ts_elements:
        raise RuntimeError("No TimeSeries found in intraday ENTSO-E response")

    timestamps: List[datetime] = []
    prices: List[float] = []
    resolution_minutes = None
    product_code = "A13"

    for ts in ts_elements:
        period = ts.find("ns:Period", ns)
        if period is None:
            continue

        # resolution like "PT15M"
        resolution_str = period.findtext("ns:resolution", namespaces=ns)
        if resolution_str == "PT60M":
            resolution_minutes = 60
        elif resolution_str == "PT30M":
            resolution_minutes = 30
        else:
            resolution_minutes = 15  # Default for most intraday areas

        start_str = period.findtext("ns:timeInterval/ns:start", namespaces=ns)
        if start_str is None:
            continue

        period_start = datetime.fromisoformat(start_str)

        points = period.findall("ns:Point", ns)
        for p in points:
            position = int(p.findtext("ns:position", namespaces=ns))
            price_str = p.findtext("ns:price.amount", namespaces=ns)

            if price_str is None:
                continue

            price = float(price_str)

            # Calculate timestamp = start + (position - 1) * resolution
            ts_point = period_start + timedelta(minutes=resolution_minutes * (position - 1))

            timestamps.append(ts_point)
            prices.append(price)

    if len(timestamps) == 0:
        raise RuntimeError("ENTSO-E intraday returned no price points")

    if len(timestamps) != len(prices):
        raise RuntimeError("ENTSO-E intraday mismatch timestamps/prices length")

    return timestamps, prices, resolution_minutes, product_code
