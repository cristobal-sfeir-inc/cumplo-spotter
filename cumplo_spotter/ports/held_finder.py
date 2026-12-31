"""Port that knows which funding requests are ordered automatically."""

from typing import Protocol

from cumplo_common.models import FundingRequest, User


class HeldFinder(Protocol):
    """Whoever invests automatically."""

    def find(self, user: User, funding_requests: list[FundingRequest]) -> set[int]:
        """
        Get the IDs of the funding requests that the user doesn't need to hear about.

        It never fails: when it isn't known, there's none, because a repeated message is better than a missing one.

        """
        ...
