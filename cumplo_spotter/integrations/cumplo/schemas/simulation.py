"""Schemas for the simulation of an investment, as answered by Cumplo."""

from datetime import datetime

from cumplo_common.utils.constants import SIMULATION_AMOUNT
from cumplo_common.utils.text import clean_text
from pydantic import BaseModel, Field, model_validator

UPFRONT_FEE_NAME = "COMISION ENTRADA"
EXIT_FEE_NAME = "COMISION SALIDA"


class SimulatedInstallment(BaseModel):
    """Installment received by the investor, with the exit fee already subtracted."""

    amount: int = Field(...)
    capital: int = Field(...)
    exit_fee: int = Field(...)
    interest: int = Field(...)
    date: datetime = Field(...)


class SimulationResult(BaseModel):
    """Result of a simulation."""

    exit_fee: int = Field(...)
    upfront_fee: int = Field(...)
    net_returns: int = Field(...)
    installments: list[SimulatedInstallment] = Field(...)

    @model_validator(mode="before")
    @classmethod
    def _format_values(cls, values: dict) -> dict:
        """Translate Cumplo's answer."""
        fees = {clean_text(cost["nombre"]): round(cost["valor"]) for cost in values["costos"]["valores"]}
        upfront_fee = next((fee for name, fee in fees.items() if UPFRONT_FEE_NAME in name), None)
        exit_fee = next((fee for name, fee in fees.items() if EXIT_FEE_NAME in name), None)

        return {
            "exit_fee": exit_fee,
            "upfront_fee": upfront_fee,
            "net_returns": round(values["ganancia_liquida"]),
            "installments": cls._format_installments(values, exit_fee or 0, upfront_fee or 0),
        }

    @staticmethod
    def _format_installments(values: dict, exit_fee: int, upfront_fee: int) -> list[dict]:
        """
        Translate the installments.

        Cumplo leaves them out for some products with a single payment. In that case the amount is worked out from the net
        returns, which already have both fees subtracted.

        """
        if installments := values.get("cuotas"):
            return [
                {
                    "amount": round(installment["montoPagar"]) - round(installment["feeSalida"]),
                    "capital": round(installment["capital"]),
                    "exit_fee": round(installment["feeSalida"]),
                    "interest": round(installment["interes"]),
                    "date": installment["fechaPago"],
                }
                for installment in installments
            ]

        payment = values["forma_pago"][0]
        return [
            {
                "amount": SIMULATION_AMOUNT + round(values["ganancia_liquida"]) + upfront_fee,
                "capital": SIMULATION_AMOUNT,
                "exit_fee": exit_fee,
                "interest": round(payment["interes"]),
                "date": payment["fecha_vencimiento"],
            }
        ]
