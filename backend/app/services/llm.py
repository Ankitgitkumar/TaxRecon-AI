"""LLM providers behind one small interface.

groq / ollama use the OpenAI-compatible chat API. `mock` needs no network: extraction is regex
over the fixed sample-PDF labels, and text generation fills deterministic templates from the
<facts> JSON block embedded in the prompt.
"""

import json
import logging
import re
from abc import ABC, abstractmethod
from decimal import Decimal
from functools import lru_cache
from typing import TypeVar

from openai import OpenAI
from pydantic import BaseModel, ValidationError

from app.config import settings

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

FACTS_RE = re.compile(r"<facts>\s*(\{.*?\})\s*</facts>", re.DOTALL)


class LLMError(Exception):
    """The LLM failed or returned output that could not be validated after one retry."""


def facts_block(facts: dict) -> str:
    """Embed facts in a prompt so every provider (incl. mock) sees the same data."""
    return f"<facts>\n{json.dumps(facts, indent=2, default=str)}\n</facts>"


def _parse_json(raw: str, schema: type[T]) -> T:
    cleaned = raw.strip()
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", cleaned, re.DOTALL)
    if fence:
        cleaned = fence.group(1)
    return schema.model_validate(json.loads(cleaned))


class LLMProvider(ABC):
    name: str = "base"

    def complete_json(self, system: str, user: str, schema: type[T]) -> T:
        """Ask for JSON, validate into `schema`, retry once with the validation error."""
        system_full = (
            f"{system}\n\nReturn only a JSON object (no prose, no markdown) matching this JSON schema:\n"
            f"{json.dumps(schema.model_json_schema())}"
        )
        messages = [{"role": "system", "content": system_full}, {"role": "user", "content": user}]
        raw = self._chat_json(messages)
        try:
            return _parse_json(raw, schema)
        except (ValidationError, ValueError) as first_error:
            logger.warning("LLM JSON failed validation, retrying once: %s", first_error)
            messages += [
                {"role": "assistant", "content": raw},
                {
                    "role": "user",
                    "content": f"Your JSON failed validation:\n{first_error}\n"
                    "Return the corrected JSON object only.",
                },
            ]
            raw = self._chat_json(messages)
            try:
                return _parse_json(raw, schema)
            except (ValidationError, ValueError) as second_error:
                raise LLMError(f"invalid JSON from LLM after retry: {second_error}") from second_error

    @abstractmethod
    def _chat_json(self, messages: list[dict]) -> str: ...

    @abstractmethod
    def complete_text(self, system: str, user: str) -> str: ...


class OpenAICompatibleProvider(LLMProvider):
    def __init__(self, name: str, base_url: str, api_key: str, model: str) -> None:
        self.name = name
        self.model = model
        self.client = OpenAI(base_url=base_url, api_key=api_key, timeout=settings.LLM_TIMEOUT_SECONDS)

    def _create(self, messages: list[dict], json_mode: bool) -> str:
        kwargs: dict = {"model": self.model, "messages": messages, "temperature": 0}
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        try:
            resp = self.client.chat.completions.create(**kwargs)
        except Exception as exc:  # noqa: BLE001  (network, auth, rate limit…)
            raise LLMError(f"{self.name} request failed: {exc}") from exc
        return resp.choices[0].message.content or ""

    def _chat_json(self, messages: list[dict]) -> str:
        return self._create(messages, json_mode=True)

    def complete_text(self, system: str, user: str) -> str:
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        return self._create(messages, json_mode=False).strip()


# ---------- mock ----------

_LABELS = {
    "supplier_gstin": r"GSTIN:\s*([0-9A-Za-z]+)",  # first GSTIN on the page is the supplier's
    "invoice_no": r"Invoice No:\s*(\S+)",
    "invoice_date": r"Invoice Date:\s*(\d{2}-\d{2}-\d{4})",
    "taxable_value": r"Taxable Value:\s*Rs\s*([\d,]+\.\d{2})",
    "total": r"Invoice Total:\s*Rs\s*([\d,]+\.\d{2})",
}
_TAX_RE = re.compile(r"(IGST|CGST|SGST)\s*@\s*([\d.]+)%:\s*Rs\s*([\d,]+\.\d{2})")


def mock_extract_invoice(text: str) -> dict:
    """Regex extraction over the fixed labels printed on the sample PDFs."""
    data: dict = {}
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if "TAX INVOICE" in lines[:-1]:
        data["supplier_name"] = lines[lines.index("TAX INVOICE") + 1]
    for field, pattern in _LABELS.items():
        m = re.search(pattern, text)
        if m:
            data[field] = m.group(1)
    rate = None
    for head, head_rate, amount in _TAX_RE.findall(text):
        data[head.lower()] = amount
        rate = head_rate if head == "IGST" else str(Decimal(head_rate) * 2)
    if rate is not None:
        data["rate"] = rate
    return data


class MockProvider(LLMProvider):
    name = "mock"

    def _chat_json(self, messages: list[dict]) -> str:
        invoice_text = messages[1]["content"]
        return json.dumps(mock_extract_invoice(invoice_text))

    def complete_text(self, system: str, user: str) -> str:
        # Lazy imports: the templates live next to the prompts that use them.
        m = FACTS_RE.search(user)
        facts = json.loads(m.group(1)) if m else {}
        task = facts.get("task")
        if task == "explanation":
            from app.services.explainer import template_explanation

            return template_explanation(facts)
        if task == "email":
            from app.services.email_drafter import template_email_body

            return template_email_body(facts)
        return "No content."


@lru_cache
def get_llm() -> LLMProvider:
    provider = settings.LLM_PROVIDER.lower()
    if provider == "groq":
        if not settings.GROQ_API_KEY:
            raise LLMError("LLM_PROVIDER=groq but GROQ_API_KEY is empty in backend/.env")
        return OpenAICompatibleProvider("groq", settings.GROQ_BASE_URL, settings.GROQ_API_KEY, settings.GROQ_MODEL)
    if provider == "ollama":
        return OpenAICompatibleProvider("ollama", settings.OLLAMA_BASE_URL, "ollama", settings.OLLAMA_MODEL)
    if provider == "mock":
        return MockProvider()
    raise LLMError(f"unknown LLM_PROVIDER: {settings.LLM_PROVIDER}")
