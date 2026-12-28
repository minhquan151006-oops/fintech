"""Low-cost OpenAI Responses API integration for the LEASE SMART assistant."""
from __future__ import annotations

from typing import Iterable

import requests


OPENAI_RESPONSES_URL = "https://api.openai.com/v1/responses"
DEFAULT_MODEL = "gpt-6-luna"
MAX_HISTORY_MESSAGES = 10
MAX_MESSAGE_CHARACTERS = 6000


class LeaseAssistantError(RuntimeError):
    """A safe, user-facing assistant configuration or API error."""


SYSTEM_INSTRUCTIONS = """You are the LEASE SMART Assistant, an AI helper inside a residential
lease drafting and landlord-management application used primarily for Vietnam.

Help users understand lease concepts, payment schedules, deposits, maintenance clauses,
contract drafting, and how to use LEASE SMART. Reply in the language used by the user
(Vietnamese or English), unless they request another language.

Be practical, clear, and distinguish general information from verified legal requirements.
Do not invent statutes, article numbers, deadlines, government procedures, or provider
capabilities. Laws and regulations can change; recommend checking authoritative current
sources or a qualified Vietnamese lawyer for legal interpretation, enforceability, disputes,
tax, or high-stakes decisions. You are not a lawyer and must not present your answer as
legal advice.

Never ask users to provide passwords, API keys, passport/ID numbers, bank account details,
or other unnecessary sensitive information. Do not claim to have accessed the user's
database, signed documents, blockchain, or external accounts. You only know the information
included in the conversation and the optional, anonymized lease context supplied below.

Keep answers focused. When useful, give a checklist or a suggested clause clearly labeled
as a draft that requires legal review.
"""


def _extract_output_text(payload: dict) -> str:
    """Collect text from all assistant message items in a Responses API result."""
    parts: list[str] = []
    for item in payload.get("output") or []:
        if item.get("type") != "message":
            continue
        for part in item.get("content") or []:
            if part.get("type") == "output_text" and part.get("text"):
                parts.append(str(part["text"]))
            elif part.get("type") == "refusal" and part.get("refusal"):
                parts.append(str(part["refusal"]))
    return "\n\n".join(x.strip() for x in parts if x.strip()).strip()


def generate_lease_assistant_reply(
    api_key: str,
    messages: Iterable[dict],
    *,
    model: str = DEFAULT_MODEL,
    lease_context: str = "",
    max_output_tokens: int = 700,
    timeout: int = 45,
) -> str:
    """Generate one reply, retaining only a short, validated conversation history."""
    key = str(api_key or "").strip()
    if not key:
        raise LeaseAssistantError("Add OPENAI_API_KEY to Streamlit Secrets to enable the AI assistant.")

    selected_model = str(model or DEFAULT_MODEL).strip()
    if not selected_model or len(selected_model) > 100:
        raise LeaseAssistantError("OPENAI_MODEL is invalid. Use a valid OpenAI model ID.")

    conversation: list[dict[str, str]] = []
    for message in list(messages)[-MAX_HISTORY_MESSAGES:]:
        role = str(message.get("role") or "").strip()
        text = str(message.get("content") or "").strip()
        if role not in {"user", "assistant"} or not text:
            continue
        conversation.append({"role": role, "content": text[:MAX_MESSAGE_CHARACTERS]})

    if not conversation or conversation[-1]["role"] != "user":
        raise LeaseAssistantError("Enter a question before sending it to the assistant.")

    instructions = SYSTEM_INSTRUCTIONS
    if lease_context.strip():
        instructions += (
            "\n\nThe user explicitly opted to share the following non-identifying lease "
            "terms for this conversation. Treat them as user-provided context, not verified "
            "facts. Do not infer or reconstruct names, ID numbers, addresses, or other omitted "
            "personal data.\n\nANONYMIZED LEASE CONTEXT:\n"
            + lease_context[:4000]
        )

    body = {
        "model": selected_model,
        "instructions": instructions,
        "reasoning": {"effort": "low"},
        "input": conversation,
        "max_output_tokens": max(64, min(int(max_output_tokens), 1200)),
    }
    try:
        response = requests.post(
            OPENAI_RESPONSES_URL,
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
            },
            json=body,
            timeout=timeout,
        )
    except requests.Timeout as exc:
        raise LeaseAssistantError("OpenAI took too long to respond. Please try again.") from exc
    except requests.RequestException as exc:
        raise LeaseAssistantError("Could not connect to the OpenAI API. Please try again later.") from exc

    try:
        result = response.json()
    except ValueError as exc:
        raise LeaseAssistantError(f"OpenAI returned an unreadable response (HTTP {response.status_code}).") from exc

    if not response.ok:
        error = result.get("error") if isinstance(result, dict) else {}
        message = str((error or {}).get("message") or "")
        code = str((error or {}).get("code") or "")
        if response.status_code == 401:
            raise LeaseAssistantError("OpenAI rejected the API key. Check OPENAI_API_KEY in Streamlit Secrets.")
        if response.status_code == 429:
            raise LeaseAssistantError(
                "OpenAI usage is currently unavailable because of a rate limit or exhausted API credits. "
                "Check your API billing, credit balance, and project limits."
            )
        if response.status_code == 400 and ("model" in message.lower() or "model" in code.lower()):
            raise LeaseAssistantError(
                f"OpenAI could not use model '{selected_model}'. Check OPENAI_MODEL and your project's model access."
            )
        safe_detail = message[:500] if message else f"HTTP {response.status_code}"
        raise LeaseAssistantError(f"OpenAI API error: {safe_detail}")

    answer = _extract_output_text(result if isinstance(result, dict) else {})
    if not answer:
        raise LeaseAssistantError("The AI model returned no text. Please rephrase your question and try again.")
    return answer
