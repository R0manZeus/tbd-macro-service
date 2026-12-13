"""Service-owned macro score history and transactional event outbox."""

from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import JSON, Date, DateTime, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class MacroScore(Base):
    __tablename__ = "macro_scores"
    __table_args__ = (UniqueConstraint("currency", "source_date", name="uq_macro_currency_source_date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, index=True)
    source_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    cpi: Mapped[Decimal | None] = mapped_column(Numeric(18, 8))
    core_cpi: Mapped[Decimal | None] = mapped_column(Numeric(18, 8))
    cad_cpi_trim: Mapped[Decimal | None] = mapped_column(Numeric(18, 8))
    cad_cpi_median: Mapped[Decimal | None] = mapped_column(Numeric(18, 8))
    cad_cpi_common: Mapped[Decimal | None] = mapped_column(Numeric(18, 8))
    gdp_growth: Mapped[Decimal | None] = mapped_column(Numeric(18, 8))
    unemployment: Mapped[Decimal | None] = mapped_column(Numeric(18, 8))
    inflation_score: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    core_inflation_score: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    inflation_signal: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    inflation_divergence: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    unemployment_score: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    growth_score: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    overall_macro_score: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    macro_driver: Mapped[str] = mapped_column(String(240), nullable=False, default="macro conditions change")
    real_yield_10y: Mapped[Decimal | None] = mapped_column(Numeric(18, 8))
    observation_metadata: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC), onupdate=lambda: datetime.now(UTC)
    )


class OutboxEvent(Base):
    __tablename__ = "outbox_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(String(36), nullable=False, unique=True, default=lambda: str(uuid4()))
    event_type: Mapped[str] = mapped_column(String(160), nullable=False)
    topic: Mapped[str] = mapped_column(String(160), nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", index=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
