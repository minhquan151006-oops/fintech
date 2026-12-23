import unittest
from datetime import date

from lease_contract import LeaseContract, build_contract, calculate_rent_summary, validate_lease_contract


class LeaseContractTests(unittest.TestCase):
    def make_contract(self):
        return LeaseContract(
            landlord_name="Nguyen Van A",
            landlord_id="012345678",
            landlord_address="Ha Noi",
            tenant_name="Tran Thi B",
            tenant_id="987654321",
            tenant_address="Ha Noi",
            property_address="12 Le Loi, District 1",
            property_description="2-bedroom apartment",
            start_date=date(2026, 1, 1),
            end_date=date(2026, 12, 31),
            monthly_rent=12_000_000,
            security_deposit=24_000_000,
            payment_day=5,
            payment_method="bank transfer",
            utilities_included="Water and internet included.",
            maintenance_responsibility="Tenant handles minor repairs.",
            notice_days=30,
            special_terms="No smoking.",
        )

    def test_valid_contract_has_no_errors(self):
        self.assertEqual(validate_lease_contract(self.make_contract()), [])

    def test_invalid_dates_are_rejected(self):
        contract = LeaseContract(
            **{
                **self.make_contract().__dict__,
                "start_date": date(2027, 1, 1),
                "end_date": date(2026, 1, 1),
            }
        )
        self.assertIn("End date must be on or after the start date.", validate_lease_contract(contract))

    def test_contract_document_contains_key_terms(self):
        document = build_contract(self.make_contract())
        self.assertIn("RESIDENTIAL LEASE AGREEMENT", document)
        self.assertIn("Nguyen Van A", document)
        self.assertIn("12,000,000 VND", document)
        self.assertIn("Contract digest:", document)

    def test_rent_summary_calculates_months_and_total(self):
        summary = calculate_rent_summary(
            10_000_000, date(2026, 1, 1), date(2026, 3, 31)
        )
        self.assertEqual(summary["months"], 3)
        self.assertEqual(summary["total_rent"], 30_000_000)


if __name__ == "__main__":
    unittest.main()
