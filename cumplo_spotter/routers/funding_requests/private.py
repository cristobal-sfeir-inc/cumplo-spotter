"""Private routes: endpoints that only the system calls."""

from http import HTTPStatus
from logging import getLogger
from typing import cast

from cumplo_common.integrations.cloud_pubsub import CloudPubSub
from cumplo_common.models import PrivateEvent, User
from fastapi import APIRouter
from fastapi.requests import Request

from cumplo_spotter.dependencies import Source

logger = getLogger(__name__)

router = APIRouter(prefix="/funding-requests")


@router.post(path="/fetch", status_code=HTTPStatus.NO_CONTENT)
def _fetch_funding_requests(request: Request, source: Source) -> None:
    """Fetch the available funding requests and emit an event containing them."""
    user = cast(User, request.state.user)
    available, listing = source.read()

    if content := [funding_request.json() for funding_request in available]:
        CloudPubSub.publish(content=content, topic=PrivateEvent.FUNDING_REQUEST_AVAILABLE, id_user=str(user.id))

    # NOTE: Published last, so that a problem with the history never delays an alert
    if listing:
        CloudPubSub.publish(content=listing.json(), topic=PrivateEvent.FUNDING_REQUEST_LISTED, id_user=str(user.id))

    # NOTE: An alert fires when this message stops appearing
    logger.info(f"Fetch completed with {len(content)} available funding requests")
