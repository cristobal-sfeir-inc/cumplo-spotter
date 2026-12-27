"""Translates Cumplo's answers into the domain model."""

from decimal import Decimal

from cumplo_common.models import CreditType, FundingRequest

from .dicom import read_dicom_status
from .exceptions import UnknownProductError
from .schemas import OpportunityDetail, OpportunitySummary, SimulationResult

CREDIT_TYPE_BY_PRODUCT = {
    "ONE_SHOT": CreditType.WORKING_CAPITAL,
    "CAPITAL_TRABAJO": CreditType.WORKING_CAPITAL,
    "CREDITO_CONTRATO": CreditType.WORKING_CAPITAL,
    "CREDITO_ORDEN_COMPRA": CreditType.WORKING_CAPITAL,
    "EXTENSION_PLAZO_PAGO": CreditType.WORKING_CAPITAL,
    "PRONTO_PAGO": CreditType.FACTORING,
    "FACTURA_FUTURA": CreditType.FACTORING,
    "ANTICIPO_FACTURA": CreditType.FACTORING,
    "ANTICIPO_FACTURA_GP": CreditType.FACTORING,
    "ANTICIPO_FACTURA_USD": CreditType.FACTORING,
    "ANTICIPO_RIEGO": CreditType.TREASURY_SUBSIDY,
    "ANTICIPO_SERVIU": CreditType.HUD_SUBSIDY,
}


def get_credit_type(summary: OpportunitySummary) -> CreditType:
    """
    Get the credit type of an opportunity.

    Raises:
        UnknownProductError: When Cumplo offers a product we don't know

    """
    try:
        return CREDIT_TYPE_BY_PRODUCT[summary.product.code]
    except KeyError:
        raise UnknownProductError(f"Unknown product {summary.product.code} ({summary.product.label})") from None


def to_funding_request(
    summary: OpportunitySummary, detail: OpportunityDetail, simulation: SimulationResult
) -> FundingRequest:
    """
    Build a funding request.

    The summary is the source of everything that changes over time.

    """
    dicom = read_dicom_status(detail.borrower_description, detail.debtor_description)
    amount, remaining_amount = round(summary.amount), round(summary.remaining_amount)

    return FundingRequest.model_validate({
        "id": summary.id,
        "irr": detail.irr,  # NOTE: The summary's annual rate is a different figure
        "amount": amount,
        "due_date": detail.due_date,
        "currency": summary.currency,
        "investors": summary.investors,
        "maximum_investment": remaining_amount,
        "raised_amount": amount - remaining_amount,
        "raised_percentage": round(summary.funded_percent / Decimal(100), 2),
        "credit_type": get_credit_type(summary),
        "duration": summary.term.model_dump(),
        "simulation": simulation.model_dump(),
        "borrower": {**detail.borrower.model_dump(), "dicom": dicom.borrower},
        "debtors": [{**debtor.model_dump(), "dicom": dicom.debtor} for debtor in detail.debtors],
    })
