import pytest

from cumplo_spotter.integrations.cumplo.dicom import read_dicom_status


class TestReadDicomStatus:
    @pytest.mark.parametrize(
        ("description", "debtor", "borrower"),
        [
            ("Deudor y cliente con DICOM", True, True),
            ("Deudor y cliente sin DICOM", False, False),
            ("Deudor con DICOM", True, True),
            ("Deudor con DICOM. Cliente con DICOM.", True, True),
            ("Cliente con DICOM", None, True),
            ("Ciente con DICOM", None, True),
            ("Solicitante con DICOM", None, True),
            ("Solicitante sin DICOM", None, False),
            ("Empresa sin DICOM", None, False),
            ("Tampoco presenta DICOM", None, False),
            ("No tiene DICOM", None, False),
            ("DICOM: no", None, False),
            ("Empresa conDICOM", None, True),
            ("Presenta DICOM", None, True),
            ("Empresa con más de 10 años", None, None),
            ("", None, None),
        ],
    )
    def test_wordings(self, description: str, debtor: bool | None, borrower: bool | None) -> None:
        """Should understand the wordings used by Cumplo's analysts."""
        assert read_dicom_status(description, "") == (debtor, borrower)

    @pytest.mark.parametrize(
        "description", ["Cliente con DICOM no relevante", "Cliente con DICOM no relevante. Empresa con DICOM."]
    )
    def test_not_relevant_counts_as_dicom(self, description: str) -> None:
        """Should treat a DICOM described as not relevant like any other."""
        assert read_dicom_status(description, "").borrower is True

    def test_reads_the_debtor_description(self) -> None:
        """Should look for the status in both descriptions."""
        assert read_dicom_status("Empresa de ejemplo", "Deudor con DICOM").debtor is True
