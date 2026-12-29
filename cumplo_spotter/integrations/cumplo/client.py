"""
HTTP client for Cumplo's API.

It only knows about requests and responses.

"""

from http import HTTPMethod, HTTPStatus
from logging import getLogger
from typing import Any

import httpx
from cumplo_common.utils.constants import SIMULATION_AMOUNT
from pydantic import BaseModel, ValidationError
from tenacity import Retrying, retry_if_exception_type, stop_after_attempt, wait_random_exponential
from tenacity.wait import wait_base

from .exceptions import CumploBlockedError, CumploResponseError, CumploUnavailableError
from .schemas import OpportunityDetail, OpportunityList, OpportunitySummary, SimulationResult
from .schemas.errors import describe_errors

logger = getLogger(__name__)

COUNTRY = "CL"
MAX_ATTEMPTS = 3
TIMEOUT = httpx.Timeout(10, connect=5)
DEFAULT_WAIT = wait_random_exponential(multiplier=0.5, max=3)


def identify(name: str, key: str) -> dict[str, str]:
    """Build the headers that tell Cumplo who is asking."""
    return {"User-Agent": name} | ({"X-Client-Key": key} if key else {})


class CumploClient:
    """Client for the public endpoints of Cumplo's API."""

    def __init__(self, http: httpx.Client, wait: wait_base = DEFAULT_WAIT) -> None:
        self._http = http
        self._wait = wait

    def get_opportunities(self) -> OpportunityList:
        """Get the opportunities listed by Cumplo."""
        response = self._request(HTTPMethod.GET, f"/vitrina/{COUNTRY}")
        return self._parse(OpportunityList, response)

    def get_detail(self, id_opportunity: int) -> OpportunityDetail:
        """Get the detail of an opportunity."""
        response = self._request(HTTPMethod.GET, f"/investments/opportunity/{id_opportunity}/{COUNTRY}/history")
        return self._parse(OpportunityDetail, self._unwrap(response))

    def simulate(self, summary: OpportunitySummary, detail: OpportunityDetail) -> SimulationResult:
        """Simulate an investment in an opportunity."""
        payload = {
            "data": {
                # NOTE: Cumplo ignores the installments and takes them from the opportunity
                "cuotas": 1,
                "id_operacion": summary.id,
                "monto_simulacion": SIMULATION_AMOUNT,
                "plazo": summary.term.value,
                "tasa_anual": float(summary.annual_rate),
                "fecha_vencimiento": detail.due_date,
            }
        }
        endpoint = f"/simulator/{summary.product.code}/{COUNTRY}/{summary.currency}"
        response = self._request(HTTPMethod.POST, endpoint, payload)
        return self._parse(SimulationResult, self._unwrap(response))

    def _request(self, method: HTTPMethod, endpoint: str, payload: dict | None = None) -> Any:
        """Make a request, trying again when the failure may be temporary."""
        retrying = Retrying(
            retry=retry_if_exception_type(CumploUnavailableError),
            stop=stop_after_attempt(MAX_ATTEMPTS),
            wait=self._wait,
            reraise=True,
        )
        return retrying(self._request_once, method, endpoint, payload)

    def _request_once(self, method: HTTPMethod, endpoint: str, payload: dict | None) -> Any:
        """Make a single request."""
        try:
            response = self._http.request(method, endpoint, json=payload)
        except httpx.TransportError as error:
            raise CumploUnavailableError(f"{method} {endpoint} failed: {type(error).__name__}") from error

        description = f"{method} {endpoint} answered {response.status_code}"
        if response.status_code == HTTPStatus.FORBIDDEN:
            raise CumploBlockedError(description)
        if response.status_code == HTTPStatus.TOO_MANY_REQUESTS or response.is_server_error:
            raise CumploUnavailableError(description)
        if not response.is_success:
            raise CumploResponseError(description)

        try:
            return response.json()
        except ValueError as error:
            raise CumploResponseError(f"{description} without valid JSON") from error

    @staticmethod
    def _unwrap(response: Any) -> Any:
        """Get the attributes from the envelope that wraps details and simulations."""
        try:
            return response["data"]["attributes"]
        except (KeyError, TypeError) as error:
            raise CumploResponseError("The answer has no data.attributes") from error

    @staticmethod
    def _parse[Schema: BaseModel](schema: type[Schema], data: Any) -> Schema:
        """Validate an answer against its schema."""
        try:
            return schema.model_validate(data)
        except ValidationError as error:
            raise CumploResponseError(f"{schema.__name__} is not valid: {describe_errors(error)}") from None
        except (AttributeError, IndexError, KeyError, TypeError) as error:
            raise CumploResponseError(f"{schema.__name__} is not valid: {type(error).__name__} {error}") from error
