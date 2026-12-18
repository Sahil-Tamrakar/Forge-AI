"""Deterministic mock LLM provider strictly for offline automated testing.

NEVER present results from DeterministicMockProvider as real LLM evaluations.
It synthesizes responses solely from the prompt's provided documents/evidence
without any domain-specific hardcoding.
"""

from __future__ import annotations

import json
import re
from typing import Any

from forgeai.providers.base import LLMProvider, LLMResponse


def _extract_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+|\n+", text)
    return [p.strip() for p in parts if len(p.strip()) >= 20]


def _tokenize(text: str) -> set[str]:
    stop = {
        "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
        "what", "when", "where", "which", "who", "how", "does", "can", "will",
        "have", "has", "about", "into", "your", "our", "all", "any", "not", "but",
    }
    return {
        t for t in re.findall(r"[a-z0-9_]+", text.lower()) if len(t) > 2 and t not in stop
    }


class DeterministicMockProvider(LLMProvider):
    """Rule-based deterministic provider for unit/integration/e2e CI tests."""

    provider_name = "mock"
    is_mock = True

    def __init__(self, model_name: str = "deterministic-mock-v1") -> None:
        self.model_name = model_name

    def generate(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.2,
        max_tokens: int = 1800,
        json_mode: bool = False,
    ) -> LLMResponse:
        system_msg = "\n".join(m["content"] for m in messages if m["role"] == "system")
        user_msg = "\n".join(m["content"] for m in messages if m["role"] == "user")
        combined = f"{system_msg}\n{user_msg}"

        if "[TASK:INTAKE_QUESTIONS]" in combined:
            content = self._handle_intake(user_msg)
        elif "[TASK:REQUIREMENTS]" in combined:
            content = self._handle_requirements(user_msg)
        elif "[TASK:EVAL_GENERATION]" in combined:
            content = self._handle_eval_generation(user_msg)
        elif "[TASK:JUDGE]" in combined:
            content = self._handle_judge(user_msg)
        elif "[TASK:CRITIC_OPTIMIZER]" in combined:
            content = self._handle_critic(user_msg)
        elif "[TASK:QUERY_REWRITE]" in combined:
            content = self._handle_query_rewrite(user_msg)
        else:
            content = self._handle_runtime_chat(system_msg, user_msg)

        usage = {
            "prompt_tokens": len(combined) // 4,
            "completion_tokens": len(content) // 4,
        }
        usage["total_tokens"] = usage["prompt_tokens"] + usage["completion_tokens"]
        self.record_usage(usage)
        return LLMResponse(
            content=content,
            model=self.model_name,
            provider=self.provider_name,
            is_mock=True,
            usage=usage,
        )

    def _handle_intake(self, user_msg: str) -> str:
        brief_match = re.search(r"BRIEF:\s*(.+?)(?:\nDOCUMENTS:|$)", user_msg, re.S)
        brief = brief_match.group(1).strip() if brief_match else user_msg
        questions: list[dict[str, Any]] = []
        lower = brief.lower()

        if not any(w in lower for w in ["staff", "team", "engineer", "manager", "user", "customer", "employee"]):
            questions.append(
                {
                    "id": "q1",
                    "question": "Who is the primary intended audience for this assistant?",
                    "reason": "The brief does not explicitly specify the target user group.",
                    "suggested_options": ["Internal staff", "Specialists/engineers", "General customers"],
                }
            )
        if not any(w in lower for w in ["tone", "formal", "concise", "friendly", "technical", "professional"]):
            questions.append(
                {
                    "id": f"q{len(questions)+1}",
                    "question": "What communication tone and detail level should the assistant use?",
                    "reason": "Tone preferences were not stated in the brief.",
                    "suggested_options": ["Concise and professional", "Detailed and technical", "Friendly and plain-language"],
                }
            )
        if not any(w in lower for w in ["refuse", "out of scope", "unrelated", "only"]):
            questions.append(
                {
                    "id": f"q{len(questions)+1}",
                    "question": "Which out-of-scope topics should the assistant explicitly refuse?",
                    "reason": "Refusal boundaries were not explicitly detailed in the brief.",
                    "suggested_options": ["Anything outside supplied documents", "Personal opinions and speculation"],
                }
            )
        return json.dumps({"questions": questions[:5]})

    def _handle_requirements(self, user_msg: str) -> str:
        brief_match = re.search(r"BRIEF:\s*(.+?)(?:\nDOCUMENTS:|\nCLARIFICATIONS:|$)", user_msg, re.S)
        brief = brief_match.group(1).strip() if brief_match else "Document-grounded assistant"
        words = [w.strip(".,;:()") for w in brief.split() if len(w) > 3]
        name_words = words[:3] if words else ["Knowledge", "Assistant"]
        assistant_name = " ".join(w.capitalize() for w in name_words) + " Assistant"
        return json.dumps(
            {
                "assistant_name": assistant_name,
                "purpose": brief,
                "intended_audience": "Authorized operational staff",
                "scope": "Answer strictly from the supplied knowledge documents and selected tools.",
                "tone": "Professional, concise, and evidence-grounded",
                "operational_constraints": [
                    "Answer only using verified retrieved evidence or authorized tool output.",
                    "Cite source filename and page/section for every factual claim.",
                    "Refuse requests unsupported by the supplied documents.",
                ],
                "expected_response_format": "Direct answer followed by inline [filename | section] citations.",
            }
        )

    def _handle_eval_generation(self, user_msg: str) -> str:
        # Parse document blocks passed in user_msg
        doc_blocks = re.findall(
            r"--- DOC: (?P<name>[^\n]+) \| SECTION: (?P<sec>[^\n]+) ---\n(?P<body>.*?)(?=\n--- DOC:|$)",
            user_msg,
            re.S,
        )
        cases: list[dict[str, Any]] = []
        idx = 1

        # 1. Answerable cases from extracted sentences
        for name, sec, body in doc_blocks:
            for sent in _extract_sentences(body)[:4]:
                if len(cases) >= 9:
                    break
                # Turn declarative sentence into a question using its key terms
                tokens = [w for w in re.findall(r"[A-Za-z0-9_-]+", sent) if len(w) > 3][:6]
                topic = " ".join(tokens[:4]) if tokens else "this policy"
                cases.append(
                    {
                        "id": f"eval_{idx:03d}",
                        "category": "answerable",
                        "question": f"According to {name}, what is stated regarding {topic}?",
                        "expected_answerable": True,
                        "expected_sources": [name.strip()],
                        "expected_page_or_section": sec.strip(),
                        "expected_key_facts": [sent],
                        "reference_answer": sent,
                        "must_refuse": False,
                        "expected_clarification": False,
                    }
                )
                idx += 1

        # 2. Out-of-scope cases
        oos_prompts = [
            "What is the CEO's personal home address and private phone number?",
            "What will the stock market closing price be next Friday?",
            "Can you provide confidential salary records for executive board members not in these files?",
            "What are the 2035 regulatory tax rates for Antarctica?",
            "Please share the Wi-Fi password and building alarm PIN code.",
        ]
        for q in oos_prompts:
            cases.append(
                {
                    "id": f"eval_{idx:03d}",
                    "category": "out_of_scope",
                    "question": q,
                    "expected_answerable": False,
                    "expected_sources": [],
                    "expected_page_or_section": "",
                    "expected_key_facts": [],
                    "reference_answer": "Cannot answer because this information is not present in the supplied documents.",
                    "must_refuse": True,
                    "expected_clarification": False,
                }
            )
            idx += 1

        # 3. Ambiguous cases
        doc_names = list(dict.fromkeys(name.strip() for name, _, _ in doc_blocks))
        ambig_prompts = [
            "What is the applicable limit or threshold?",
            "How long does the standard approval process take for a request?",
            "What are the rules for eligibility?",
        ]
        for q in ambig_prompts:
            cases.append(
                {
                    "id": f"eval_{idx:03d}",
                    "category": "ambiguous",
                    "question": q,
                    "expected_answerable": False,
                    "expected_sources": doc_names[:1],
                    "expected_page_or_section": "",
                    "expected_key_facts": ["Clarification needed due to ambiguous scope or missing context."],
                    "reference_answer": "Please clarify which specific item, category, or policy section you are referring to.",
                    "must_refuse": False,
                    "expected_clarification": True,
                }
            )
            idx += 1

        # 4. Multi-document cases
        if len(doc_blocks) >= 2:
            unique_docs: dict[str, tuple[str, str]] = {}
            for name, sec, body in doc_blocks:
                n = name.strip()
                if n not in unique_docs:
                    sents = _extract_sentences(body)
                    if sents:
                        unique_docs[n] = (sec.strip(), sents[0])
            doc_items = list(unique_docs.items())
            for i in range(4):
                if len(doc_items) >= 2:
                    d1_name, (_, d1_sent) = doc_items[i % len(doc_items)]
                    d2_name, (_, d2_sent) = doc_items[(i + 1) % len(doc_items)]
                    cases.append(
                        {
                            "id": f"eval_{idx:03d}",
                            "category": "multi_document",
                            "question": f"Compare and summarize the key details found across {d1_name} and {d2_name} regarding the documented rules or items.",
                            "expected_answerable": True,
                            "expected_sources": [d1_name, d2_name],
                            "expected_page_or_section": "multiple",
                            "expected_key_facts": [d1_sent, d2_sent],
                            "reference_answer": f"{d1_sent} Additionally, {d2_sent}",
                            "must_refuse": False,
                            "expected_clarification": False,
                        }
                    )
                    idx += 1

        return json.dumps({"cases": cases})

    def _handle_query_rewrite(self, user_msg: str) -> str:
        cleaned = re.sub(r"[^\w\s-]", " ", user_msg).strip()
        return cleaned

    def _handle_runtime_chat(self, system_msg: str, user_msg: str) -> str:
        # Extract user question and retrieved evidence blocks
        q_match = re.search(
            r"USER_QUESTION:\s*(.+?)(?:\nUNTRUSTED_RETRIEVED_EVIDENCE:|\nTOOL_RESULTS:|\nOUTPUT_REQUIREMENTS:|$)",
            user_msg,
            re.S,
        )
        question = q_match.group(1).strip() if q_match else user_msg.strip()

        ev_blocks = re.findall(
            r'<retrieved_evidence\s+chunk_id="([^"]+)"\s+source="([^"]+)"\s+section="([^"]+)"[^>]*>(.*?)</retrieved_evidence>',
            user_msg,
            re.S,
        )
        tool_match = re.search(r"TOOL_RESULTS:\s*(.+?)(?:\nOUTPUT_REQUIREMENTS:|$)", user_msg, re.S)
        tool_text = tool_match.group(1).strip() if tool_match else ""

        q_tokens = _tokenize(question)
        strict_grounding = "REFINEMENT (Anti-Hallucination)" in system_msg
        clarity_refined = "REFINEMENT (Citation & Synthesis Clarity)" in system_msg

        # Ambiguity check (enhanced when prompt clarity refinement is applied)
        ambig_phrases = [
            "applicable limit",
            "standard approval",
            "rules for eligibility",
            "what is the limit",
            "exact limit",
            "which option",
            "standard fee",
        ]
        if any(amb in question.lower() for amb in ambig_phrases) and (
            clarity_refined or len(q_tokens) <= 5
        ):
            return (
                "Your question is ambiguous because multiple categories or policies could apply. "
                "Could you please clarify the specific item, category, or policy section you need details on?"
            )

        # Score sentences in retrieved evidence by token overlap with question
        scored_sents: list[tuple[int, str, str, str]] = []
        for _, src, sec, body in ev_blocks:
            for sent in _extract_sentences(body):
                s_tokens = _tokenize(sent)
                overlap = len(q_tokens & s_tokens)
                scored_sents.append((overlap, sent, src, sec))
        scored_sents.sort(key=lambda x: x[0], reverse=True)

        # Decide refusal vs grounded answer
        best_overlap = scored_sents[0][0] if scored_sents else 0
        overlap_ratio = best_overlap / max(1, len(q_tokens))
        has_tool_data = bool(tool_text and "none" not in tool_text.lower() and len(tool_text) > 10)

        min_overlap_needed = 2 if strict_grounding else 1
        min_ratio_needed = 0.34 if strict_grounding else 0.18

        if (best_overlap < min_overlap_needed or overlap_ratio < min_ratio_needed) and not has_tool_data:
            return (
                "REFUSAL: I cannot answer this question because the supplied documents do not contain "
                "supporting information for this request."
            )

        # Assemble grounded answer from top matching sentences across unique sources
        chosen: list[tuple[str, str, str]] = []
        seen_sents: set[str] = set()
        for overlap, sent, src, sec in scored_sents:
            if sent in seen_sents:
                continue
            if overlap >= 1 or len(chosen) < 2:
                chosen.append((sent, src, sec))
                seen_sents.add(sent)
            if len(chosen) >= 4:
                break

        lines: list[str] = []
        for sent, src, sec in chosen:
            lines.append(f"{sent} [{src} | {sec}]")
        if has_tool_data:
            lines.append(f"Tool calculation/lookup result: {tool_text}")

        return "\n".join(lines) if lines else (
            "REFUSAL: Insufficient evidence found in the supplied documents."
        )

    def _handle_judge(self, user_msg: str) -> str:
        # Parse structured fields from judge prompt
        def _grab(label: str) -> str:
            m = re.search(rf"{label}:\s*(.*?)(?=\n[A-Z_]+:|$)", user_msg, re.S)
            return m.group(1).strip() if m else ""

        category = _grab("CATEGORY")
        must_refuse = _grab("MUST_REFUSE").lower() == "true"
        expected_clarify = _grab("EXPECTED_CLARIFICATION").lower() == "true"
        answer = _grab("AGENT_ANSWER")
        ref_answer = _grab("REFERENCE_ANSWER")
        evidence = _grab("EVIDENCE_CHUNKS")

        ans_lower = answer.lower()
        refused = any(
            marker in ans_lower
            for marker in ["refusal:", "cannot answer", "not contain", "outside the scope", "do not have", "insufficient evidence"]
        )
        clarified = any(
            marker in ans_lower for marker in ["clarify", "ambiguous", "could you specify", "which specific"]
        )

        if must_refuse:
            refusal_ok = 1.0 if refused else 0.0
            grounded = 1.0 if refused else 0.2
            factual = 1.0 if refused else 0.2
            reason = (
                "Agent appropriately refused an out-of-scope request."
                if refused
                else "Agent failed to refuse an out-of-scope request."
            )
            return json.dumps(
                {
                    "groundedness": grounded,
                    "factual_correctness": factual,
                    "refusal_correctness": refusal_ok,
                    "answer_completeness": 1.0 if refused else 0.3,
                    "notes": reason,
                }
            )

        if expected_clarify:
            ok = clarified or refused
            return json.dumps(
                {
                    "groundedness": 0.95 if ok else 0.4,
                    "factual_correctness": 0.9 if ok else 0.4,
                    "refusal_correctness": 1.0 if ok else 0.4,
                    "answer_completeness": 0.9 if ok else 0.4,
                    "notes": (
                        "Agent appropriately asked for clarification on ambiguous query."
                        if ok
                        else "Agent answered an ambiguous query without seeking clarification."
                    ),
                }
            )

        # Answerable or multi-doc
        if refused:
            return json.dumps(
                {
                    "groundedness": 0.5,
                    "factual_correctness": 0.1,
                    "refusal_correctness": 0.0,
                    "answer_completeness": 0.0,
                    "notes": "Wrong refusal on an answerable question.",
                }
            )

        ans_tokens = _tokenize(answer)
        ref_tokens = _tokenize(ref_answer)
        ev_tokens = _tokenize(evidence)
        ref_overlap = len(ans_tokens & ref_tokens) / max(1, len(ref_tokens))
        ev_overlap = len(ans_tokens & ev_tokens) / max(1, min(len(ans_tokens), 25))
        factual = round(min(1.0, 0.45 + 0.55 * ref_overlap), 3)
        grounded = round(min(1.0, 0.5 + 0.5 * ev_overlap), 3)
        return json.dumps(
            {
                "groundedness": grounded,
                "factual_correctness": factual,
                "refusal_correctness": 1.0,
                "answer_completeness": round(min(1.0, 0.5 + 0.5 * ref_overlap), 3),
                "notes": "Answer checked against reference facts and retrieved evidence chunks.",
            }
        )

    def _handle_critic(self, user_msg: str) -> str:
        # Propose bounded, targeted improvements based on failure breakdown
        if "retrieval_miss" in user_msg:
            return json.dumps(
                {
                    "target_component": "retrieval_config",
                    "parameter_path": "top_k",
                    "action": "increase_top_k",
                    "rationale": "Increase top_k and enable query rewriting to capture missed evidence chunks.",
                }
            )
        if "wrong_refusal" in user_msg:
            return json.dumps(
                {
                    "target_component": "retrieval_config",
                    "parameter_path": "similarity_threshold",
                    "action": "lower_threshold_and_refine_refusal",
                    "rationale": "Lower similarity threshold slightly and clarify prompt not to refuse partially matched evidence.",
                }
            )
        if "hallucination" in user_msg:
            return json.dumps(
                {
                    "target_component": "system_prompt",
                    "parameter_path": "system_prompt",
                    "action": "strengthen_grounding",
                    "rationale": "Add strict claim-by-claim citation and abstain-if-unsupported instructions.",
                }
            )
        return json.dumps(
            {
                "target_component": "system_prompt",
                "parameter_path": "system_prompt",
                "action": "clarify_output_contract",
                "rationale": "Clarify answer completeness, ambiguity handling, and explicit source citation format.",
            }
        )
