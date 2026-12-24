import tempfile
import unittest
from pathlib import Path

from lease_admin_store import LeaseAdminStore
from landlord_admin import build_rent_schedule


class LeaseAdminStoreTests(unittest.TestCase):
    def test_sqlite_round_trip_and_update(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            store = LeaseAdminStore(sqlite_path=str(Path(temp_dir) / "test.db"))
            record = {"id": "property-1", "name": "Apartment A", "address": "District 1"}
            store.save_record("properties", record)

            rows = store.list_records("properties")
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["name"], "Apartment A")

            record["name"] = "Apartment A - updated"
            store.save_record("properties", record)
            rows = store.list_records("properties")
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["name"], "Apartment A - updated")

            store.delete_record("properties", "property-1")
            self.assertEqual(store.list_records("properties"), [])

    def test_records_are_separated_by_type(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            store = LeaseAdminStore(sqlite_path=str(Path(temp_dir) / "test.db"))
            store.save_record("properties", {"id": "property-id", "name": "Property"})
            store.save_record("leases", {"id": "lease-id", "tenant_name": "Tenant"})
            self.assertEqual(len(store.list_records("properties")), 1)
            self.assertEqual(len(store.list_records("leases")), 1)

    def test_unknown_record_type_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            store = LeaseAdminStore(sqlite_path=str(Path(temp_dir) / "test.db"))
            with self.assertRaises(ValueError):
                store.list_records("unknown")

    def test_rent_schedule_prorates_partial_first_and_last_months(self):
        lease = {
            "id": "lease-1",
            "start_date": "2026-01-15",
            "end_date": "2026-03-10",
            "monthly_rent": 31000,
            "payment_day": 5,
        }
        schedule = build_rent_schedule(lease)
        self.assertEqual([x["period"] for x in schedule], ["2026-01", "2026-02", "2026-03"])
        self.assertEqual([x["amount_due"] for x in schedule], [17000, 31000, 10000])
        self.assertEqual(schedule[0]["due_date"], "2026-01-15")
        self.assertEqual(sum(x["amount_due"] for x in schedule), 58000)

    def test_schedule_rejects_invalid_date_range(self):
        lease = {
            "id": "lease-1",
            "start_date": "2026-03-10",
            "end_date": "2026-03-09",
            "monthly_rent": 1000000,
            "payment_day": 5,
        }
        with self.assertRaises(ValueError):
            build_rent_schedule(lease)


if __name__ == "__main__":
    unittest.main()
