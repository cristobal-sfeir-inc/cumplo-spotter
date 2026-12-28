"""Obtains the open funding requests from Cumplo."""

from collections.abc import MutableMapping
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from decimal import Decimal
from logging import getLogger
from threading import Lock
from typing import NamedTuple, override

from cachetools import TTLCache
from cumplo_common.models import FundingRequest, Listing

from cumplo_spotter.ports import FundingRequestSource, Reading

from .client import CumploClient
from .exceptions import CumploError, CumploResponseError
from .mapper import get_credit_type, to_funding_request
from .schemas import OpportunityDetail, OpportunityList, OpportunitySummary, SimulationResult

logger = getLogger(__name__)

CACHE_SIZE = 1000
CACHE_TTL_SECONDS = 600
MAX_WORKERS = 25


class CacheKey(NamedTuple):
    """
    Identifies the conditions of an opportunity.

    If Cumplo changes them, its details are requested again.

    """

    id: int
    amount: Decimal
    annual_rate: Decimal
    term: int


class Details(NamedTuple):
    """What we need to know about an opportunity besides its summary."""

    detail: OpportunityDetail
    simulation: SimulationResult


type Cache = MutableMapping[CacheKey, Details]


class CumploFundingRequestSource(FundingRequestSource):
    """Source that reads the opportunities published by Cumplo."""

    def __init__(self, client: CumploClient, cache: Cache | None = None) -> None:
        self._client = client
        self._cache = TTLCache(CACHE_SIZE, CACHE_TTL_SECONDS) if cache is None else cache
        self._lock = Lock()

    @override
    def read(self) -> Reading:
        """
        Read the open funding requests. One that can't be read is skipped, so it doesn't hide the rest.

        It fails only when the list, or every opportunity in it, can't be read.

        """
        listed = self._client.get_opportunities()
        summaries = [summary for summary in listed.opportunities if summary.is_open]

        for id_, problem in listed.invalid.items():
            self._report_skipped(f"{id_}: {problem}")

        with ThreadPoolExecutor(MAX_WORKERS) as executor:
            results = list(executor.map(self._read, summaries))

        funding_requests = [result for result in results if isinstance(result, FundingRequest)]
        errors = [result for result in results if isinstance(result, CumploError)]

        if not funding_requests:
            if errors:
                raise errors[0]
            if listed.invalid:
                raise CumploResponseError(f"None of the {len(listed.invalid)} listed opportunities is valid")

        logger.info(f"Read {len(funding_requests)} funding requests, skipped {len(errors) + len(listed.invalid)}")
        return Reading(funding_requests, self._build_listing(listed))

    @staticmethod
    def _build_listing(listed: OpportunityList) -> Listing | None:
        """List every ID, unless there is an item whose ID is unknown."""
        if None in listed.invalid:
            return None

        # NOTE: An invalid item counts as open, because it's still listed
        unread = [id_ for id_ in listed.invalid if id_ is not None]
        return Listing(
            read_at=datetime.now(UTC),
            open=[*unread, *(x.id for x in listed.opportunities if x.is_open)],
            funded=[x.id for x in listed.opportunities if not x.is_open],
        )

    def _read(self, summary: OpportunitySummary) -> FundingRequest | CumploError:
        """Read a funding request, or return the error that prevents it."""
        try:
            get_credit_type(summary)  # NOTE: Fails before spending requests on a product we don't know
            details = self._get_details(summary)
            return to_funding_request(summary, *details)
        except CumploError as error:
            self._report_skipped(f"{summary.id}: {error}")
            return error
        except ValueError as error:
            self._report_skipped(f"{summary.id}: {type(error).__name__}")
            return CumploResponseError(f"Opportunity {summary.id} can't be translated")

    def _get_details(self, summary: OpportunitySummary) -> Details:
        """Get the details of an opportunity, requesting them only when they aren't cached."""
        key = CacheKey(summary.id, summary.amount, summary.annual_rate, summary.term.value)
        with self._lock:
            if cached := self._cache.get(key):
                return cached

        detail = self._client.get_detail(summary.id)
        details = Details(detail, self._client.simulate(summary, detail))
        with self._lock:
            self._cache[key] = details
        return details

    @staticmethod
    def _report_skipped(problem: str) -> None:
        """
        Log an opportunity that was skipped.

        An alert watches this message.

        """
        logger.error(f"Skipped opportunity {problem}")
