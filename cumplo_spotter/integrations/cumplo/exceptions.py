"""Errors raised by the Cumplo integration."""

from cumplo_spotter.ports import SourceError


class CumploError(SourceError):
    """Base class for the errors of Cumplo's API."""


class CumploUnavailableError(CumploError):
    """
    Raised when Cumplo can't be reached or fails on its side.

    Trying again later may work.

    """


class CumploBlockedError(CumploError):
    """
    Raised when Cumplo refuses our location.

    Trying again won't work.

    """


class CumploResponseError(CumploError):
    """Raised when Cumplo's answer isn't what we expect."""


class UnknownProductError(CumploResponseError):
    """Raised when a funding request belongs to a product we don't know."""
