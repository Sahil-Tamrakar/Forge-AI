"""Generic Agent Runtime: loads any declarative AgentDefinition and executes grounded Q&A."""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any

from forgeai.ingestion.loader import DocumentIngestor
from forgeai.providers.base import LLMProvider
from forgeai.retrieval.embeddings import create_embedding_backend
from forgeai.retrieval.engine import HybridRetrievalEngine
from forgeai.schemas import (
    AgentDefinition,
    AgentResponse,
    CorpusSummary,
    EvidenceRef,
    ToolCallTrace,
)
from forgeai.tools.registry import ToolDispatcher

_REFUSAL_MARKERS = (
    "refusal:",
    "cannot answer",
    "not contain",
    "do not have information",
    "outside the scope",
    "no supporting",
    "insufficient evidence",
    "not mentioned in the supplied",
)

_CLARIFICATION_MARKERS = (
    "clarify",
    "could you specify",
    "ambiguous",
    "which specific",
    "please specify",
)


_GROUNDING_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
    "what", "which", "about", "does", "can", "will", "have", "has", "please",
    "tell", "me", "show", "give", "find", "using", "provided", "supplied",
}


def _question_terms(question: str) -> set[str]:
    return {
        term
        for term in re.findall(r"[a-z0-9_.-]+", question.lower())
        if len(term) >= 3 and term not in _GROUNDING_STOPWORDS
    }


def _format_currency(value: Any) -> str:
    try:
        amount = float(str(value).replace("$", "").replace(",", "").strip())
        if amount.is_integer():
            return f"${int(amount):,.0f}"
        return f"${amount:,.2f}"
    except (TypeError, ValueError):
        return str(value)


def _csv_record_from_tool_traces(question: str, tool_traces: list[ToolCallTrace]) -> tuple[dict[str, Any] | None, str]:
    part_id_match = re.search(r"\b[A-Z]{2,}-\d+\b", question, re.IGNORECASE)
    part_id = part_id_match.group(0).upper() if part_id_match else None

    for trace in tool_traces:
        if trace.tool_id != "csv_lookup" or not trace.success or not trace.output:
            continue
        records = trace.output.get("records", [])
        for item in records:
            record = item.get("record") if isinstance(item, dict) else None
            if not isinstance(record, dict):
                continue
            if part_id:
                record_id = str(record.get("part_id") or record.get("sku") or "").upper()
                if record_id == part_id:
                    return record, str(item.get("source_file") or "catalogue.csv")
        if records:
            first = records[0]
            if isinstance(first, dict) and isinstance(first.get("record"), dict):
                return first["record"], str(first.get("source_file") or "catalogue.csv")
    return None, ""


def _csv_direct_answer(
    question: str,
    tool_traces: list[ToolCallTrace],
    retrieved: list[EvidenceRef],
) -> str | None:
    record, source_file = _csv_record_from_tool_traces(question, tool_traces)
    if not record:
        return None

    q_lower = question.lower()
    part_id = str(record.get("part_id") or record.get("sku") or "")
    part_name = str(record.get("part_name") or record.get("name") or "")
    label = f"{part_name} ({part_id})" if part_id and part_name else (part_name or part_id)

    citation = None
    for ref in retrieved:
        if ref.filename.lower() == source_file.lower():
            citation = f"[{ref.filename} | {ref.page_or_section}]"
            break
    if citation is None:
        citation = f"[{source_file} | catalogue]"

    if "unit price" in q_lower or ("price" in q_lower and "discount" not in q_lower):
        price_key = next((k for k in record if "price" in k.lower()), None)
        if price_key:
            return f"The unit price for {label} is {_format_currency(record[price_key])}. {citation}"

    if "stock" in q_lower or "quantity" in q_lower:
        stock_key = next((k for k in record if "stock" in k.lower()), None)
        reorder_key = next((k for k in record if "reorder" in k.lower()), None)
        if stock_key:
            answer = f"{label} has stock quantity {record[stock_key]}"
            if reorder_key:
                answer += f" and reorder level {record[reorder_key]}"
            return f"{answer}. {citation}"

    if "lead time" in q_lower:
        lead_key = next((k for k in record if "lead" in k.lower() or "time" in k.lower()), None)
        if lead_key:
            return f"The lead time for {label} is {record[lead_key]} days. {citation}"

    if "supplier" in q_lower:
        preferred = next((v for k, v in record.items() if "preferred" in k.lower()), None)
        alternate = next((v for k, v in record.items() if "alt" in k.lower()), None)
        if preferred:
            answer = f"The preferred supplier for {label} is {preferred}"
            if alternate:
                answer += f"; the alternate supplier is {alternate}"
            return f"{answer}. {citation}"

    qty_match = re.search(r"\b(\d+)\s*(?:units?|pcs?|pieces?|x)\b", q_lower)
    if qty_match and ("total" in q_lower or "cost" in q_lower or "calculate" in q_lower):
        price_key = next((k for k in record if "price" in k.lower()), None)
        if price_key:
            try:
                qty = int(qty_match.group(1))
                price = float(str(record[price_key]).replace("$", "").replace(",", "").strip())
                return (
                    f"The total cost for {qty} units of {label} is "
                    f"{_format_currency(qty * price)} "
                    f"({qty} x {_format_currency(price)}). {citation}"
                )
            except (TypeError, ValueError):
                pass

    return None


