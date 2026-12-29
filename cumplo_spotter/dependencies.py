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
from cumplo_spotter.ports import FundingRequestSource
from cumplo_spotter.utils.constants import CUMPLO_API_URL, CUMPLO_CLIENT_KEY, CUMPLO_CLIENT_NAME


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


Source = Annotated[FundingRequestSource, Depends(get_source)]
