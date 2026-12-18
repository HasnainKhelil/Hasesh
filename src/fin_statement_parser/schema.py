from datetime import date
from decimal import ROUND_HALF_UP
from decimal import Decimal as D
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

Standard = Literal["US_GAAP", "IFRS_IAS1", "IFRS_18", "LOCAL_GAAP"]


class Strict(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True, allow_inf_nan=False)


class Money(Strict):
    amount: D
    currency: str = Field(pattern="^[A-Z]{3}$")

    def __add__(self, other: Self) -> Self:
        if self.currency != other.currency:
            raise ValueError("FX conversion required")
        return self.model_copy(update={"amount": self.amount + other.amount})

    def rounded(self, unit: str = "0.01") -> D:
        return self.amount.quantize(D(unit), rounding=ROUND_HALF_UP)


class Fact(Strict):
    entity_id: str = Field(min_length=1)
    line_item_id: str
    label: str
    period_start: date
    period_end: date
    fiscal_label: str
    standard: Standard
    category: str = ""
    value: D
    currency: str = Field(pattern="^[A-Z]{3}$")
    scale: Literal["units", "thousands", "millions", "billions"] = "units"
    filing_type: str = "annual"
    filing_date: date
    version_tag: Literal["as_reported", "restated", "ifrs18_represented"] = "as_reported"
    source_doc_hash: str = Field(pattern="^[a-f0-9]{64}$")
    page_num: int | None = None
    table_index: int | None = None
    row_ref: str
    bbox: tuple[D, D, D, D] | None = None
    confidence: D = Field(ge=0, le=1)

    @model_validator(mode="after")
    def ordered(self) -> Self:
        if not self.period_start <= self.period_end <= self.filing_date:
            raise ValueError("Invalid dates")
        return self


class Suggestion(Strict):
    quote: str = Field(min_length=1)
    line: str
    confidence: D = Field(ge=0, le=1)


class WorkflowRun(Strict):
    entity: str
    standard: Standard = "US_GAAP"
    currency: str = Field(default="USD", pattern="^[A-Z]{3}$")
    fiscal_end: str = "12-31"
    peers: tuple[str, ...] = ()
    step: int = Field(default=1, ge=1, le=5)
    facts: tuple[Fact, ...] = ()
    decisions: tuple[dict[str, str], ...] = ()
    inputs: dict[str, str] = {}
    scenario: str = "Base"
    reviewer: str = ""
    signed_at: str = ""
    config_hash: str = ""
    model_hash: str = ""
    certificate: str = ""
