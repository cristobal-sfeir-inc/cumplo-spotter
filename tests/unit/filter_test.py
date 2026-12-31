from typing import Any

import pytest
import ulid
from cumplo_common.models import FilterConfiguration, FundingRequest, User

from cumplo_spotter.business.funding_requests import rank, select_promising

ON_TIME = {"category": "on_time", "unit": "percentage", "percentage_base": "paid", "percentage_unit": "count"}


def build_user(*filters: dict[str, Any]) -> User:
    configurations = [{"id": str(ulid.new()), "name": "Test", **x} for x in filters]
    return User.model_validate({
        "id": str(ulid.new()),
        "api_key": "key",
        "email": "user@example.com",
        "name": "User",
        "filters": {x["id"]: x for x in configurations},
    })


def passes(funding_request: FundingRequest, **configuration: Any) -> bool:
    return bool(select_promising([funding_request], build_user(configuration)))


def with_history(funding_request: FundingRequest, **counts: int) -> FundingRequest:
    data = funding_request.model_dump()
    groups = ("on_time", "cured", "active", "overdue", "delinquent")
    portfolio = {x: {"count": counts.get(x, 0), "amount": counts.get(x, 0) * 1000} for x in groups}
    return FundingRequest.model_validate({**data, "borrower": {**data["borrower"], "portfolio": portfolio}})


class TestLimits:
    @pytest.mark.parametrize(
        ("name", "attribute", "step", "is_minimum"),
        [
            ("minimum_amount", "amount", 1, True),
            ("minimum_investment_amount", "maximum_investment", 1, True),
            ("minimum_monthly_net_return", "monthly_net_return", 0.0001, True),
            ("minimum_monthly_profit_rate", "monthly_net_return", 0.0001, True),  # NOTE: Saved with the old name
            ("minimum_duration", "duration", 1, True),
            ("maximum_duration", "duration", 1, False),
        ],
    )
    def test_boundaries(
        self, funding_request: FundingRequest, name: str, attribute: str, step: float, is_minimum: bool
    ) -> None:
        """Should include the exact limit and exclude what is past it."""
        value = getattr(funding_request, attribute)
        limit = float(value.value if attribute == "duration" else value)
        looser, stricter = (limit - step, limit + step) if is_minimum else (limit + step, limit - step)
        as_number = int if isinstance(step, int) else lambda x: str(round(x, 4))

        assert passes(funding_request, **{name: as_number(looser)})
        assert passes(funding_request, **{name: as_number(limit)})
        assert not passes(funding_request, **{name: as_number(stricter)})

    def test_months_count_as_thirty_days(self, funding_request: FundingRequest) -> None:
        """Should compare durations in days."""
        two_months = funding_request.model_copy(update={"duration": funding_request.duration.model_copy()})
        two_months.duration.unit, two_months.duration.value = "MONTH", 2  # pyright: ignore[reportAttributeAccessIssue]
        assert passes(two_months, minimum_duration=60, maximum_duration=60)
        assert not passes(two_months, minimum_duration=61)

    def test_credit_type(self, funding_request: FundingRequest) -> None:
        """Should only accept the chosen credit types."""
        assert passes(funding_request, target_credit_types=["WORKING CAPITAL", "FACTORING"])
        assert not passes(funding_request, target_credit_types=["FACTORING"])


class TestDicom:
    @pytest.mark.parametrize(
        ("debtors", "borrower", "expected"),
        [
            ([], True, False),
            ([], False, True),
            ([], None, True),
            ([True], False, False),
            ([False, True], False, False),
            ([False], True, True),  # NOTE: With debtors, they are the ones who pay
            ([None], True, True),
        ],
    )
    def test_who_counts(
        self, funding_request: FundingRequest, debtors: list[bool | None], borrower: bool | None, expected: bool
    ) -> None:
        """Should look at the debtors, or at the borrower when there are none."""
        data = funding_request.model_dump()
        portfolio = data["borrower"]["portfolio"]
        data["borrower"]["dicom"] = borrower
        data["debtors"] = [{"share": 100, "portfolio": portfolio, "dicom": x} for x in debtors]
        candidate = FundingRequest.model_validate(data)
        assert passes(candidate) is expected
        assert passes(candidate, ignore_dicom=True)


class TestPortfolio:
    @pytest.mark.parametrize(("cured", "expected"), [(0, True), (1, True), (2, False)])
    def test_percentage_paid_on_time(self, funding_request: FundingRequest, cured: int, expected: bool) -> None:
        """Should include the exact percentage."""
        candidate = with_history(funding_request, on_time=9, cured=cured)
        assert passes(candidate, portfolio=[{**ON_TIME, "minimum": 0.9}]) is expected

    @pytest.mark.parametrize(("delinquent", "expected"), [(1, True), (2, True), (3, False)])
    def test_maximum_count(self, funding_request: FundingRequest, delinquent: int, expected: bool) -> None:
        """Should include the exact maximum."""
        candidate = with_history(funding_request, on_time=9, delinquent=delinquent)
        condition = {"category": "delinquent", "unit": "count", "maximum": 2}
        assert passes(candidate, portfolio=[condition]) is expected

    def test_company_without_history(self, funding_request: FundingRequest) -> None:
        """Should not divide by zero, and should reject a company that can't prove the minimum."""
        candidate = with_history(funding_request)
        assert not passes(candidate, portfolio=[{**ON_TIME, "minimum": 0.9}])
        assert passes(candidate, portfolio=[{"category": "delinquent", "unit": "count", "maximum": 0}])


class TestSelection:
    def test_without_filters_everything_is_promising(self, funding_request: FundingRequest) -> None:
        """Should not restrict a user who has no filters."""
        assert select_promising([funding_request], build_user()) == [funding_request]

    def test_matching_two_filters_counts_once(self, funding_request: FundingRequest) -> None:
        """Should not repeat a funding request."""
        user = build_user({"minimum_amount": 1}, {"minimum_amount": 2})
        assert len(select_promising([funding_request], user)) == 1

    def test_any_filter_is_enough_but_all_its_conditions_apply(self, funding_request: FundingRequest) -> None:
        """Should combine filters with OR, and the conditions of each one with AND."""
        impossible = {"minimum_amount": 10**12}
        assert select_promising([funding_request], build_user(impossible, {"minimum_amount": 1}))
        assert not select_promising([funding_request], build_user({**impossible, "minimum_monthly_net_return": 0}))

    def test_stored_minimum_score_is_ignored(self) -> None:
        """Should load the filters saved when Cumplo published a score."""
        configuration = {"id": str(ulid.new()), "minimum_score": "0.8"}
        assert "minimum_score" not in FilterConfiguration.model_validate(configuration).model_dump()

    def test_best_first(self, funding_request: FundingRequest) -> None:
        """Should sort by net return, whatever the IRR says, and leave the unknown ones last."""
        data = funding_request.model_dump()

        def build(id_: int, irr: int, profit: int | None) -> FundingRequest:
            payment = {**data["simulation"]["installments"][-1], "amount": 1_000_000 + (profit or 0)}
            simulation = {**data["simulation"], "installments": [] if profit is None else [payment]}
            return FundingRequest.model_validate({**data, "id": id_, "irr": irr, "simulation": simulation})

        ranked = rank([build(1, 90, None), build(2, 50, 10_000), build(3, 10, 90_000), build(4, 60, -50_000)])
        assert [x.id for x in ranked] == [3, 2, 4, 1]
