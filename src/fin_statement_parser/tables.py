from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, ForeignKey, Numeric
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Receipt(Base):
    __tablename__ = "receipts"
    id: Mapped[str] = mapped_column(primary_key=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)


class Observation(Base):
    __tablename__ = "observations"
    run_id: Mapped[str] = mapped_column(ForeignKey("receipts.id"), primary_key=True)
    ordinal: Mapped[int] = mapped_column(primary_key=True)
    entity: Mapped[str] = mapped_column(index=True)
    period: Mapped[date]
    filed: Mapped[date] = mapped_column(index=True)
    line: Mapped[str]
    amount: Mapped[Decimal] = mapped_column(Numeric(60, 16))
    source: Mapped[str]
