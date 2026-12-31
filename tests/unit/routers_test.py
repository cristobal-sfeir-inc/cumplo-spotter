import json
from base64 import b64encode
from collections.abc import Generator
from unittest.mock import MagicMock

import httpx
import pytest
from cumplo_common.database import firestore
from cumplo_common.integrations.cloud_pubsub import CloudPubSub
from cumplo_common.models import User
from fastapi.testclient import TestClient

from cumplo_spotter.dependencies import get_held_finder, get_source
from cumplo_spotter.integrations.cumplo import CumploFundingRequestSource
from cumplo_spotter.main import app
from tests.conftest import FakeCumplo
from tests.unit.filter_test import build_user

HEADERS = {"X-API-KEY": "key"}


@pytest.fixture
def user() -> User:
    return build_user({"minimum_amount": 50_000_000}).model_copy(update={"is_admin": True})


@pytest.fixture
def publish(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    mock = MagicMock()
    monkeypatch.setattr(CloudPubSub, "publish", mock)
    return mock


@pytest.fixture
def api(
    source: CumploFundingRequestSource, user: User, publish: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> Generator[TestClient]:
    users = MagicMock()
    users.get.return_value = user
    monkeypatch.setitem(firestore.client.__dict__, "users", users)
    app.dependency_overrides[get_source] = lambda: source
    yield TestClient(app)
    app.dependency_overrides.clear()


def push(content: object) -> dict:
    """Wrap a content the way Pub/Sub does."""
    data = b64encode(json.dumps(content).encode()).decode()
    return {"message": {"data": data, "messageId": "1", "attributes": {"id_user": "x"}}, "subscription": "x"}


class TestFetch:
    def test_publishes_everything_in_one_message(self, api: TestClient, publish: MagicMock) -> None:
        """Should emit a single event with every funding request, and then the listing."""
        assert api.post("/funding-requests/fetch", json=push({})).status_code == 204
        available, listed = publish.call_args_list
        assert available.kwargs["topic"] == "funding_request.available"
        assert len(available.kwargs["content"]) == 17
        assert listed.kwargs["topic"] == "funding_request.listed"
        assert sorted(listed.kwargs["content"]["open"]) == list(range(1001, 1018))

    def test_nothing_available(self, api: TestClient, publish: MagicMock, cumplo: FakeCumplo) -> None:
        """Should emit only an empty listing, so the history knows that everything is gone."""
        cumplo.vitrina["active"] = []
        assert api.post("/funding-requests/fetch", json=push({})).status_code == 204
        publish.assert_called_once()
        content = publish.call_args.kwargs["content"]
        assert (content["open"], content["funded"]) == ([], [])

    def test_no_listing_with_an_unknown_id(self, api: TestClient, publish: MagicMock, cumplo: FakeCumplo) -> None:
        """Should still offer the rest, but not claim to know everything that is listed."""
        cumplo.vitrina["active"][0] = None
        assert api.post("/funding-requests/fetch", json=push({})).status_code == 204
        publish.assert_called_once()
        assert publish.call_args.kwargs["topic"] == "funding_request.available"

    @pytest.mark.parametrize("status", [403, 500])
    def test_cumplo_fails(
        self, api: TestClient, publish: MagicMock, cumplo: FakeCumplo, status: int, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Should fail visibly and publish nothing."""
        cumplo.overrides["/vitrina/"] = lambda _: httpx.Response(status)
        assert api.post("/funding-requests/fetch", json=push({})).status_code == 502
        publish.assert_not_called()
        assert "Source failed with" in caplog.text

    def test_requires_admin(self, api: TestClient, user: User) -> None:
        """Should reject other users."""
        user.is_admin = False
        assert api.post("/funding-requests/fetch", headers=HEADERS).status_code in {401, 403}


class TestFilter:
    def test_publishes_one_message_per_match(self, api: TestClient, publish: MagicMock) -> None:
        """Should survive the trip through Pub/Sub and emit each match on its own."""
        available = api.get("/funding-requests", headers=HEADERS).json()
        expected = {x["id"] for x in available if x["amount"] >= 50_000_000 and not _has_dicom(x)}
        assert api.post("/funding-requests/filter", json=push(available)).status_code == 204
        assert {call.args[0]["id"] for call in publish.call_args_list} == expected
        assert expected

    def test_leaves_out_what_is_ordered(self, api: TestClient, publish: MagicMock) -> None:
        """Should ask about everything, and not alert about what is ordered automatically."""
        finder = MagicMock()
        app.dependency_overrides[get_held_finder] = lambda: finder
        available = api.get("/funding-requests", headers=HEADERS).json()
        promising = [x["id"] for x in api.get("/funding-requests/promising", headers=HEADERS).json()]
        finder.find.return_value = {promising[0], 5}
        api.post("/funding-requests/filter", json=push(available))
        assert [call.args[0]["id"] for call in publish.call_args_list] == promising[1:]
        assert len(finder.find.call_args.args[1]) == len(available)

    def test_same_result_as_the_public_route(self, api: TestClient, publish: MagicMock) -> None:
        """Should alert exactly what the user sees as promising."""
        promising = api.get("/funding-requests/promising", headers=HEADERS).json()
        api.post("/funding-requests/filter", json=push(api.get("/funding-requests", headers=HEADERS).json()))
        assert [call.args[0]["id"] for call in publish.call_args_list] == [x["id"] for x in promising]


class TestPublic:
    def test_get_one(self, api: TestClient) -> None:
        """Should find a funding request by its ID."""
        assert api.get("/funding-requests/1002", headers=HEADERS).json()["id"] == 1002
        assert api.get("/funding-requests/1", headers=HEADERS).status_code == 404

    def test_requires_authentication(self, api: TestClient) -> None:
        """Should reject anonymous requests."""
        assert api.get("/funding-requests").status_code == 401

    def test_score_is_gone(self, api: TestClient) -> None:
        """Should not publish a figure that Cumplo no longer offers."""
        assert all("score" not in x for x in api.get("/funding-requests", headers=HEADERS).json())


def _has_dicom(funding_request: dict) -> bool:
    parties = funding_request.get("debtors") or [funding_request["borrower"]]
    return any(party.get("dicom") for party in parties)
