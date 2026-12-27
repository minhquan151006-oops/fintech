import base64
import hashlib
import hmac
import unittest

from docusign_service import verify_docusign_hmac


class DocuSignHmacTests(unittest.TestCase):
    def test_valid_docusign_base64_hmac(self):
        body = b'{"event":"envelope-completed"}'
        secret = "test-connect-secret"
        digest = hmac.new(secret.encode(), body, hashlib.sha256).digest()
        signature = base64.b64encode(digest).decode()
        self.assertTrue(verify_docusign_hmac(
            body, {"X-DocuSign-Signature-1": signature}, secret
        ))

    def test_invalid_docusign_hmac_is_rejected(self):
        body = b'{"event":"envelope-completed"}'
        self.assertFalse(verify_docusign_hmac(
            body, {"X-DocuSign-Signature-1": "not-a-valid-signature"},
            "test-connect-secret",
        ))

    def test_wrong_body_is_rejected(self):
        body = b'{"event":"envelope-completed"}'
        signature = base64.b64encode(
            hmac.new(b"test-connect-secret", body, hashlib.sha256).digest()
        ).decode()
        self.assertFalse(verify_docusign_hmac(
            body + b" ", {"X-DocuSign-Signature-1": signature},
            "test-connect-secret",
        ))


if __name__ == "__main__":
    unittest.main()
