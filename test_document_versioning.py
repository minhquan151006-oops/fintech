import unittest
from document_versioning import create_document_version, verify_document_version


class DocumentVersionTests(unittest.TestCase):
    def test_commitment_verifies_original_payload(self):
        payload = {"tenant": "Example Tenant", "rent": 12000000, "version": 1}
        version = create_document_version("lease-opaque-id", 1, payload)
        record = version.to_record()
        self.assertTrue(verify_document_version(payload, record))
        self.assertFalse(verify_document_version({**payload, "rent": 13000000}, record))

    def test_each_version_uses_a_fresh_salt(self):
        payload = {"property": "Example property"}
        first = create_document_version("lease-opaque-id", 1, payload)
        second = create_document_version("lease-opaque-id", 2, payload, first.commitment)
        self.assertNotEqual(first.salt_hex, second.salt_hex)
        self.assertNotEqual(first.commitment, second.commitment)
        self.assertEqual(second.previous_commitment, first.commitment)

    def test_rejects_invalid_version_number(self):
        with self.assertRaises(ValueError):
            create_document_version("lease-opaque-id", 0, {})


if __name__ == "__main__":
    unittest.main()
