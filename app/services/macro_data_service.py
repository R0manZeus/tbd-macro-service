"""Provider ingestion and persistence for macro indicator history.

This module fixes a source-monolith defect: World Bank adapters return
{value, date} observations, but the old updater passed those dictionaries
directly into the scoring function. Values are now explicitly unpacked.
"""

import asyncio
import logging
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import uuid4

import httpx
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.macro_score import MacroScore, OutboxEvent
from app.providers.macro_data_providers import (
    FRED_REAL_YIELD_10Y,
    FRED_USD,
    WB_INDICATORS,
    WORLD_BANK_COUNTRIES,
    fetch_canada_core_inflation,
    fetch_fred_series,
    fetch_oecd_core_cpi,
    fetch_world_bank,
)
from app.services.macro_service import build_macro_driver, calculate_macro_score

logger = logging.getLogger(__name__)


async def _fetch_usd(client: httpx.AsyncClient, settings: Settings) -> dict | None:
    names = ["cpi", "core_cpi", "gdp_growth", "unemployment"]
    observations = await asyncio.gather(
        *(fetch_fred_series(client, settings.fred_api_key, FRED_USD[name]) for name in names),
        fetch_fred_series(client, settings.fred_api_key, FRED_REAL_YIELD_10Y),
    )
    values = dict(zip(names, observations[:4], strict=True))
    real_yield = observations[4]
    usable_dates = [item["date"] for item in observations[:4] if item and item.get("date")]
    if not usable_dates:
        return None
    source_date = date.fromisoformat(max(usable_dates))
    raw = {name: item["value"] if item else None for name, item in values.items()}
    scores = calculate_macro_score("USD", raw["cpi"], raw["core_cpi"], raw["gdp_growth"], raw["unemployment"])
    return {
        "currency": "USD",
        "source_date": source_date,
        **raw,
        "real_yield_10y": real_yield["value"] if real_yield else None,
        "observation_metadata": {name: item["date"] if item else None for name, item in values.items()}
        | {"real_yield_10y": real_yield["date"] if real_yield else None},
        **scores,
    }


async def _fetch_non_usd(client: httpx.AsyncClient, currency: str, country_code: str) -> dict | None:
    # These are the same source adapters present in the monolith. Unlike the
    # old updater, we unpack each observation before scoring or persistence.
    wb_names = ["cpi", "gdp_growth", "unemployment"]
    wb_results = await asyncio.gather(
        *(fetch_world_bank(client, country_code, WB_INDICATORS[name]) for name in wb_names)
    )
    wb = dict(zip(wb_names, wb_results, strict=True))

    if currency == "CAD":
        core = await fetch_canada_core_inflation(client)
        core_cpi = None
        cad_trim = core.get("cad_cpi_trim") if core else None
        cad_median = core.get("cad_cpi_median") if core else None
        cad_common = core.get("cad_cpi_common") if core else None
        core_period = core.get("date") if core else None
    else:
        core = await fetch_oecd_core_cpi(client, currency)
        core_cpi = core.get("value") if core else None
        cad_trim = cad_median = cad_common = None
        core_period = core.get("date") if core else None

    raw = {name: item.get("value") if item else None for name, item in wb.items()}
    if not any(value is not None for value in [*raw.values(), core_cpi, cad_trim, cad_median, cad_common]):
        logger.warning("No usable macro observations returned for %s", currency)
        return None

    scores = calculate_macro_score(
        currency,
        raw["cpi"],
        core_cpi,
        raw["gdp_growth"],
        raw["unemployment"],
        cad_trim,
        cad_median,
        cad_common,
    )
    # source_date remains the ingestion date for non-USD, matching the legacy
    # table's existing contract. Actual provider periods are retained separately.
    return {
        "currency": currency,
        "source_date": date.today(),
        **raw,
        "core_cpi": core_cpi,
        "cad_cpi_trim": cad_trim,
        "cad_cpi_median": cad_median,
        "cad_cpi_common": cad_common,
        "real_yield_10y": None,
        "observation_metadata": {
            **{name: item.get("date") if item else None for name, item in wb.items()},
            "core_cpi": core_period,
        },
        **scores,
    }


async def build_macro_observations(client: httpx.AsyncClient, settings: Settings) -> list[dict]:
    """Fetch all supported currencies concurrently; return only usable records."""
    jobs = [_fetch_usd(client, settings)]
    jobs.extend(_fetch_non_usd(client, currency, country) for currency, country in WORLD_BANK_COUNTRIES.items())
    results = await asyncio.gather(*jobs, return_exceptions=True)
    records = []
    for result in results:
        if isinstance(result, Exception):
            logger.exception("Macro provider task failed", exc_info=result)
        elif result is not None:
            records.append(result)
    return records


