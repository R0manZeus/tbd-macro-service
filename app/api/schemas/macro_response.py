"""Explicit response contract for Macro API endpoints."""

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class MacroScoreResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    currency: str
    source_date: date
    cpi: Decimal | None = None
    core_cpi: Decimal | None = None
    cad_cpi_trim: Decimal | None = None
    cad_cpi_median: Decimal | None = None
    cad_cpi_common: Decimal | None = None
    gdp_growth: Decimal | None = None
    unemployment: Decimal | None = None
    inflation_score: Decimal
    core_inflation_score: Decimal
    inflation_signal: Decimal
    inflation_divergence: Decimal | None = None
    unemployment_score: Decimal
    growth_score: Decimal
    overall_macro_score: Decimal
    macro_driver: str
    real_yield_10y: Decimal | None = None
    observation_metadata: dict
    created_at: datetime
    updated_at: datetime