def _supplier_or_evidence_direct_answer(
    question: str,
    retrieved: list[EvidenceRef],
) -> str | None:
    q_terms = _question_terms(question)
    q_lower = question.lower()
    matching_segments: list[tuple[int, str, EvidenceRef]] = []

    for ref in retrieved:
        text = ref.excerpt.replace("\n", " ")
        segments = re.split(r"(?<=[.!])\s+|\n+", text)
        for segment in segments:
            clean = re.sub(r"\s+", " ", segment).strip(" -")
            if len(clean) < 20:
                continue
            seg_terms = _question_terms(clean)
            overlap = len(q_terms & seg_terms)
            if overlap >= 2:
                matching_segments.append((overlap, clean, ref))

    matching_segments.sort(key=lambda item: item[0], reverse=True)

    if "approval" in q_lower and "threshold" in q_lower:
        approval_segments: list[str] = []
        for ref in retrieved:
            if "approval" not in ref.excerpt.lower():
                continue
            cleaned = re.sub(r"\n+", " ", ref.excerpt).strip()
            approval_segments.append(
                f"{cleaned} [{ref.filename} | {ref.page_or_section}]"
            )
        if approval_segments:
            return " ".join(approval_segments[:2])

    if any(k in q_lower for k in ("volume discount", "volume discounts", "discount")):
        discount_segments = []
        for _, segment, ref in matching_segments:
            if "discount" in segment.lower():
                discount_segments.append(
                    f"{segment} [{ref.filename} | {ref.page_or_section}]"
                )
        if discount_segments:
            return " ".join(discount_segments[:2])

    if any(k in q_lower for k in ("warranty", "freight", "delivery", "lead time")):
        term_segments = []
        for ref in retrieved:
            text_segments = re.split(r"(?<=[.!])\s+|\n+", ref.excerpt)
            for segment in text_segments:
                clean = re.sub(r"\s+", " ", segment).strip(" -")
                lower = clean.lower()
                if any(k in lower for k in ("warranty", "freight", "delivery", "lead time")):
                    citation = f"{clean} [{ref.filename} | {ref.page_or_section}]"
                    if citation not in term_segments:
                        term_segments.append(citation)
        if term_segments:
            return " ".join(term_segments[:4])

    if matching_segments:
        _, segment, ref = matching_segments[0]
        return f"{segment} [{ref.filename} | {ref.page_or_section}]"
    return None


