"""Business logic for ranking and filtering funding requests."""

from collections.abc import Iterable
from logging import getLogger

from cumplo_common.models import FilterConfiguration, FundingRequest, User

from cumplo_spotter.models.filter import (
    CreditTypeFilter,
    DicomFilter,
    Filter,
    MaximumDurationFilter,
    MinimumAmountFilter,
    MinimumDurationFilter,
    MinimumInvestmentFilter,
    MinimumIRRFilter,
    MinimumMonthlyProfitFilter,
    PortfolioFilter,
)

logger = getLogger(__name__)

FILTERS: tuple[type[Filter], ...] = (
    MinimumAmountFilter,
    CreditTypeFilter,
    MinimumInvestmentFilter,
    MinimumIRRFilter,
    MinimumMonthlyProfitFilter,
    DicomFilter,
    MinimumDurationFilter,
    MaximumDurationFilter,
    PortfolioFilter,
)


def rank(funding_requests: Iterable[FundingRequest]) -> list[FundingRequest]:
    """Sort funding requests by monthly profit rate, best first."""
    return sorted(funding_requests, key=lambda x: x.monthly_profit_rate, reverse=True)


def select_promising(funding_requests: Iterable[FundingRequest], user: User) -> list[FundingRequest]:
    """
    Select the funding requests that match any of the user's filters, best first.

    Args:
        funding_requests (Iterable[FundingRequest]): Funding requests to choose from
        user (User): User whose filters are applied. Without filters, everything is promising

    Returns:
        list[FundingRequest]: Promising funding requests, without repetitions

    """
    candidates = list(funding_requests)
    if not user.filters:
        return rank(candidates)

    promising = {
        funding_request.id: funding_request
        for configuration in user.filters.values()
        for funding_request in _apply(configuration, candidates)
    }
    return rank(promising.values())


def _apply(configuration: FilterConfiguration, funding_requests: list[FundingRequest]) -> list[FundingRequest]:
    """Keep the funding requests that pass every condition of a filter."""
    filters = [filter_(configuration) for filter_ in FILTERS]
    selected = [x for x in funding_requests if all(filter_.apply(x) for filter_ in filters)]
    logger.info(f"Filter {configuration.name} selected {len(selected)} of {len(funding_requests)} funding requests")
    return selected