def merge_missing_observations(record: dict, previous: MacroScore | None) -> dict:
    """Retain the last known indicator when a provider omits a new observation."""
    if previous is None:
        return record
    merged = dict(record)
    metadata = dict(record.get("observation_metadata") or {})
    previous_metadata = previous.observation_metadata or {}
    for field in (
        "cpi",
        "core_cpi",
        "cad_cpi_trim",
        "cad_cpi_median",
        "cad_cpi_common",
        "gdp_growth",
        "unemployment",
        "real_yield_10y",
    ):
        if merged.get(field) is None and getattr(previous, field) is not None:
            merged[field] = float(getattr(previous, field))
            if field in previous_metadata:
                metadata[field] = previous_metadata[field]
    merged["observation_metadata"] = metadata
    merged.update(
        calculate_macro_score(
            merged["currency"],
            merged.get("cpi"),
            merged.get("core_cpi"),
            merged.get("gdp_growth"),
            merged.get("unemployment"),
            merged.get("cad_cpi_trim"),
            merged.get("cad_cpi_median"),
            merged.get("cad_cpi_common"),
        )
    )
    return merged


def _event_envelope(record: dict, row: MacroScore, correlation_id: str) -> dict:
    occurred_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    updated_at = row.updated_at or datetime.now(UTC)
    return {
        "event_id": str(uuid4()),
        "event_type": "macro.data.updated",
        "schema_version": 1,
        "producer": "tbd-macro-service",
        "occurred_at": occurred_at,
        "correlation_id": correlation_id,
        "causation_id": None,
        "data": {
            "currency": record["currency"],
            "source_date": record["source_date"].isoformat(),
            "record_version": updated_at.isoformat(),
            "overall_macro_score": float(row.overall_macro_score),
            "inflation_signal": float(row.inflation_signal),
            "unemployment_score": float(row.unemployment_score),
            "growth_score": float(row.growth_score),
            "macro_driver": row.macro_driver,
            "real_yield_10y": float(row.real_yield_10y) if row.real_yield_10y is not None else None,
        },
    }


async def persist_macro_record(
    session: AsyncSession,
    record: dict,
    settings: Settings,
    correlation_id: str | None = None,
) -> tuple[MacroScore, bool]:
    """Upsert one currency/date and atomically enqueue its domain event if changed."""
    currency = record["currency"].upper()
    source_date = record["source_date"]
    result = await session.execute(
        select(MacroScore).where(MacroScore.currency == currency, MacroScore.source_date == source_date)
    )
    row = result.scalar_one_or_none()
    previous = row
    if previous is None:
        previous_result = await session.execute(
            select(MacroScore)
            .where(MacroScore.currency == currency, MacroScore.source_date < source_date)
            .order_by(desc(MacroScore.source_date))
            .limit(1)
        )
        previous = previous_result.scalar_one_or_none()
    previous_scores = (
        {
            "inflation_signal": float(previous.inflation_signal),
            "unemployment_score": float(previous.unemployment_score),
            "growth_score": float(previous.growth_score),
        }
        if previous is not None
        else None
    )
    values = {key: value for key, value in record.items() if key not in {"currency", "source_date"}}

    def same_value(current, incoming):
        if current is None or incoming is None:
            return current is incoming
        if isinstance(current, Decimal) or isinstance(incoming, int | float | Decimal):
            try:
                return Decimal(str(current)) == Decimal(str(incoming))
            except Exception:
                return current == incoming
        return current == incoming

    changed = row is None or any(not same_value(getattr(row, key), value) for key, value in values.items())
    if not changed:
        return row, False

    if row is None:
        row = MacroScore(currency=currency, source_date=source_date, **values)
        session.add(row)
    else:
        for key, value in values.items():
            setattr(row, key, value)
        row.updated_at = datetime.now(UTC)

    if previous is not None:
        previous_total = float(previous.overall_macro_score)
        reference_delta = float(record["overall_macro_score"]) - previous_total
    else:
        reference_delta = None
    row.macro_driver = build_macro_driver(previous_scores, record, reference_delta)
    await session.flush()
    envelope = _event_envelope(record, row, correlation_id or str(uuid4()))
    session.add(
        OutboxEvent(
            event_id=envelope["event_id"],
            event_type=envelope["event_type"],
            topic=settings.macro_data_updated_topic,
            payload=envelope,
            status="pending",
            next_attempt_at=datetime.now(UTC),
        )
    )
    return row, True


async def update_macro_scores(
    session_factory,
    client: httpx.AsyncClient,
    settings: Settings,
) -> dict:
    """One-shot ingestion command. Scheduling belongs to a platform CronJob, not API replicas."""
    records = await build_macro_observations(client, settings)
    expected_currencies = {"USD", *WORLD_BANK_COUNTRIES.keys()}
    fetched_currencies = {record["currency"] for record in records}
    saved, unchanged = [], []
    failed = sorted(expected_currencies - fetched_currencies)
    ingestion_correlation_id = str(uuid4())
    for record in records:
        try:
            async with session_factory() as session:
                async with session.begin():
                    previous_result = await session.execute(
                        select(MacroScore)
                        .where(
                            MacroScore.currency == record["currency"], MacroScore.source_date <= record["source_date"]
                        )
                        .order_by(desc(MacroScore.source_date))
                        .limit(1)
                    )
                    previous = previous_result.scalar_one_or_none()
                    record = merge_missing_observations(record, previous)
                    row, changed = await persist_macro_record(
                        session, record, settings, correlation_id=ingestion_correlation_id
                    )
                    (saved if changed else unchanged).append(record["currency"])
        except Exception:
            logger.exception("Failed to persist macro record for %s", record["currency"])
            failed.append(record["currency"])
    return {"fetched": len(records), "saved": saved, "unchanged": unchanged, "failed": sorted(set(failed))}
