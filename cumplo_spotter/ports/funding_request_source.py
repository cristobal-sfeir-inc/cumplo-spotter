"""Port through which the business logic obtains funding requests."""

from typing import Protocol

from cumplo_common.models import FundingRequest


class SourceError(Exception):
    """Raised when the funding requests can't be obtained."""


class FundingRequestSource(Protocol):
    """Origin of the funding requests that are open for investment."""

    def get_available(self) -> list[FundingRequest]:
        """
        Get the funding requests that are open for investment.

        Raises:
            SourceError: When the funding requests can't be obtained

        """
        ...
