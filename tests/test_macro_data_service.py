from datetime import date
from types import SimpleNamespace

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models.macro_score import Base, MacroScore, OutboxEvent
from app.services import macro_data_service as service


class FakeSettings:
    macro_data_updated_topic = "macro.data.updated"
    fred_api_key = "test"


@pytest.mark.asyncio
async def test_world_bank_dict_observations_are_unpacked_before_scoring(monkeypatch):
    async def fake_wb(client, country, indicator):
        return {
            "value": {"FP.CPI.TOTL.ZG": 2.4, "NY.GDP.MKTP.KD.ZG": 1.7, "SL.UEM.TOTL.ZS": 5.1}[indicator],
            "date": "2024",
        }

    async def fake_oecd(client, currency):
        return {"value": 2.2, "date": "2025-02"}

    monkeypatch.setattr(service, "fetch_world_bank", fake_wb)
    monkeypatch.setattr(service, "fetch_oecd_core_cpi", fake_oecd)
    record = await service._fetch_non_usd(object(), "GBP", "GBR")
    assert record["cpi"] == 2.4
    assert record["core_cpi"] == 2.2
    assert record["gdp_growth"] == 1.7
    assert record["unemployment"] == 5.1
    assert record["observation_metadata"]["cpi"] == "2024"


@pytest.mark.asyncio
async def test_persist_writes_record_and_outbox_atomically():
    pytest.importorskip("aiosqlite")
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    record = {
        "currency": "USD",
        "source_date": date(2026, 12, 12),
        "cpi": 2.5,
        "core_cpi": 2.7,
        "cad_cpi_trim": None,
        "cad_cpi_median": None,
        "cad_cpi_common": None,
        "gdp_growth": 1.8,
        "unemployment": 4.2,
        "real_yield_10y": 1.2,
        "observation_metadata": {"cpi": "2026-11-01"},
        "inflation_score": 62.5,
        "core_inflation_score": 60.0,
        "inflation_signal": 61.0,
        "inflation_divergence": 0.2,
        "unemployment_score": 50.0,
        "growth_score": 67.0,
        "overall_macro_score": 58.9,
    }
    async with factory() as session:
        async with session.begin():
            row, changed = await service.persist_macro_record(session, record, FakeSettings())
            assert changed is True
    async with factory() as session:
        assert (await session.execute(select(MacroScore))).scalar_one().currency == "USD"
        assert len((await session.execute(select(OutboxEvent))).scalars().all()) == 1
    await engine.dispose()


def test_missing_provider_values_preserve_last_known_observations():
    previous = SimpleNamespace(
        cpi=2.1,
        core_cpi=2.0,
        cad_cpi_trim=None,
        cad_cpi_median=None,
        cad_cpi_common=None,
        gdp_growth=1.4,
        unemployment=5.0,
        real_yield_10y=1.1,
        observation_metadata={"cpi": "2026-10", "gdp_growth": "2025"},
    )
    current = {
        "currency": "EUR",
        "source_date": date(2026, 12, 13),
        "cpi": None,
        "core_cpi": 2.3,
        "cad_cpi_trim": None,
        "cad_cpi_median": None,
        "cad_cpi_common": None,
        "gdp_growth": None,
        "unemployment": 4.9,
        "real_yield_10y": None,
        "observation_metadata": {"core_cpi": "2026-11", "unemployment": "2026-11"},
    }
    merged = service.merge_missing_observations(current, previous)
    assert merged["cpi"] == 2.1
    assert merged["gdp_growth"] == 1.4
    assert merged["observation_metadata"]["cpi"] == "2026-10"
    assert merged["core_cpi"] == 2.3
    assert merged["unemployment"] == 4.9
