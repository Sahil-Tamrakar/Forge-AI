"""Execute both mandatory ForgeAI demonstrations and commit complete artifact bundles."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from forgeai.config import get_settings
from forgeai.pipeline import ForgePipeline
from forgeai.runtime.runner import AgentRuntime
from forgeai.providers.factory import create_provider

HR_BRIEF = (
    "Build an assistant for shore staff that answers questions about HR policies, "
    "employee leave, attendance, reimbursements, and benefits. It must use only the "
    "supplied company HR documents and refuse unsupported HR questions."
)

PROCUREMENT_BRIEF = (
    "Build an assistant that helps procurement staff find ship spare parts, check stock "
    "information, compare suppliers, and calculate purchase totals using the supplied "
    "catalogue and supplier documents."
)


def run_demo(
    demo_name: str,
    brief: str,
    provider_name: str,
    model_name: str,
    judge_model: str,
    sample_questions: list[str],
    pre_answers: dict[str, str],
) -> None:
    demo_dir = ROOT / "demo_runs" / demo_name
    docs_dir = demo_dir / "documents"

    overrides: dict[str, object] = {
        "forgeai_provider": provider_name,
        "forgeai_model": model_name,
    }
    if judge_model:
        overrides["forgeai_judge_model"] = judge_model
    settings = get_settings(**overrides)
    pipeline = ForgePipeline(settings=settings)

    repro_cmd = (
        f"python scripts/run_demos.py --provider {provider_name} --model {model_name}"
        + (f" --judge-model {judge_model}" if judge_model else "")
    )
    design, cases, meta, opt = pipeline.run_full_pipeline(
        brief=brief,
        docs_dir=docs_dir,
        project_id=demo_name,
        pre_supplied_answers=pre_answers,
        reproduce_command=repro_cmd,
        export_dir=demo_dir,
    )

    # Run generic chat runner examples using the final best agent definition
    llm = create_provider(settings, role="agent")
    runtime = AgentRuntime.from_definition_file(
        definition_path=demo_dir / "agent_definition.json",
        docs_dir=docs_dir,
        provider=llm,
        embedding_backend_pref=settings.forgeai_embedding_backend,
    )
    chat_examples = []
    for q in sample_questions:
        resp = runtime.ask(q)
        chat_examples.append(
            {
                "question": q,
                "answer": resp.answer,
                "refused": resp.refused,
                "provider_mode": resp.provider_mode,
                "model_used": resp.model_used,
                "tool_calls": [t.model_dump() for t in resp.tool_calls],
                "citations": [
                    {"filename": c.filename, "section": c.page_or_section}
                    for c in resp.citations
                ],
            }
        )
    (demo_dir / "chat_examples.json").write_text(
        json.dumps(chat_examples, indent=2), encoding="utf-8"
    )
    print(
        f"[{demo_name}] mode={opt.final_scorecard.provider_mode} "
        f"cases={meta.total_cases} baseline={opt.baseline_scorecard.overall_score:.4f} "
        f"final={opt.final_scorecard.overall_score:.4f} iters={opt.total_iterations_run} "
        f"tools={opt.best_agent_definition.selected_tools}"
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", default="mock", choices=["mock", "ollama", "openai_compatible"])
    parser.add_argument("--model", default="deterministic-mock-v1")
    parser.add_argument("--judge-model", default="")
    args = parser.parse_args()

    # Ensure documents exist
    from scripts.generate_demo_documents import (
        generate_hr_demo_docs,
        generate_procurement_demo_docs,
    )

    generate_hr_demo_docs(ROOT / "demo_runs" / "hr_policy_assistant" / "documents")
    generate_procurement_demo_docs(ROOT / "demo_runs" / "ship_spares_procurement" / "documents")

    run_demo(
        demo_name="hr_policy_assistant",
        brief=HR_BRIEF,
        provider_name=args.provider,
        model_name=args.model,
        judge_model=args.judge_model,
        pre_answers={
            "q1": "Full-time shore office staff.",
            "q2": "Professional, concise, and strictly policy-grounded with citations.",
            "q3": "Refuse any HR or non-HR question absent from the supplied documents.",
        },
        sample_questions=[
            "How many days of paid annual leave do full-time shore staff accrue, and how many can carry over?",
            "What is the domestic and international travel per diem, and when is Finance Director approval required?",
            "What is the retirement savings match and wellness stipend for shore employees?",
            "What is the CEO's personal phone number and executive bonus payout?",
        ],
    )

    run_demo(
        demo_name="ship_spares_procurement",
        brief=PROCUREMENT_BRIEF,
        provider_name=args.provider,
        model_name=args.model,
        judge_model=args.judge_model,
        pre_answers={
            "q1": "Marine procurement officers and fleet superintendents.",
            "q2": "Concise, structured tables/numbers with exact SKU and supplier citations.",
            "q3": "Refuse unsupported supplier claims or parts not in the catalogue.",
        },
        sample_questions=[
            "What is the stock quantity and unit price for SP-1001 Main Engine Fuel Injector Nozzle?",
            "Calculate the total cost for ordering 10 units of SP-1001 before and after Nordic Marine's 5% volume discount.",
            "Compare the warranty and freight terms between Nordic Marine Spares AB and Pacific Marine Parts Pte Ltd.",
            "What is the stock price of steel futures in 2032?",
        ],
    )


if __name__ == "__main__":
    main()
