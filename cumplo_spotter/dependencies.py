"""
Dependencies injected into the routers.

This is where the ports get their adapters.

"""

from functools import lru_cache
from typing import Annotated

import httpx
from fastapi import Depends

from cumplo_spotter.integrations.cumplo import CumploClient, CumploFundingRequestSource
from cumplo_spotter.integrations.cumplo.client import TIMEOUT, identify
from cumplo_spotter.integrations.investor import TIMEOUT as INVESTOR_TIMEOUT
from cumplo_spotter.integrations.investor import InvestorHeldFinder, NothingHeld
from cumplo_spotter.ports import FundingRequestSource, HeldFinder
from cumplo_spotter.utils.constants import CUMPLO_API_URL, CUMPLO_CLIENT_KEY, CUMPLO_CLIENT_NAME, INVESTOR_URL


@lru_cache(maxsize=1)
def get_source() -> FundingRequestSource:
    """
    Get the source of funding requests.

    It's shared because it holds the connections and the cache.

    """
    headers = identify(CUMPLO_CLIENT_NAME, CUMPLO_CLIENT_KEY)
    return CumploFundingRequestSource(
        CumploClient(httpx.Client(base_url=CUMPLO_API_URL, headers=headers, timeout=TIMEOUT))
    )


@lru_cache(maxsize=1)
def get_held_finder() -> HeldFinder:
    """Get who knows what is ordered automatically."""
    if not INVESTOR_URL:
        return NothingHeld()
    return InvestorHeldFinder(httpx.Client(base_url=INVESTOR_URL, timeout=INVESTOR_TIMEOUT))


Source = Annotated[FundingRequestSource, Depends(get_source)]
Held = Annotated[HeldFinder, Depends(get_held_finder)]
