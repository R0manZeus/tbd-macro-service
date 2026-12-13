"""HTTP adapters for the existing FRED, World Bank, OECD and BoC sources."""

import csv
import logging
from io import StringIO

import httpx

logger = logging.getLogger(__name__)

WORLD_BANK_COUNTRIES = {
    "EUR": "EMU",
    "GBP": "GBR",
    "JPY": "JPN",
    "AUD": "AUS",
    "NZD": "NZL",
    "CAD": "CAN",
    "CHF": "CHE",
}
WB_INDICATORS = {"cpi": "FP.CPI.TOTL.ZG", "gdp_growth": "NY.GDP.MKTP.KD.ZG", "unemployment": "SL.UEM.TOTL.ZS"}
FRED_USD = {"cpi": "CPIAUCSL", "core_cpi": "CPILFESL", "gdp_growth": "A191RL1Q225SBEA", "unemployment": "UNRATE"}
FRED_REAL_YIELD_10Y = "DFII10"
OECD_CORE_CPI = {"EUR": "EA20", "GBP": "GBR", "JPY": "JPN", "AUD": "AUS", "NZD": "NZL", "CHF": "CHE"}
OECD_CORE_FREQUENCY = {"EUR": "M", "GBP": "M", "JPY": "M", "AUD": "Q", "NZD": "Q", "CHF": "M"}
BOC_CORE_SERIES = {"cad_cpi_trim": "V108785715", "cad_cpi_median": "V108785714", "cad_cpi_common": "V108785713"}


async def fetch_world_bank(client: httpx.AsyncClient, country_code: str, indicator: str) -> dict | None:
    url = f"https://api.worldbank.org/v2/country/{country_code}/indicator/{indicator}"
    try:
        response = await client.get(url, params={"format": "json", "mrv": 5, "per_page": 5})
        response.raise_for_status()
        data = response.json()
        if isinstance(data, list) and len(data) >= 2 and data[1]:
            for observation in data[1]:
                value, period = observation.get("value"), observation.get("date")
                if value is not None and period:
                    return {"value": float(value), "date": str(period)}
    except (httpx.HTTPError, ValueError, TypeError):
        logger.exception("World Bank fetch failed: %s/%s", country_code, indicator)
    return None


async def fetch_fred_series(client: httpx.AsyncClient, api_key: str, series_id: str) -> dict | None:
    if not api_key:
        logger.warning("FRED_API_KEY is not configured; skipping series %s", series_id)
        return None
    try:
        response = await client.get(
            "https://api.stlouisfed.org/fred/series/observations",
            params={"series_id": series_id, "api_key": api_key, "file_type": "json", "sort_order": "desc", "limit": 5},
        )
        response.raise_for_status()
        for observation in response.json().get("observations", []):
            value, period = observation.get("value"), observation.get("date")
            if value not in (None, ".") and period:
                return {"value": float(value), "date": str(period)}
    except (httpx.HTTPError, ValueError, TypeError):
        logger.exception("FRED fetch failed for %s", series_id)
    return None


async def fetch_oecd_core_cpi(client: httpx.AsyncClient, currency: str) -> dict | None:
    currency = currency.upper()
    area, frequency = OECD_CORE_CPI.get(currency), OECD_CORE_FREQUENCY.get(currency)
    if not area or not frequency:
        return None
    url = (
        "https://sdmx.oecd.org/public/rest/data/OECD.SDD.TPS,DSD_PRICES@DF_PRICES_N_TXCP01_NRG,1.0/"
        f"{area}.{frequency}......"
    )
    try:
        response = await client.get(
            url,
            params={"startPeriod": "2024-01", "dimensionAtObservation": "AllDimensions", "format": "csvfilewithlabels"},
        )
        response.raise_for_status()
        observations = []
        for row in csv.DictReader(StringIO(response.text)):
            value, period = row.get("OBS_VALUE"), row.get("TIME_PERIOD")
            if value and value not in {".", "..", "..."} and period:
                try:
                    observations.append({"value": float(value), "date": str(period)})
                except ValueError:
                    continue
        return max(observations, key=lambda item: item["date"]) if observations else None
    except (httpx.HTTPError, ValueError, TypeError):
        logger.exception("OECD core CPI fetch failed for %s", currency)
    return None


async def fetch_canada_core_inflation(client: httpx.AsyncClient) -> dict | None:
    names = ",".join(BOC_CORE_SERIES.values())
    try:
        response = await client.get(
            f"https://www.bankofcanada.ca/valet/observations/{names}/json", params={"recent": 3}
        )
        response.raise_for_status()
        observations = response.json().get("observations", [])
        if not observations:
            return None
        latest = observations[-1]
        result = {"date": latest.get("d"), **{field: None for field in BOC_CORE_SERIES}}
        for field, code in BOC_CORE_SERIES.items():
            raw = latest.get(code)
            if isinstance(raw, dict) and raw.get("v") is not None:
                result[field] = float(raw["v"])
        return result
    except (httpx.HTTPError, ValueError, TypeError):
        logger.exception("Bank of Canada core CPI fetch failed")
    return None
