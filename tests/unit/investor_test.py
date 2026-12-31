from unittest.mock import MagicMock

import httpx
import pytest
from cumplo_common.models import User

from cumplo_spotter.integrations.cumplo import CumploFundingRequestSource
from cumplo_spotter.integrations.investor import InvestorHeldFinder
from tests.unit.filter_test import build_user

URL = "https://investor.test"


def ask(source: CumploFundingRequestSource, handler: object, user: User | None = None) -> set[int]:
    client = httpx.Client(base_url=URL, transport=httpx.MockTransport(handler))  # pyright: ignore[reportArgumentType]
    finder = InvestorHeldFinder(client, lambda audience: f"token for {audience}")
    return finder.find(user or build_user({}), source.get_available())


def test_question(source: CumploFundingRequestSource) -> None:
    """Should identify itself and the user, and send every opportunity."""
    user, seen = build_user({}), []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"held": [1001, 1002]})

    assert ask(source, answer, user) == {1001, 1002}
    [request] = seen
    assert request.url == f"{URL}/opportunities/held"
    assert request.headers["Authorization"] == f"Bearer token for {URL}"
    assert request.headers["X-API-KEY"] == user.api_key
    assert request.content.count(b'"due_date"') == 17


@pytest.mark.parametrize(
    "answer",
    [
        httpx.ReadTimeout("Slow"),
        httpx.ConnectError("Down"),
        *(httpx.Response(x) for x in (302, 401, 403, 404, 500, 503)),
        httpx.Response(200, text="<html>"),
        httpx.Response(200, json=[]),
        httpx.Response(200, json={"held": None}),
    ],
)
def test_without_an_answer(
    source: CumploFundingRequestSource, answer: httpx.Response | Exception, caplog: pytest.LogCaptureFixture
) -> None:
    """Should hold nothing, so that everything is alerted, and not write the key."""
    user = build_user({}).model_copy(update={"api_key": "a-secret-key"})
    assert ask(source, MagicMock(side_effect=[answer]), user) == set()
    assert "everything is alerted" in caplog.text
    assert "a-secret-key" not in caplog.text


def test_without_identity(source: CumploFundingRequestSource) -> None:
    """Should hold nothing when it can't prove who it is."""
    finder = InvestorHeldFinder(httpx.Client(base_url=URL), MagicMock(side_effect=RuntimeError))
    assert finder.find(build_user({}), source.get_available()) == set()
