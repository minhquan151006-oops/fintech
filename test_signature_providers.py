import hashlib
import hmac
import unittest

from signature_provider_service import verify_dropbox_sign_event, verify_docuseal_signature


class ProviderWebhookVerificationTests(unittest.TestCase):
    def test_dropbox_sign_event_hash(self):
        api_key = "test-api-key"
        event_type = "signature_request_downloadable"
        event_time = "1760000000"
        event_hash = hmac.new(
            api_key.encode(), f"{event_time}{event_type}".encode(), hashlib.sha256
        ).hexdigest()
        payload = {"event": {
            "event_type": event_type,
            "event_time": event_time,
            "event_hash": event_hash,
        }}
        self.assertTrue(verify_dropbox_sign_event(payload, api_key))
        self.assertFalse(verify_dropbox_sign_event(payload, "wrong-key"))

    def test_docuseal_hmac_and_timestamp(self):
        secret = "whsec_test"
        timestamp = "1760000000"
        raw = b'{"event_type":"submission.completed"}'
        digest = hmac.new(
            secret.encode(), timestamp.encode() + b"." + raw, hashlib.sha256
        ).hexdigest()
        self.assertTrue(verify_docuseal_signature(raw, f"{timestamp}.{digest}", secret, now=1760000000))
        self.assertFalse(verify_docuseal_signature(raw, f"{timestamp}.{digest}", secret, now=1760000400))
        self.assertFalse(verify_docuseal_signature(raw, f"{timestamp}.{digest}", "wrong", now=1760000000))


if __name__ == "__main__":
    unittest.main()
