import unittest
from dataclasses import replace
from datetime import date

from document_service import (
    build_bilingual_docx, build_bilingual_pdf, build_lease_docx, build_lease_pdf,
)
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


class SeparateLanguageDocumentTests(unittest.TestCase):
    def make_contract(self):
        return BilingualDocumentTests().make_contract()

    def test_vietnamese_docx_contains_vietnamese_only_labels(self):
        from io import BytesIO
        from zipfile import ZipFile

        contract = self.make_contract()
        version = create_document_version("lease-vi", 1, contract.payload()).to_record()
        output = build_lease_docx(contract, version, language="vi")
        with ZipFile(BytesIO(output)) as archive:
            xml = archive.read("word/document.xml").decode("utf-8")
        self.assertIn("HỢP ĐỒNG THUÊ NHÀ Ở", xml)
        self.assertIn("TIỀN ĐẶT CỌC", xml)
        self.assertIn("Nước được bao gồm.", xml)
        self.assertIn("Chuyển khoản ngân hàng", xml)
        self.assertNotIn("RESIDENTIAL LEASE AGREEMENT", xml)
        self.assertIn("Nguyen Van A", xml)

    def test_english_docx_contains_english_only_labels(self):
        from io import BytesIO
        from zipfile import ZipFile

        contract = self.make_contract()
        version = create_document_version("lease-en", 1, contract.payload()).to_record()
        output = build_lease_docx(contract, version, language="en")
        with ZipFile(BytesIO(output)) as archive:
            xml = archive.read("word/document.xml").decode("utf-8")
        self.assertIn("RESIDENTIAL LEASE AGREEMENT", xml)
        self.assertIn("SECURITY DEPOSIT", xml)
        self.assertIn("Water included.", xml)
        self.assertIn("Bank transfer", xml)
        self.assertNotIn("HỢP ĐỒNG THUÊ NHÀ Ở", xml)

    def test_separate_language_pdfs_are_valid(self):
        contract = self.make_contract()
        version = create_document_version("lease-pdf", 1, contract.payload()).to_record()
        vietnamese = build_lease_pdf(contract, version, language="vi")
        english = build_lease_pdf(contract, version, language="en")
        self.assertTrue(vietnamese.startswith(b"%PDF"))
        self.assertTrue(english.startswith(b"%PDF"))
        self.assertGreater(len(vietnamese), 1000)
        self.assertGreater(len(english), 1000)

    def test_standard_vietnamese_values_are_rendered_in_english_export(self):
        from io import BytesIO
        from zipfile import ZipFile

        contract = replace(
            self.make_contract(),
            payment_method="Chuyển khoản ngân hàng",
            governing_law="Pháp luật Việt Nam",
            utilities_included="Nước, Điện được bao gồm.",
        )
        output = build_lease_docx(contract, language="en")
        with ZipFile(BytesIO(output)) as archive:
            xml = archive.read("word/document.xml").decode("utf-8")
        self.assertIn("Bank transfer", xml)
        self.assertIn("Vietnamese law", xml)
        self.assertIn("Water, Electricity included.", xml)

    def test_unsupported_document_language_is_rejected(self):
        contract = self.make_contract()
        with self.assertRaises(ValueError):
            build_lease_docx(contract, language="fr")




if __name__ == "__main__":
    unittest.main()
