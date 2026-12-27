"""FastAPI application entry point for the cumplo-spotter service."""

from http import HTTPStatus
from logging import CRITICAL, DEBUG, INFO, basicConfig, getLogger

import google.cloud.logging
from cumplo_common.dependencies import authenticate, is_admin
from cumplo_common.middlewares import PubSubMiddleware
from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse

from cumplo_spotter.ports import SourceError
from cumplo_spotter.routers import funding_requests
from cumplo_spotter.utils.constants import IS_TESTING, LOG_FORMAT

# NOTE: Mute noisy third-party loggers
for module in ("google", "httpcore", "httpx", "urllib3"):
    getLogger(module).setLevel(CRITICAL)

getLogger("cumplo_common").setLevel(DEBUG)

logger = getLogger(__name__)

if IS_TESTING:
    basicConfig(level=INFO, format=LOG_FORMAT)
else:
    client = google.cloud.logging.Client()
    client.setup_logging(log_level=DEBUG)


app = FastAPI(dependencies=[Depends(authenticate)])
app.add_middleware(PubSubMiddleware)

app.include_router(funding_requests.public.router)
app.include_router(funding_requests.private.router, dependencies=[Depends(is_admin)])


@app.exception_handler(SourceError)
def handle_source_error(_request: Request, error: SourceError) -> JSONResponse:
    """
    Answer that the funding requests can't be obtained.

    An alert watches this message.

    """
    logger.error(f"Source failed with {type(error).__name__}: {error}")
    return JSONResponse({"detail": "Cumplo is not available"}, status_code=HTTPStatus.BAD_GATEWAY)
