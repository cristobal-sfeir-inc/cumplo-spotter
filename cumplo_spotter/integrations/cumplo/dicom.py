"""Reads the DICOM status that Cumplo's analysts write in the description of an opportunity."""

from typing import NamedTuple

from cumplo_common.utils.text import clean_text

BOTH_TRUE = "DEUDOR Y CLIENTE CON DICOM"
BOTH_FALSE = "DEUDOR Y CLIENTE SIN DICOM"
DEBTOR_TRUE = "DEUDOR CON DICOM"
BORROWER_TRUE = ("CLIENTE CON DICOM", "CIENTE CON DICOM", "SOLICITANTE CON DICOM")  # NOTE: The typo is theirs
BORROWER_FALSE = "SOLICITANTE SIN DICOM"
SINGLE_FALSE = ("SIN DICOM", "TAMPOCO PRESENTA DICOM", "NO TIENE DICOM", "DICOM NO")
SINGLE_TRUE = ("CON DICOM", "CONDICOM", "PRESENTA DICOM")


class DicomStatus(NamedTuple):
    """
    Whether each party is in DICOM.

    It's None when the description doesn't say.

    """

    debtor: bool | None
    borrower: bool | None


def read_dicom_status(borrower_description: str, debtor_description: str) -> DicomStatus:
    """
    Read the DICOM status of the debtor and the borrower.

    "Con DICOM no relevante" counts as being in DICOM.

    """
    description = f"{clean_text(borrower_description)} {clean_text(debtor_description)}"

    if BOTH_TRUE in description:
        return DicomStatus(debtor=True, borrower=True)

    if BOTH_FALSE in description:
        return DicomStatus(debtor=False, borrower=False)

    debtor = True if DEBTOR_TRUE in description else None
    return DicomStatus(debtor=debtor, borrower=_read_borrower_status(description))


def _read_borrower_status(description: str) -> bool | None:
    """Read the borrower's status, from the most to the least specific wording."""
    if BORROWER_FALSE in description:
        return False
    if any(marker in description for marker in BORROWER_TRUE):
        return True
    if any(marker in description for marker in SINGLE_FALSE):
        return False
    if any(marker in description for marker in SINGLE_TRUE):
        return True
    return None
