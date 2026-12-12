from fastapi import FastAPI
from app.schemas import MacroCalculationRequest
from app.scoring import calculate_macro_score

app = FastAPI(
    title="TradedByDesign Macro Economics Service",
    version="0.1.0",
    description="Macro indicator scoring and provider integration boundary.",
)

@app.get("/health/live", tags=["health"])
async def liveness():
    return {"status": "alive", "service": "macro"}

@app.get("/health/ready", tags=["health"])
async def readiness():
    # No database dependency is wired in this first vertical slice.
    return {"status": "ready", "dependencies": {"database": "not_configured"}}

@app.post("/api/v1/macro/calculate", tags=["macro"])
async def calculate(payload: MacroCalculationRequest):
    result = calculate_macro_score(
        payload.currency, payload.cpi, payload.core_cpi,
        payload.gdp_growth, payload.unemployment,
        payload.cad_cpi_trim, payload.cad_cpi_median,
        payload.cad_cpi_common,
    )
    return {"currency": payload.currency, "scores": result}
