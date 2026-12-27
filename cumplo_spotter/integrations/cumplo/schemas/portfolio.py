"""Pydantic models for Cumplo portfolio (historial) data."""

from decimal import Decimal
from typing import Any, ClassVar

from pydantic import BaseModel, Field, model_validator


class PortfolioUnit(BaseModel):
    """A single portfolio metric bucket holding an amount and a count."""

    amount: Decimal = Field(...)
    count: int = Field(...)


class Portfolio(BaseModel):
    """Aggregated portfolio history broken down by loan status category."""

    cured: PortfolioUnit = Field(...)
    active: PortfolioUnit = Field(...)
    overdue: PortfolioUnit = Field(...)
    on_time: PortfolioUnit = Field(...)
    delinquent: PortfolioUnit = Field(...)

    PORTFOLIO_STATUS_MAPPING: ClassVar[dict] = {}

    @model_validator(mode="before")
    @classmethod
    def _format_portfolio_data(cls, value: list[dict] | None) -> Any:
        """Transform portfolio data from list of dicts to structured format."""
        value = value or []  # NOTE: A company without history
        if not isinstance(value, list):
            return value

        portfolio = {
            "cured": {"amount": Decimal(0), "count": 0},
            "active": {"amount": Decimal(0), "count": 0},
            "overdue": {"amount": Decimal(0), "count": 0},
            "on_time": {"amount": Decimal(0), "count": 0},
            "delinquent": {"amount": Decimal(0), "count": 0},
        }

        for item in value:
            if not (mapping := cls.PORTFOLIO_STATUS_MAPPING.get(item.get("tipo"))):
                continue

            if (status := mapping.get("status")) not in portfolio:
                continue

            if (value_type := mapping.get("type")) not in portfolio[status]:
                continue

            portfolio[status][value_type] = item.get("cantidad", 0)

        return portfolio