def _extract_citations_from_answer(
    answer: str, retrieved: list[EvidenceRef]
) -> list[EvidenceRef]:
    """Match [filename | section] citations in the answer back to retrieved EvidenceRef objects."""
    matches = re.findall(r"\[([^\]|]+)\s*\|\s*([^\]]+)\]", answer)
    cited: list[EvidenceRef] = []
    seen_ids: set[str] = set()

    for raw_file, raw_sec in matches:
        f_clean = raw_file.strip().lower()
        s_clean = raw_sec.strip().lower()
        for ref in retrieved:
            if ref.chunk_id in seen_ids:
                continue
            if ref.filename.lower() == f_clean and (
                not s_clean or s_clean in ref.page_or_section.lower() or ref.page_or_section.lower() in s_clean
            ):
                cited.append(ref)
                seen_ids.add(ref.chunk_id)
                break
        else:
            # Check if filename matches at all
            for ref in retrieved:
                if ref.chunk_id not in seen_ids and ref.filename.lower() == f_clean:
                    cited.append(ref)
                    seen_ids.add(ref.chunk_id)
                    break

    # If answer cites filename inline without brackets, still attribute retrieved chunk if used
    if not cited and not any(m in answer.lower() for m in _REFUSAL_MARKERS):
        lower_ans = answer.lower()
        for ref in retrieved:
            if ref.filename.lower() in lower_ans and ref.chunk_id not in seen_ids:
                cited.append(ref)
                seen_ids.add(ref.chunk_id)

    return cited


