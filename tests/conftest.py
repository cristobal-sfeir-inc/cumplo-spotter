import json
import os
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

# NOTE: Must be set before the application is imported
os.environ.setdefault("IS_TESTING", "1")
os.environ.setdefault("CUMPLO_BASE_URL", "https://example.com/simulador")

import httpx
import pytest
from cumplo_common.models import FundingRequest
from tenacity import wait_none

from cumplo_spotter.integrations.cumplo import CumploClient, CumploFundingRequestSource

FIXTURE = Path(__file__).parent / "fixtures" / "cumplo.json"
ORDINARY_ID = 1002

type Handler = Callable[[httpx.Request], httpx.Response]


class FakeCumplo:
    """Cumplo's API, answering real responses with the companies' data replaced."""

    def __init__(self) -> None:
        data = json.loads(FIXTURE.read_text())
        self.vitrina: dict[str, Any] = data["vitrina"]
        self.details: dict[str, Any] = data["details"]
        self.simulations: dict[str, Any] = data["simulations"]
        self.requests: list[str] = []
        self.overrides: dict[str, Handler] = {}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        """Answer a request like Cumplo does."""
        path = request.url.path
        self.requests.append(path)
        for fragment, handler in self.overrides.items():
            if fragment in path:
                return handler(request)

        if path.endswith("/vitrina/CL"):
            return httpx.Response(200, json=self.vitrina)
        if match := re.search(r"/opportunity/(\d+)/CL/history$", path):
            return httpx.Response(200, json=self.details[match[1]])
        id_ = str(json.loads(request.content)["data"]["id_operacion"])
        return httpx.Response(200, json=self.simulations[id_])

    def count(self, fragment: str) -> int:
        """Count the requests to a path."""
        return sum(fragment in path for path in self.requests)

    def client(self) -> CumploClient:
        """Get a client connected to this API."""
        http = httpx.Client(base_url="https://cumplo.test/inversionistas", transport=httpx.MockTransport(self))
        return CumploClient(http, wait=wait_none())


@pytest.fixture
def cumplo() -> FakeCumplo:
    """Provide a fake Cumplo."""
    return FakeCumplo()


@pytest.fixture
def source(cumplo: FakeCumplo) -> CumploFundingRequestSource:
    """Provide a source connected to the fake Cumplo."""
    return CumploFundingRequestSource(cumplo.client())


@pytest.fixture
def funding_request(source: CumploFundingRequestSource) -> FundingRequest:
    """Provide a funding request with an ordinary borrower and no debtors."""
    return next(x for x in source.get_available() if x.id == ORDINARY_ID)
