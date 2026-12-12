from pydantic import BaseModel, Field, field_validator

MAJOR_CURRENCIES = {"USD", "EUR", "GBP", "JPY", "AUD", "NZD", "CAD", "CHF"}

class MacroCalculationRequest(BaseModel):
    currency: str = Field(..., min_length=3, max_length=3)
    cpi: float | None = None
    core_cpi: float | None = None
    gdp_growth: float | None = None
    unemployment: float | None = None
    cad_cpi_trim: float | None = None
    cad_cpi_median: float | None = None
    cad_cpi_common: float | None = None

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, value: str) -> str:
        value = value.upper()
        if value not in MAJOR_CURRENCIES:
            raise ValueError("Unsupported currency")
        return value