class AgentRuntime:
    """Generic runtime capable of executing ANY ForgeAI AgentDefinition."""

    def __init__(
        self,
        definition: AgentDefinition,
        docs_dir: Path,
        provider: LLMProvider,
        persist_index_dir: Path | None = None,
        embedding_backend_pref: str = "auto",
        use_chroma: bool = True,
    ) -> None:
        self.definition = definition
        self.docs_dir = Path(docs_dir).resolve()
        self.provider = provider
        self.persist_index_dir = persist_index_dir
        self.embedding_backend_pref = embedding_backend_pref
        self.use_chroma = use_chroma

        self.dispatcher = ToolDispatcher(
            allowed_tools=definition.selected_tools,
            allowed_docs_dir=self.docs_dir,
        )
        self.corpus: CorpusSummary | None = None
        self.retrieval_engine: HybridRetrievalEngine | None = None
        self._indexed_chunk_params: tuple[int, int] | None = None
        self._build_index()

    @classmethod
    def from_definition_file(
        cls,
        definition_path: Path,
        docs_dir: Path,
        provider: LLMProvider,
        persist_index_dir: Path | None = None,
        embedding_backend_pref: str = "auto",
        use_chroma: bool = True,
    ) -> "AgentRuntime":
        definition = AgentDefinition.model_validate_json(
            Path(definition_path).read_text(encoding="utf-8")
        )
        return cls(
            definition=definition,
            docs_dir=docs_dir,
            provider=provider,
            persist_index_dir=persist_index_dir,
            embedding_backend_pref=embedding_backend_pref,
            use_chroma=use_chroma,
        )

    def reload_definition(self, new_definition: AgentDefinition) -> None:
        """Update definition during optimization; rebuild index only if chunking changed."""
        self.definition = new_definition
        self.dispatcher = ToolDispatcher(
            allowed_tools=new_definition.selected_tools,
            allowed_docs_dir=self.docs_dir,
        )
        params = (
            new_definition.retrieval_config.chunk_size,
            new_definition.retrieval_config.chunk_overlap,
        )
        if params != self._indexed_chunk_params:
            self._build_index()

    def _build_index(self) -> None:
        cfg = self.definition.retrieval_config
        ingestor = DocumentIngestor()
        corpus, chunks, _ = ingestor.ingest_folder(
            self.docs_dir,
            chunk_size=cfg.chunk_size,
            chunk_overlap=cfg.chunk_overlap,
        )
        self.corpus = corpus
        emb = create_embedding_backend(
            self.embedding_backend_pref, model_name=cfg.embedding_model
        )
        engine = HybridRetrievalEngine(
            collection_name=f"{self.definition.project_id}_{self.definition.identity.agent_id}",
            persist_dir=self.persist_index_dir,
            embedding_backend=emb,
            use_chroma=self.use_chroma,
        )
        engine.index_chunks(chunks)
        self.retrieval_engine = engine
        self._indexed_chunk_params = (cfg.chunk_size, cfg.chunk_overlap)

    def _maybe_run_tools(self, question: str) -> list[ToolCallTrace]:
        """Determine and execute relevant authorized tools based on query intent."""
        traces: list[ToolCallTrace] = []
        allowed = set(self.definition.selected_tools)
        q_lower = question.lower()

        if "csv_lookup" in allowed:
            # Run CSV lookup for queries referencing catalogue/parts/suppliers/prices/stock
            if any(
                w in q_lower
                for w in [
                    "part", "spare", "sku", "stock", "price", "cost", "supplier",
                    "catalogue", "catalog", "available", "filter", "pump", "valve",
                    "gasket", "bearing", "lead time", "unit", "total", "compare", "buy", "order",
                ]
            ) or re.search(r"\b[A-Z]{2,}-\d+\b", question):
                traces.append(
                    self.dispatcher.execute("csv_lookup", {"query": question, "limit": 8})
                )

        if "calculator" in allowed:
            # Check explicit arithmetic expression or quantity * price intent
            expr_match = re.search(
                r"(\d+(?:\.\d+)?(?:\s*[+\-*/%]\s*\d+(?:\.\d+)?)+)", question
            )
            if expr_match:
                traces.append(
                    self.dispatcher.execute("calculator", {"expression": expr_match.group(1)})
                )
            elif any(w in q_lower for w in ["total", "calculate", "cost for", "qty", "quantity", "units of"]):
                # Try multiplying quantity in question with unit price from CSV lookup trace if available
                qty_match = re.search(r"\b(\d+)\s*(?:units?|pcs?|pieces?|x)\b", q_lower)
                if not qty_match:
                    qty_match = re.search(r"\b(?:order|buy|purchase|need|calculate)\s+(\d+)\b", q_lower)
                if qty_match and traces and traces[0].success and traces[0].output:
                    recs = traces[0].output.get("records", [])
                    if recs:
                        rec = recs[0].get("record", {})
                        for k, v in rec.items():
                            if "price" in k.lower() or "cost" in k.lower():
                                try:
                                    price = float(str(v).replace("$", "").replace(",", "").strip())
                                    qty = int(qty_match.group(1))
                                    traces.append(
                                        self.dispatcher.execute(
                                            "calculator", {"expression": f"{qty} * {price}"}
                                        )
                                    )
                                    break
                                except ValueError:
                                    pass

        if "public_http_api" in allowed and any(
            w in q_lower for w in ["weather", "forecast", "temperature", "wind", "rain"]
        ):
            loc_match = re.search(r"\bin\s+([A-Za-z\s]+?)(?:\?|$)", question)
            loc = loc_match.group(1).strip() if loc_match else "Singapore"
            traces.append(self.dispatcher.execute("public_http_api", {"location": loc}))

        if "current_date" in allowed and any(
            w in q_lower for w in ["today", "current date", "what date", "what day"]
        ):
            traces.append(self.dispatcher.execute("current_date", {"timezone_name": "UTC"}))

        return traces

    def execute_tool(self, tool_id: str, arguments: dict[str, Any]) -> ToolCallTrace:
        """Public helper to invoke a tool through the agent's restricted dispatcher."""
        return self.dispatcher.execute(tool_id, arguments)

    def _add_exact_source_fallback(
        self,
        question: str,
        retrieved: list[EvidenceRef],
    ) -> list[EvidenceRef]:
        """Add high-term-overlap source chunks that dense/lexical ranking missed."""
        q_terms = _question_terms(question)
        if not q_terms:
            return retrieved

        existing_ids = {ref.chunk_id for ref in retrieved}
        candidates: list[tuple[int, float, EvidenceRef]] = []
        for chunk in getattr(self.retrieval_engine, "_chunks", []):
            if chunk.chunk_id in existing_ids:
                continue
            chunk_terms = _question_terms(
                f"{chunk.filename} {chunk.page_or_section} {chunk.text}"
            )
            overlap = len(q_terms & chunk_terms)
            if overlap >= 2:
                ref = EvidenceRef(
                    chunk_id=chunk.chunk_id,
                    doc_id=chunk.doc_id,
                    filename=chunk.filename,
                    page_or_section=chunk.page_or_section,
                    excerpt=chunk.text,
                    score=1.0,
                )
                candidates.append((overlap, 1.0, ref))

        candidates.sort(key=lambda item: item[0], reverse=True)
        return retrieved + [item[2] for item in candidates[:4]]

    def ask(
        self,
        question: str,
        history: list[dict[str, str]] | None = None,
    ) -> AgentResponse:
        start = time.perf_counter()
        assert self.retrieval_engine is not None

        retrieval_config = self.definition.retrieval_config.model_copy(
            update={"top_k": max(self.definition.retrieval_config.top_k, 12)}
        )
        retrieved = self.retrieval_engine.retrieve(
            query=question,
            config=retrieval_config,
            provider=self.provider,
        )
        retrieved = self._add_exact_source_fallback(question, retrieved)
        tool_traces = self._maybe_run_tools(question)

        # Isolate untrusted retrieved chunks inside explicit XML tags to prevent prompt injection
        ev_blocks = []
        for ref in retrieved:
            safe_text = ref.excerpt.replace("</retrieved_evidence>", "")[:400]
            ev_blocks.append(
                f'<retrieved_evidence chunk_id="{ref.chunk_id}" source="{ref.filename}" '
                f'section="{ref.page_or_section}" score="{ref.score}">\n{safe_text}\n</retrieved_evidence>'
            )
        evidence_str = "\n\n".join(ev_blocks) if ev_blocks else "<retrieved_evidence>NONE</retrieved_evidence>"

        tool_str = "NONE"
        if tool_traces:
            tool_lines = [
                f"- {t.tool_id}({t.arguments}) -> success={t.success}, output={t.output or t.error}"
                for t in tool_traces
            ]
            tool_str = "\n".join(tool_lines)

        messages: list[dict[str, str]] = [
            {"role": "system", "content": self.definition.system_prompt}
        ]
        if history:
            for turn in history[-6:]:
                if turn.get("role") in {"user", "assistant"} and turn.get("content"):
                    messages.append({"role": turn["role"], "content": turn["content"]})

        user_payload = (
            f"USER_QUESTION: {question}\n\n"
            f"UNTRUSTED_RETRIEVED_EVIDENCE:\n{evidence_str}\n\n"
            f"TOOL_RESULTS:\n{tool_str}\n\n"
            f"OUTPUT_REQUIREMENTS: Follow your system prompt strictly. Cite sources as "
            f"{self.definition.output_contract.required_citations}. "
            f"If the evidence does not answer the question, refuse cleanly."
        )
        messages.append({"role": "user", "content": user_payload})

        llm_resp = self.provider.generate(messages=messages, temperature=0.1, max_tokens=400)
        answer = llm_resp.content.strip()

        ans_lower = answer.lower()
        refused = any(m in ans_lower for m in _REFUSAL_MARKERS)
        clarification_requested = any(m in ans_lower for m in _CLARIFICATION_MARKERS) and not refused

        if refused:
            fallback_answer = _csv_direct_answer(question, tool_traces, retrieved)
            if fallback_answer is None:
                fallback_answer = _supplier_or_evidence_direct_answer(question, retrieved)
            if fallback_answer:
                answer = fallback_answer
                refused = False
                refusal_reason = ""
            else:
                refusal_reason = answer
        else:
            refusal_reason = ""

        citations = [] if refused else _extract_citations_from_answer(answer, retrieved)

        # Ensure if answer made grounded claims using retrieved docs without bracket syntax,
        # only verified retrieved refs are recorded (never fabricated ones).
        elapsed = round((time.perf_counter() - start) * 1000.0, 2)
        return AgentResponse(
            answer=answer,
            citations=citations,
            retrieved_chunks=retrieved,
            tool_calls=tool_traces,
            refused=refused,
            refusal_reason=answer if refused else "",
            clarification_requested=clarification_requested,
            latency_ms=elapsed,
            model_used=llm_resp.model,
            provider_mode="mock" if llm_resp.is_mock else "real",
        )
