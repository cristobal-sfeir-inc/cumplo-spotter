"""Business logic for ranking and filtering funding requests."""

from collections.abc import Iterable
from logging import getLogger

from cumplo_common.filters import matches
from cumplo_common.models import FilterConfiguration, FundingRequest, User

logger = getLogger(__name__)


def rank(funding_requests: Iterable[FundingRequest]) -> list[FundingRequest]:
    """Sort funding requests by net return, best first and those that don't have one last."""
    # NOTE: By the yearly return, because the monthly one is rounded and would tie more often
    return sorted(funding_requests, key=lambda x: (x.net_annual_return is None, -(x.net_annual_return or 0)))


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
    selected = [x for x in funding_requests if matches(configuration, x)]
    logger.info(f"Filter {configuration.name} selected {len(selected)} of {len(funding_requests)} funding requests")
    return selected
