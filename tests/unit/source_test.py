from decimal import Decimal

import httpx
import pytest
from cachetools import TTLCache
from cumplo_common.models import CreditType

from cumplo_spotter.integrations.cumplo import (
    CumploBlockedError,
    CumploFundingRequestSource,
    CumploResponseError,
    CumploUnavailableError,
)
from tests.conftest import FakeCumplo

ALL = 17


class Clock:
    """Clock that only moves when told to."""

    now = 0.0

    def __call__(self) -> float:
        return self.now


class TestTranslation:
    def test_reads_every_opportunity(self, source: CumploFundingRequestSource) -> None:
        """Should translate every kind of opportunity we've seen."""
        assert len(source.get_available()) == ALL

    def test_values(self, source: CumploFundingRequestSource, cumplo: FakeCumplo) -> None:
        """Should take each figure from the right place."""
        summary = next(x for x in cumplo.vitrina["active"] if x["operationId"] == 1003)
        detail = cumplo.details["1003"]["data"]["attributes"]
        result = next(x for x in source.get_available() if x.id == 1003)

        assert result.irr == Decimal(str(detail["tir"]))
        assert result.irr != Decimal(str(summary["annualRate"]))
        assert result.amount == round(summary["amount"])
        assert result.maximum_investment == round(summary["remainingAmount"])
        assert result.raised_amount == result.amount - result.maximum_investment
        assert result.raised_percentage == Decimal(str(summary["fundedPercent"] / 100))
        assert result.credit_type == CreditType.HUD_SUBSIDY
        assert result.duration.value == summary["term"]["value"]
        assert result.url == "https://example.com/simulador/1003"
        assert len(result.debtors) == len(detail["pagadores"])

    def test_no_debtors(self, source: CumploFundingRequestSource) -> None:
        """Should accept the null that Cumplo answers when there are no debtors."""
        assert next(x for x in source.get_available() if x.id == 1002).debtors == []

    def test_company_without_history(self, source: CumploFundingRequestSource, cumplo: FakeCumplo) -> None:
        """Should treat a missing history as an empty one."""
        cumplo.details["1002"]["data"]["attributes"]["solicitante"]["historial"] = None
        result = next(x for x in source.get_available() if x.id == 1002)
        assert result.borrower.portfolio.total.count == 0

    def test_missing_texts(self, source: CumploFundingRequestSource, cumplo: FakeCumplo) -> None:
        """Should accept a company that Cumplo hasn't described."""
        attributes = cumplo.details["1002"]["data"]["attributes"]
        attributes["vitrina_descripcion_empresa_solicitante"] = None
        attributes["solicitante"] |= {"nombre_solicitante": None, "giro_detalle": None, "descripcion": None}
        result = next(x for x in source.get_available() if x.id == 1002)
        assert result.borrower.name is None
        assert result.borrower.dicom is None

    @pytest.mark.parametrize("remaining", [0, 0.4, -1])
    def test_funded_opportunities_are_left_out(
        self, source: CumploFundingRequestSource, cumplo: FakeCumplo, remaining: float
    ) -> None:
        """Should ignore what can't be invested in, without requesting its details."""
        cumplo.vitrina["active"][0]["remainingAmount"] = remaining
        assert len(source.get_available()) == ALL - 1
        assert cumplo.count("/opportunity/1001/") == 0

    def test_legacy_opportunities_are_included(self, source: CumploFundingRequestSource, cumplo: FakeCumplo) -> None:
        """Should read both of Cumplo's lists."""
        cumplo.vitrina["legacy"].append(cumplo.vitrina["active"].pop())
        assert len(source.get_available()) == ALL


