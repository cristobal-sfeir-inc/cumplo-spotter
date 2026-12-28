"""Schemas for the opportunities, as answered by Cumplo."""

from decimal import Decimal

from cumplo_common.models import Currency, DurationUnit
from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator

from .borrower import Borrower
from .debtor import Debtor
from .errors import describe_errors


class Term(BaseModel):
    """Time until the credit is repaid."""

    unit: DurationUnit = Field(...)
    value: int = Field(...)


class Product(BaseModel):
    """Kind of credit."""

    code: str = Field(...)
    label: str | None = Field(None)


class OpportunitySummary(BaseModel):
    """
    Opportunity as shown in Cumplo's list.

    It holds everything that changes while the opportunity is open.

    """

    id: int = Field(..., alias="operationId")
    amount: Decimal = Field(...)
    remaining_amount: Decimal = Field(..., alias="remainingAmount")
    funded_percent: Decimal = Field(..., alias="fundedPercent")
    annual_rate: Decimal = Field(..., alias="annualRate")
    investors: int = Field(..., alias="investorCount")
    currency: Currency = Field(..., alias="currencyCode")
    product: Product = Field(...)
    term: Term = Field(...)

    @property
    def is_open(self) -> bool:
        """Whether there is still something to invest in."""
        return round(self.remaining_amount) > 0


class OpportunityList(BaseModel):
    """
    Cumplo's list of opportunities.

    An invalid item is set apart, so it doesn't discard the rest.

    """

    opportunities: list[OpportunitySummary] = Field(...)
    invalid: dict[int | None, str] = Field(...)

    @model_validator(mode="before")
    @classmethod
    def _validate_items(cls, value: dict) -> dict:
        """Validate each item on its own."""
        opportunities, invalid = [], {}
        for item in [*value["active"], *(value.get("legacy") or [])]:
            try:
                opportunities.append(OpportunitySummary.model_validate(item))
            except ValidationError as error:
                id_ = item.get("operationId") if isinstance(item, dict) else None
                invalid[id_ if isinstance(id_, int) else None] = describe_errors(error)
        return {"opportunities": opportunities, "invalid": invalid}


class OpportunityDetail(BaseModel):
    """
    Detail of an opportunity.

    It doesn't change while the opportunity is open.

    """

    irr: Decimal = Field(..., alias="tir")
    due_date: str = Field(..., alias="fecha_vencimiento")
    borrower: Borrower = Field(..., alias="solicitante")
    debtors: list[Debtor] = Field(default_factory=list, alias="pagadores")
    borrower_description: str = Field("", alias="vitrina_descripcion_empresa_solicitante")
    debtor_description: str = Field("", alias="vitrina_descripcion_empresa_deudora")

    @field_validator("debtors", mode="before")
    @classmethod
    def _format_debtors(cls, value: list | None) -> list:
        """Cumplo answers null when there are no debtors."""
        return value or []

    @field_validator("borrower_description", "debtor_description", mode="before")
    @classmethod
    def _format_description(cls, value: str | None) -> str:
        """Cumplo may answer null when there is no description."""
        return value or ""
