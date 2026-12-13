"""Request contracts for Macro API operations."""

from datetime import date

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SUPPORTED_CURRENCIES = {"USD", "EUR", "GBP", "JPY", "AUD", "NZD", "CAD", "CHF"}


class MacroManualUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    currency: str = Field(min_length=3, max_length=3)
    source_date: date = Field(default_factory=date.today)
    cpi: float | None = None
    core_cpi: float | None = None
    cad_cpi_trim: float | None = None
    cad_cpi_median: float | None = None
    cad_cpi_common: float | None = None
    gdp_growth: float | None = None
    unemployment: float | None = None

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, value: str) -> str:
        value = value.upper()
        if value not in SUPPORTED_CURRENCIES:
            raise ValueError("Unsupported currency")
        return value

    @model_validator(mode="after")
    def validate_currency_specific_fields(self):
        cad_fields = (self.cad_cpi_trim, self.cad_cpi_median, self.cad_cpi_common)
        if self.currency == "CAD" and self.core_cpi is not None:
            raise ValueError("CAD core inflation must use CPI-trim/median/common fields")
        if self.currency != "CAD" and any(value is not None for value in cad_fields):
            raise ValueError("CAD-specific CPI fields are only valid for CAD")
        indicators = (self.cpi, self.core_cpi, *cad_fields, self.gdp_growth, self.unemployment)
        if all(value is None for value in indicators):
            raise ValueError("At least one macro indicator must be supplied")
        return self
