"""Tests for how the service identifies itself to Cumplo."""

from cumplo_spotter.integrations.cumplo.client import identify


def test_it_says_who_is_asking() -> None:
    assert identify("cumplo-alerts", "abc") == {"User-Agent": "cumplo-alerts", "X-Client-Key": "abc"}


def test_without_a_key_it_only_gives_its_name() -> None:
    assert identify("cumplo-alerts", "") == {"User-Agent": "cumplo-alerts"}