class TestFailures:
    def test_one_failure_does_not_hide_the_rest(self, source: CumploFundingRequestSource, cumplo: FakeCumplo) -> None:
        """Should skip only the opportunities that can't be read."""
        cumplo.overrides["/opportunity/1001/"] = lambda _: httpx.Response(500)
        del cumplo.details["1002"]["data"]["attributes"]["tir"]
        cumplo.simulations["1003"]["data"]["attributes"]["costos"]["valores"] = []
        cumplo.vitrina["active"][3]["product"]["code"] = "NEW_PRODUCT"
        del cumplo.vitrina["active"][4]["amount"]
        cumplo.vitrina["active"][5] = None

        assert {x.id for x in source.get_available()} == set(range(1007, 1001 + ALL))

    def test_unknown_product_is_reported(
        self, source: CumploFundingRequestSource, cumplo: FakeCumplo, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Should log the product, which an alert watches, and not request its details."""
        cumplo.vitrina["active"][0]["product"]["code"] = "NEW_PRODUCT"
        source.get_available()
        assert "Skipped opportunity 1001: Unknown product NEW_PRODUCT" in caplog.text
        assert cumplo.count("/opportunity/1001/") == 0

    def test_empty_list_is_valid(self, source: CumploFundingRequestSource, cumplo: FakeCumplo) -> None:
        """Should not confuse having no opportunities with a failure."""
        cumplo.vitrina["active"] = []
        assert source.get_available() == []

    def test_fails_when_the_list_fails(self, source: CumploFundingRequestSource, cumplo: FakeCumplo) -> None:
        """Should not answer an empty list when Cumplo refuses us."""
        cumplo.overrides["/vitrina/"] = lambda _: httpx.Response(403)
        with pytest.raises(CumploBlockedError):
            source.get_available()

    def test_fails_when_every_detail_fails(self, source: CumploFundingRequestSource, cumplo: FakeCumplo) -> None:
        """Should not answer an empty list when nothing could be read."""
        cumplo.overrides["/opportunity/"] = lambda _: httpx.Response(500)
        with pytest.raises(CumploUnavailableError):
            source.get_available()

    def test_fails_when_every_item_is_invalid(self, source: CumploFundingRequestSource, cumplo: FakeCumplo) -> None:
        """Should notice that Cumplo changed the list."""
        cumplo.vitrina["active"] = [{"id": 1}, {"id": 2}]
        with pytest.raises(CumploResponseError):
            source.get_available()


class TestCache:
    def test_details_are_requested_once(self, source: CumploFundingRequestSource, cumplo: FakeCumplo) -> None:
        """Should only request the list the second time."""
        source.get_available()
        cumplo.requests.clear()
        assert len(source.get_available()) == ALL
        assert cumplo.requests == ["/inversionistas/vitrina/CL"]

    def test_funding_progress_is_always_fresh(self, source: CumploFundingRequestSource, cumplo: FakeCumplo) -> None:
        """Should take from the list everything that changes."""
        source.get_available()
        cumplo.vitrina["active"][0] |= {"remainingAmount": 1000, "fundedPercent": 99, "investorCount": 77}
        result = next(x for x in source.get_available() if x.id == 1001)
        assert (result.maximum_investment, result.raised_percentage, result.investors) == (1000, Decimal("0.99"), 77)

    def test_new_opportunity_is_requested_at_once(self, source: CumploFundingRequestSource, cumplo: FakeCumplo) -> None:
        """Should not wait for the cache to expire."""
        new = cumplo.vitrina["active"].pop()
        source.get_available()
        cumplo.requests.clear()
        cumplo.vitrina["active"].append(new)
        assert len(source.get_available()) == ALL
        assert cumplo.count("/opportunity/") == 1

    @pytest.mark.parametrize("change", [{"annualRate": 99}, {"term": {"value": 999, "unit": "day"}}, {"amount": 9e7}])
    def test_changed_conditions_are_requested_again(
        self, source: CumploFundingRequestSource, cumplo: FakeCumplo, change: dict
    ) -> None:
        """Should not use the details of the previous conditions."""
        source.get_available()
        cumplo.requests.clear()
        cumplo.vitrina["active"][0] |= change
        source.get_available()
        assert cumplo.count("/opportunity/") == 1

    def test_expires(self, cumplo: FakeCumplo) -> None:
        """Should request the details again after the cache expires."""
        clock = Clock()
        source = CumploFundingRequestSource(cumplo.client(), cache=TTLCache(100, ttl=600, timer=clock))
        source.get_available()
        clock.now = 599
        source.get_available()
        assert cumplo.count("/opportunity/") == ALL
        clock.now = 601
        source.get_available()
        assert cumplo.count("/opportunity/") == ALL * 2

    def test_failures_are_not_cached(self, source: CumploFundingRequestSource, cumplo: FakeCumplo) -> None:
        """Should read the opportunity as soon as Cumplo recovers."""
        cumplo.overrides["/opportunity/1001/"] = lambda _: httpx.Response(500)
        assert len(source.get_available()) == ALL - 1
        cumplo.overrides.clear()
        assert len(source.get_available()) == ALL
