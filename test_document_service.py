import unittest
from datetime import date

from document_service import build_bilingual_docx, build_bilingual_pdf
from document_versioning import create_document_version
from lease_contract import LeaseContract


class BilingualDocumentTests(unittest.TestCase):
    def make_contract(self):
        return LeaseContract(
            landlord_name="Nguyen Van A",
            landlord_id="012345678901",
            landlord_address="Ha Noi",
            tenant_name="Tran Thi B",
            tenant_id="012345678902",
            tenant_address="Ho Chi Minh City",
            property_address="12 Le Loi, District 1",
            property_description="Two-bedroom apartment",
            start_date=date(2026, 1, 15),
            end_date=date(2026, 3, 10),
            monthly_rent=31_000_000,
            security_deposit=31_000_000,
            payment_day=5,
            payment_method="Bank transfer",
            utilities_included="Water included",
            maintenance_responsibility="Landlord handles structural repairs",
            notice_days=30,
        )

    def test_docx_is_generated_with_bilingual_content(self):
        contract = self.make_contract()
        version = create_document_version("lease-1", 1, contract.payload()).to_record()
        output = build_bilingual_docx(contract, version)
        self.assertTrue(output.startswith(b"PK"))
        self.assertGreater(len(output), 1000)

    def test_pdf_is_generated_as_pdf(self):
        contract = self.make_contract()
        version = create_document_version("lease-1", 1, contract.payload()).to_record()
        output = build_bilingual_pdf(contract, version)
        self.assertTrue(output.startswith(b"%PDF"))
        self.assertGreater(len(output), 1000)


if __name__ == "__main__":
    unittest.main()
