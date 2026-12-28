import unittest
from unittest.mock import Mock, patch

from ai_lease_assistant import (
    DEFAULT_MODEL,
    LeaseAssistantError,
    generate_lease_assistant_reply,
)


class LeaseAssistantTests(unittest.TestCase):
    @patch("ai_lease_assistant.requests.post")
    def test_responses_api_text_is_extracted(self, post):
        response = Mock()
        response.ok = True
        response.status_code = 200
        response.json.return_value = {
            "output": [{
                "type": "message",
                "content": [{"type": "output_text", "text": "A clear answer."}],
            }]
        }
        post.return_value = response

        answer = generate_lease_assistant_reply(
            "sk-test", [{"role": "user", "content": "Explain a rental deposit."}]
        )

        self.assertEqual(answer, "A clear answer.")
        self.assertEqual(post.call_args.kwargs["json"]["model"], DEFAULT_MODEL)
        self.assertEqual(post.call_args.kwargs["json"]["max_output_tokens"], 700)

    @patch("ai_lease_assistant.requests.post")
    def test_non_identifying_context_is_sent_only_when_supplied(self, post):
        response = Mock()
        response.ok = True
        response.status_code = 200
        response.json.return_value = {
            "output": [{
                "type": "message",
                "content": [{"type": "output_text", "text": "Understood."}],
            }]
        }
        post.return_value = response

        generate_lease_assistant_reply(
            "sk-test",
            [{"role": "user", "content": "Review my rent."}],
            lease_context="Monthly rent: 10,000,000 VND",
        )

        instructions = post.call_args.kwargs["json"]["instructions"]
        self.assertIn("Monthly rent: 10,000,000 VND", instructions)

    def test_missing_api_key_is_reported(self):
        with self.assertRaises(LeaseAssistantError):
            generate_lease_assistant_reply(
                "", [{"role": "user", "content": "Hello"}]
            )

    @patch("ai_lease_assistant.requests.post")
    def test_invalid_api_key_has_safe_message(self, post):
        response = Mock()
        response.ok = False
        response.status_code = 401
        response.json.return_value = {"error": {"message": "Unauthorized"}}
        post.return_value = response

        with self.assertRaisesRegex(LeaseAssistantError, "rejected the API key"):
            generate_lease_assistant_reply(
                "bad-key", [{"role": "user", "content": "Hello"}]
            )


if __name__ == "__main__":
    unittest.main()
