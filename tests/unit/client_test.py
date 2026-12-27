from collections.abc import Callable

import httpx
import pytest

from cumplo_spotter.integrations.cumplo import (
    CumploBlockedError,
    CumploError,
    CumploResponseError,
    CumploUnavailableError,
)
from cumplo_spotter.integrations.cumplo.client import MAX_ATTEMPTS
from tests.conftest import FakeCumplo


def answer(status: int, **kwargs: object) -> Callable[[httpx.Request], httpx.Response]:
    return lambda _: httpx.Response(status, **kwargs)  # pyright: ignore[reportArgumentType]


def timeout(request: httpx.Request) -> httpx.Response:
    raise httpx.ReadTimeout("Too slow", request=request)


def refuse(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("Refused", request=request)


class TestErrors:
    @pytest.mark.parametrize(
        ("handler", "error", "attempts"),
        [
            (timeout, CumploUnavailableError, MAX_ATTEMPTS),
            (refuse, CumploUnavailableError, MAX_ATTEMPTS),
            (answer(429), CumploUnavailableError, MAX_ATTEMPTS),
            (answer(500), CumploUnavailableError, MAX_ATTEMPTS),
            (answer(503), CumploUnavailableError, MAX_ATTEMPTS),
            (answer(403), CumploBlockedError, 1),
            (answer(400), CumploResponseError, 1),
            (answer(404), CumploResponseError, 1),
            (answer(302, headers={"location": "/"}), CumploResponseError, 1),
            (answer(200, text="<html>"), CumploResponseError, 1),
            (answer(200, json=[]), CumploResponseError, 1),
            (answer(200, json=None), CumploResponseError, 1),
            (answer(200, json={"country": "CL"}), CumploResponseError, 1),
        ],
    )
    def test_failures(
        self,
        cumplo: FakeCumplo,
        handler: Callable[[httpx.Request], httpx.Response],
        error: type[CumploError],
        attempts: int,
    ) -> None:
        """Should try again only when it may help, and tell the failures apart."""
        cumplo.overrides["/vitrina/"] = handler
        with pytest.raises(error):
            cumplo.client().get_opportunities()
        assert cumplo.count("/vitrina/") == attempts

    def test_recovers_from_a_temporary_failure(self, cumplo: FakeCumplo) -> None:
        """Should succeed when a later attempt works."""
        answers = iter([httpx.Response(503), httpx.Response(200, json=cumplo.vitrina)])
        cumplo.overrides["/vitrina/"] = lambda _: next(answers)
        assert cumplo.client().get_opportunities().opportunities

    def test_validation_errors_hide_the_values(self, cumplo: FakeCumplo) -> None:
        """Should not leak the companies' data into the logs."""
        cumplo.details["1002"]["data"]["attributes"]["tir"] = "Secret SpA"
        with pytest.raises(CumploResponseError) as error:
            cumplo.client().get_detail(1002)
        assert "tir" in str(error.value)
        assert "Secret" not in str(error.value)

    @pytest.mark.parametrize("missing", ["costos", "ganancia_liquida"])
    def test_incomplete_simulation(self, cumplo: FakeCumplo, missing: str) -> None:
        """Should report a simulation without its figures."""
        client = cumplo.client()
        summary = client.get_opportunities().opportunities[0]
        del cumplo.simulations[str(summary.id)]["data"]["attributes"][missing]
        with pytest.raises(CumploResponseError):
            client.simulate(summary, client.get_detail(summary.id))
