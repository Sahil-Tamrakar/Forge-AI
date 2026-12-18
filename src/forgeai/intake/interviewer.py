"""Intake Interviewer: inspects documents first and asks <= 5 context-aware clarification questions."""

from __future__ import annotations

import re
from typing import Callable

from forgeai.config import HARD_MAX_CLARIFICATION_QUESTIONS
from forgeai.prompts_loader import load_prompt
from forgeai.providers.base import LLMProvider
from forgeai.schemas import (
    ClarificationAnswer,
    ClarificationQuestion,
    CorpusSummary,
    IntakeSession,
)


def extract_candidate_topics(brief: str) -> list[str]:
    """Extract distinct required topics/capabilities from a natural-language brief."""
    # Remove meta-instruction framing so only substantive subject phrases remain
    cleaned = re.sub(
        r"\b(build|create|i need|an assistant|assistant|that helps|that answers|answers questions about|"
        r"helps \w+ staff|for \w+ staff|using the supplied|supplied company|supplied|documents|document|"
        r"it must use only|must use only|and refuse|must refuse|refuse unsupported \w+ questions|"
        r"unsupported \w+ questions|catalogue and supplier)\b",
        ",",
        brief,
        flags=re.IGNORECASE,
    )
    raw_parts = re.split(r"[,.;\n]+|\band\b", cleaned, flags=re.IGNORECASE)
    ignore = {"only", "also", "staff", "questions", "answers", "using", "about", "that", "for", "with"}
    topics: list[str] = []
    seen: set[str] = set()
    for part in raw_parts:
        phrase = re.sub(r"\s+", " ", part).strip(" :-")
        words = [w for w in phrase.split() if w.lower() not in {"the", "a", "an", "to", "of", "in"}]
        if 1 <= len(words) <= 6 and len(phrase) >= 4:
            key = phrase.lower()
            if key not in seen and key not in ignore:
                seen.add(key)
                topics.append(phrase)
    return topics[:10] if topics else [brief.strip()[:80]]


class IntakeInterviewer:
    """Generates up to 5 meaningful clarification questions after inspecting the documents."""

    def __init__(self, provider: LLMProvider, max_questions: int = 5) -> None:
        self.provider = provider
        self.max_questions = min(max(1, max_questions), HARD_MAX_CLARIFICATION_QUESTIONS)

    def generate_questions(
        self,
        brief: str,
        corpus: CorpusSummary,
    ) -> list[ClarificationQuestion]:
        doc_overview = "\n".join(
            f"- {d.filename} ({d.file_type}, {d.num_pages} sections/pages): headers={d.headers[:6]} | preview={d.summary[:160]}"
            for d in corpus.documents
        )
        prompt_tpl = load_prompt("intake/clarification_questions.md")
        user_content = (
            f"BRIEF: {brief}\n"
            f"DOCUMENTS:\n{doc_overview}\n"
            f"Ask at most {self.max_questions} necessary questions. Return JSON."
        )
        raw = self.provider.generate_json(
            messages=[
                {"role": "system", "content": prompt_tpl},
                {"role": "user", "content": user_content},
            ],
            temperature=0.1,
        )
        items = raw.get("questions", []) if isinstance(raw, dict) else []
        questions: list[ClarificationQuestion] = []
        brief_lower = brief.lower()
        for idx, item in enumerate(items[: self.max_questions], start=1):
            if not isinstance(item, dict) or not item.get("question"):
                continue
            q_text = str(item["question"]).strip()
            # Filter out questions clearly already answered in the brief
            if "audience" in q_text.lower() and any(
                w in brief_lower for w in ["shore staff", "procurement staff", "engineers", "employees"]
            ):
                continue
            questions.append(
                ClarificationQuestion(
                    id=str(item.get("id") or f"q{idx}"),
                    question=q_text,
                    reason=str(item.get("reason") or "Clarifies operational requirement."),
                    suggested_options=[str(o) for o in item.get("suggested_options", [])[:4]],
                )
            )
        return questions[: self.max_questions]

    def run_session(
        self,
        brief: str,
        corpus: CorpusSummary,
        answers_callback: Callable[[list[ClarificationQuestion]], list[ClarificationAnswer]] | None = None,
        pre_supplied_answers: dict[str, str] | None = None,
    ) -> IntakeSession:
        questions = self.generate_questions(brief, corpus)
        if not questions:
            return IntakeSession(
                brief=brief,
                questions=[],
                answers=[],
                skipped_reason="Brief and document inspection already cover key operational parameters.",
            )

        answers: list[ClarificationAnswer] = []
        if pre_supplied_answers is not None:
            for q in questions:
                ans_text = pre_supplied_answers.get(q.id, "").strip()
                if ans_text:
                    answers.append(
                        ClarificationAnswer(question_id=q.id, question=q.question, answer=ans_text)
                    )
        elif answers_callback is not None:
            answers = answers_callback(questions)

        return IntakeSession(brief=brief, questions=questions, answers=answers)
