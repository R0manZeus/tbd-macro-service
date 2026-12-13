"""Read API for Macro-owned indicator and score history."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.macro_response import MacroScoreResponse
from app.core.auth import Principal, require_not_free
from app.core.database import get_session
from app.models.macro_score import MacroScore

router = APIRouter(prefix="/currency", tags=["Macro"])
MAJOR_CURRENCIES = {"USD", "EUR", "GBP", "JPY", "AUD", "NZD", "CAD", "CHF"}


@router.get("/macro-scores/{currency}", response_model=MacroScoreResponse)
async def get_macro_score(
    currency: str,
    _: Principal = Depends(require_not_free),
    session: AsyncSession = Depends(get_session),
):
    currency = currency.upper()
    if currency not in MAJOR_CURRENCIES:
        raise HTTPException(400, "Unsupported currency")
    result = await session.execute(
        select(MacroScore).where(MacroScore.currency == currency).order_by(MacroScore.source_date.desc()).limit(1)
    )
    row = result.scalar_one_or_none()
    if row is None:
        raise HTTPException(404, f"No macro score found for {currency}")
    return row


@router.get("/macro-scores/{currency}/history", response_model=list[MacroScoreResponse])
async def get_macro_score_history(
    currency: str,
    limit: int = Query(default=30, ge=1, le=365),
    _: Principal = Depends(require_not_free),
    session: AsyncSession = Depends(get_session),
):
    currency = currency.upper()
    if currency not in MAJOR_CURRENCIES:
        raise HTTPException(400, "Unsupported currency")
    result = await session.execute(
        select(MacroScore).where(MacroScore.currency == currency).order_by(MacroScore.source_date.desc()).limit(limit)
    )
    return list(result.scalars().all())
