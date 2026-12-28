"""Port through which the business logic obtains funding requests."""

from typing import NamedTuple, Protocol

from cumplo_common.models import FundingRequest, Listing


class SourceError(Exception):
    """Raised when the funding requests can't be obtained."""


class Reading(NamedTuple):
    """What was found in the source at a given moment."""

    available: list[FundingRequest]
    listing: Listing | None  # NOTE: Missing when some ID is unknown, so nothing is mistaken as gone


class FundingRequestSource(Protocol):
    """Origin of the funding requests that are open for investment."""

    def read(self) -> Reading:
        """
        Read the funding requests, along with the IDs of everything that is listed.

        Raises:
            SourceError: When the funding requests can't be obtained

        """
        ...

    def get_available(self) -> list[FundingRequest]:
        """Get the funding requests that are open for investment, or fail as `read` does."""
        return self.read().available
