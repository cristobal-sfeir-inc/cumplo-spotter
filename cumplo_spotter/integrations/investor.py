"""Asks cumplo-investor what it orders automatically."""

from collections.abc import Callable
from functools import partial
from logging import getLogger

import httpx
from cumplo_common.models import FundingRequest, User
from google.auth.transport.requests import Request
from google.oauth2.id_token import fetch_id_token

logger = getLogger(__name__)

TIMEOUT = 3  # NOTE: In seconds. The alerts wait for the answer


def get_identity(audience: str) -> str:
    """Get what proves to another service that this is who calls."""
    return str(fetch_id_token(partial(Request(), timeout=TIMEOUT), audience))


class InvestorHeldFinder:
    """Finds what is ordered automatically, unless investor doesn't answer in time."""

    def __init__(self, client: httpx.Client, identify: Callable[[str], str] = get_identity) -> None:
        self._client = client
        self._identify = identify

    def find(self, user: User, funding_requests: list[FundingRequest]) -> set[int]:
        """
        Get the IDs of the funding requests that the user doesn't need to hear about.

        It never fails: when it isn't known, there's none, because a repeated message is better than a missing one.

        """
        try:
            token = self._identify(str(self._client.base_url).rstrip("/"))
            headers = {"Authorization": f"Bearer {token}", "X-API-KEY": user.api_key}
            content = [x.json() for x in funding_requests]
            answer = self._client.post("/opportunities/held", json=content, headers=headers).raise_for_status()
            return {int(x) for x in answer.json()["held"]}
        except Exception as error:
            # NOTE: Without its details, which may include the key
            logger.warning(f"Investor didn't say what it holds, so everything is alerted: {type(error).__name__}")
            return set()


class NothingHeld:
    """Used when nobody invests automatically."""

    def find(self, user: User, funding_requests: list[FundingRequest]) -> set[int]:  # noqa: ARG002, PLR6301
        """Get nothing."""
        return set()
