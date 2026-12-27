import json

import pytest

from app.config import settings
from app.db import SessionLocal
from app.schemas import ExtractedInvoice
from app.services.embeddings import DIM, HashEmbedder
from app.services.explainer import amounts_are_grounded, build_facts, explain
from app.services.gstr2b_parser import parse_gstr2b
from app.services.llm import LLMProvider
from app.services.matching import reconcile
from app.services.rules_rag import RuleHit, chunk_markdown, ingest_rules, search_rules
from tests.conftest import SAMPLE_DIR

RULE = RuleHit("01.md", "Section 16(2)(aa) CGST Act: ITC only for invoices in GSTR-2B - What the rule says",
               "text", 0.9)


def _results() -> dict:
    truth = json.loads((SAMPLE_DIR / "ground_truth_books.json").read_text(encoding="utf-8"))
    books = {t.pop("source_file"): ExtractedInvoice.model_validate(t) for t in truth}
    gstr2b = parse_gstr2b((SAMPLE_DIR / "gstr2b.json").read_bytes())
    return {r.invoice_no: r for r in reconcile(books, dict(enumerate(gstr2b.entries)), "20")}


class FakeLLM(LLMProvider):
    name = "fake"

    def __init__(self, reply: str) -> None:
        self.reply = reply

    def _chat_json(self, messages: list[dict]) -> str:
        raise NotImplementedError

    def complete_text(self, system: str, user: str) -> str:
        return self.reply


def test_mock_explanation_uses_facts_and_rule() -> None:
    result = _results()["BP-3301"]
    text = explain(result, [RULE])
    assert "BP-3301" in text and "Bose Packaging" in text
    assert "Rs 1320.00" in text
    assert "Section 16(2)(aa) CGST Act" in text
    assert amounts_are_grounded(text, build_facts(result, [RULE]))


def test_invalid_gstin_explanation_mentions_suggestion() -> None:
    result = _results()["KC/2026/051"]
    text = explain(result, [RULE])
    assert result.suggested_gstin in text


def test_ungrounded_amount_falls_back_to_template() -> None:
    result = _results()["SH-5520"]
    text = explain(result, [RULE], FakeLLM("The supplier owes Rs 99,999.00 in penalties."))
    assert "99,999" not in text
    assert "Rs 180.00" in text


def test_grounded_llm_text_is_kept() -> None:
    result = _results()["SH-5520"]
    reply = "GSTR-2B shows tax Rs 1,440.00 against Rs 1620.00 in books, so Rs 180 is at risk."
    assert explain(result, [RULE], FakeLLM(reply)) == reply


def test_chunk_markdown() -> None:
    text = (settings.rules_dir / "01_section_16_2_aa_gstr2b.md").read_text(encoding="utf-8")
    chunks = chunk_markdown(text)
    assert len(chunks) == 3
    assert chunks[0][0].startswith("Section 16(2)(aa) CGST Act")
    assert all(c[1].startswith("Section 16(2)(aa)") for c in chunks)


def test_all_rule_notes_have_disclaimer() -> None:
    files = list(settings.rules_dir.glob("*.md"))
    assert len(files) >= 15
    for f in files:
        assert "Summary for learning, not legal advice. Verify on cbic-gst.gov.in." in f.read_text(encoding="utf-8")


def test_hash_embedding_is_deterministic() -> None:
    a = HashEmbedder().embed_query("missing from GSTR-2B")
    assert len(a) == DIM
    assert a == HashEmbedder().embed_query("missing from GSTR-2B")


def _check_retrieval() -> None:
    with SessionLocal() as db:
        first = ingest_rules(db, settings.rules_dir)
        again = ingest_rules(db, settings.rules_dir)  # idempotent
        assert first == again > 30
        hits = search_rules(db, "wrong tax head IGST CGST SGST inter-state intra-state Section 7 Section 8")
        assert len(hits) == 3
        assert any(h.source_file in {"06_igst_section_7_inter_state.md", "07_igst_section_8_intra_state.md",
                                     "08_wrong_tax_head.md"} for h in hits)


def test_rag_retrieval_sqlite(sqlite_db: None) -> None:
    _check_retrieval()


@pytest.mark.needs_db
def test_rag_retrieval_pgvector(pg_db: None) -> None:
    _check_retrieval()
