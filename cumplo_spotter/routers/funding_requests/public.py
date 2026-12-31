"""Public routes: funding requests as seen by each user."""

from http import HTTPStatus
from logging import getLogger
from typing import cast

from cumplo_common.integrations.cloud_pubsub import CloudPubSub
from cumplo_common.models import FundingRequest, PrivateEvent, User
from fastapi import APIRouter, HTTPException
from fastapi.requests import Request

from cumplo_spotter.business import funding_requests
from cumplo_spotter.dependencies import Held, Source

logger = getLogger(__name__)

router = APIRouter(prefix="/funding-requests")


@router.get("", status_code=HTTPStatus.OK)
def _get_funding_requests(source: Source) -> list[dict]:
    """Get the available funding requests, best first."""
    return [funding_request.json() for funding_request in funding_requests.rank(source.get_available())]


@router.get("/promising", status_code=HTTPStatus.OK)
def _get_promising_funding_requests(request: Request, source: Source) -> list[dict]:
    """Get the available funding requests that match the user's filters, best first."""
    user = cast(User, request.state.user)
    promising = funding_requests.select_promising(source.get_available(), user)
    return [funding_request.json() for funding_request in promising]


@router.get("/{id_funding_request}", status_code=HTTPStatus.OK)
def _get_funding_request(id_funding_request: int, source: Source) -> dict:
    """
    Get an available funding request by its ID.

    Raises:
        HTTPException: If the funding request is not found.

    """
    for funding_request in source.get_available():
        if funding_request.id == id_funding_request:
            return funding_request.json()

    raise HTTPException(status_code=HTTPStatus.NOT_FOUND, detail=f"Funding request {id_funding_request} not found")


@router.post(path="/filter", status_code=HTTPStatus.NO_CONTENT)
def _filter_funding_requests(request: Request, payload: list[FundingRequest], finder: Held) -> None:
    """Emit an event for each of the given funding requests that match the user's filters, unless it's being ordered."""
    user = cast(User, request.state.user)
    promising = funding_requests.select_promising(payload, user)
    logger.info(f"Found {len(promising)} promising funding requests for user {user.id}")

    # NOTE: It needs all of them, because what is ordered depends on how good the others are
    held = finder.find(user, payload) if promising else set()
    if held:
        logger.info(f"Left out {len(held)} funding requests that are ordered automatically for user {user.id}")

    for funding_request in promising:
        if funding_request.id in held:
            continue
        CloudPubSub.publish(funding_request.json(), PrivateEvent.FUNDING_REQUEST_PROMISING, id_user=str(user.id))
