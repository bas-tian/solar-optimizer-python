# app/opcom/pyppeteer_client.py
import asyncio
from pyppeteer import launch
from pyppeteer.errors import TimeoutError

OPCOM_INTRADAY_URL = "https://www.opcom.ro/rapoarte-pi-raport-cuplare-pi/en"


async def fetch_opcom_15min_html() -> str:
    """
    Open OPCOM intraday coupling page, accept cookies, switch to 15 min product,
    and return the resulting HTML.
    """
    browser = await launch(
        headless=True,
        args=["--no-sandbox", "--disable-setuid-sandbox"],
    )
    try:
        page = await browser.newPage()
        await page.goto(
            OPCOM_INTRADAY_URL,
            {"waitUntil": "networkidle2", "timeout": 60_000},
        )

        await page.select('select[name="tip"]', '15')

        # Find the <input name="buton" type="submit" value="Refresh" ...> element and print it, but do not click
        refresh_buttons = await page.xpath("//input[@name='buton' and @type='submit' and @value='Refresh']")
        await refresh_buttons[0].click()

        print('clicked button')

        # Wait for network to be idle after refresh
        try:
            print('waiting for network idle')
            await page.waitForNavigation({"waitUntil": "networkidle2", "timeout": 30_000})
        except TimeoutError:
            print("Timeout waiting for network idle after clicking Refresh")
        
        # Find and print the <table> with class "border_table"
        border_tables = await page.xpath("//table[contains(@class, 'border_table')]")
        table_outer_html = await page.evaluate("(el) => el.outerHTML", border_tables[0])

        print('found table')
        
        return table_outer_html

    finally:
        await browser.close()

