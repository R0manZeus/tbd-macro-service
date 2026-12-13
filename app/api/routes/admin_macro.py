"""Macro-specific administrative operations; no monolithic admin router."""

from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.macro_request import MacroManualUpdate
from app.core.auth import Principal, require_admin
from app.core.config import get_settings
from app.core.database import get_session
from app.models.macro_score import MacroScore
from app.services.macro_data_service import persist_macro_record
from app.services.macro_service import calculate_macro_score

router = APIRouter(prefix="/admin", tags=["Macro administration"])


@router.post("/update-macro-manual")
async def update_macro_manual(
    payload: MacroManualUpdate,
    principal: Principal = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    settings = get_settings()
    result = await session.execute(
        select(MacroScore)
        .where(MacroScore.currency == payload.currency, MacroScore.source_date <= payload.source_date)
        .order_by(MacroScore.source_date.desc())
        .limit(1)
    )
    previous = result.scalar_one_or_none()
    supplied = payload.model_dump()
    fields = ("cpi", "core_cpi", "cad_cpi_trim", "cad_cpi_median", "cad_cpi_common", "gdp_growth", "unemployment")
    raw = {
        name: supplied[name]
        if supplied[name] is not None
        else (float(getattr(previous, name)) if previous and getattr(previous, name) is not None else None)
        for name in fields
    }
    if payload.currency == "CAD":
        raw["core_cpi"] = None
    else:
        raw["cad_cpi_trim"] = raw["cad_cpi_median"] = raw["cad_cpi_common"] = None
    scores = calculate_macro_score(
        payload.currency,
        raw["cpi"],
        raw["core_cpi"],
        raw["gdp_growth"],
        raw["unemployment"],
        raw["cad_cpi_trim"],
        raw["cad_cpi_median"],
        raw["cad_cpi_common"],
    )
    record = {
        "currency": payload.currency,
        "source_date": payload.source_date,
        **raw,
        "real_yield_10y": float(previous.real_yield_10y) if previous and previous.real_yield_10y is not None else None,
        "observation_metadata": {**(previous.observation_metadata if previous else {}), "entry_method": "manual"},
        **scores,
    }
    try:
        async with session.begin_nested():
            row, changed = await persist_macro_record(session, record, settings, correlation_id=str(uuid4()))
        await session.commit()
    except Exception as exc:
        await session.rollback()
        raise HTTPException(500, "Unable to save macro record") from exc
    return {
        "success": True,
        "currency": row.currency,
        "source_date": row.source_date,
        "changed": changed,
        "scores": scores,
    }
