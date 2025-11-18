import requests
from datetime import datetime, timedelta, timezone
from lxml import etree

from app.core.config import settings


class EntsoeClientError(Exception):
    pass


def get_day_ahead_series(bidding_zone: str, date_str: str) -> tuple[list[datetime], list[float]]:
    """
    Fetch Day-Ahead prices and corresponding timestamps.

    :return: (timestamps, prices)
    """

    if not settings.entsoe_api_key:
        raise EntsoeClientError("ENTSOE_API_KEY not set in environment")

    try:
        day = datetime.strptime(date_str, "%Y-%m-%d")
    except ValueError:
        raise EntsoeClientError("Invalid date format, expected YYYY-MM-DD")

    start = datetime(day.year, day.month, day.day, 0, 0, tzinfo=timezone.utc)
    end = start + timedelta(days=1)

    fmt = "%Y%m%d%H00"

    params = {
        "securityToken": settings.entsoe_api_key,
        "documentType": "A44",               # Day-Ahead Prices
        "in_Domain": bidding_zone,
        "out_Domain": bidding_zone,
        "periodStart": start.strftime(fmt),
        "periodEnd": end.strftime(fmt),
    }

    url = "https://web-api.tp.entsoe.eu/api"

    try:
        response = requests.get(url, params=params, timeout=30)
    except requests.RequestException as e:
        raise EntsoeClientError(f"Request error: {e}")

    if response.status_code != 200:
        snippet = response.text[:500]
        raise EntsoeClientError(
            f"ENTSO-E API returned status {response.status_code}: {snippet}"
        )

    # Parse XML
    try:
        root = etree.fromstring(response.content)
    except etree.XMLSyntaxError as e:
        raise EntsoeClientError(f"Failed to parse XML: {e}")

    ns = {"ns": root.nsmap.get(None)}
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

            # ENTSO-E uses ISO timestamps, often with Z → UTC
            start_dt = datetime.fromisoformat(
                start_el.text.replace("Z", "+00:00")
            )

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
                price_el = point.find("ns:price.amount", namespaces=ns)
                pos_el = point.find("ns:position", namespaces=ns)
                if price_el is None or price_el.text is None or pos_el is None or pos_el.text is None:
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

    return timestamps, prices


def get_day_ahead_prices(bidding_zone: str, date_str: str) -> list[float]:
    """
    Backwards-compatible wrapper returning only prices.
    """
    _, prices = get_day_ahead_series(bidding_zone, date_str)
    return prices
