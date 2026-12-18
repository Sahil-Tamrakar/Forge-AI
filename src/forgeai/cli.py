"""ForgeAI CLI for intake interview, autonomous pipeline execution, and generic agent chat."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from forgeai.config import get_settings
from forgeai.pipeline import ForgePipeline
from forgeai.providers.factory import create_provider
from forgeai.runtime.runner import AgentRuntime
from forgeai.schemas import ClarificationAnswer, ClarificationQuestion

app = typer.Typer(name="forgeai", help="ForgeAI — The Agent That Builds Agents")
console = Console()


def _interactive_answers(questions: list[ClarificationQuestion]) -> list[ClarificationAnswer]:
    answers: list[ClarificationAnswer] = []
    console.print(Panel("ForgeAI Intake Interview (up to 5 questions)", style="cyan"))
    for idx, q in enumerate(questions, start=1):
        console.print(f"\n[bold]Q{idx}. {q.question}[/bold]")
        console.print(f"[dim]Why asked: {q.reason}[/dim]")
        if q.suggested_options:
            console.print(f"[dim]Options: {', '.join(q.suggested_options)}[/dim]")
        ans = typer.prompt("Your answer (or press Enter to skip)", default="", show_default=False)
        if ans.strip():
            answers.append(
                ClarificationAnswer(question_id=q.id, question=q.question, answer=ans.strip())
            )
    return answers


@app.command("run-pipeline")
def run_pipeline(
    brief: str = typer.Option(..., "--brief", "-b", help="One-paragraph brief or path to brief.md"),
    docs: Path = typer.Option(..., "--docs", "-d", help="Path to documents folder"),
    project_id: Optional[str] = typer.Option(None, "--project-id", "-p", help="Project identifier"),
    provider: Optional[str] = typer.Option(None, "--provider", help="ollama | openai_compatible | mock"),
    model: Optional[str] = typer.Option(None, "--model", help="Model name"),
    interactive: bool = typer.Option(False, "--interactive", help="Run interactive intake Q&A"),
    export_dir: Optional[Path] = typer.Option(None, "--export-dir", help="Export final artifact bundle"),
) -> None:
    """Execute the complete ForgeAI pipeline on a brief and document folder."""
    brief_path = Path(brief)
    brief_text = brief_path.read_text(encoding="utf-8").strip() if brief_path.exists() else brief

    overrides: dict[str, object] = {}
    if provider:
        overrides["forgeai_provider"] = provider
    if model:
        overrides["forgeai_model"] = model
    settings = get_settings(**overrides)

    pipeline = ForgePipeline(settings=settings)
    cb = _interactive_answers if interactive else None

    console.print(f"[bold green]Starting ForgeAI pipeline[/bold green] (provider={settings.forgeai_provider}, model={settings.forgeai_model})")
    design, cases, meta, opt = pipeline.run_full_pipeline(
        brief=brief_text,
        docs_dir=docs,
        project_id=project_id,
        answers_callback=cb,
        reproduce_command=f"forgeai run-pipeline --brief \"{brief}\" --docs \"{docs}\" --provider {settings.forgeai_provider} --model {settings.forgeai_model}",
        export_dir=export_dir,
    )

    table = Table(title=f"ForgeAI Run Complete — {design.agent_definition.identity.name}")
    table.add_column("Metric")
    table.add_column("Value")
    table.add_row("Project ID", design.project_id)
    table.add_row("Provider Mode", opt.final_scorecard.provider_mode)
    table.add_row("Eval Cases", str(meta.total_cases))
    table.add_row("Baseline Score", f"{opt.baseline_scorecard.overall_score:.4f}")
    table.add_row("Final Score", f"{opt.final_scorecard.overall_score:.4f}")
    table.add_row("Iterations Run (Max 3)", str(opt.total_iterations_run))
    table.add_row("Selected Tools", ", ".join(opt.best_agent_definition.selected_tools) or "None")
    table.add_row("Artifacts Dir", str(design.project_dir))
    console.print(table)


@app.command("chat")
def chat_runner(
    agent: Path = typer.Option(..., "--agent", "-a", help="Path to agent_definition.json"),
    docs: Path = typer.Option(..., "--docs", "-d", help="Path to authorized documents folder"),
    provider: Optional[str] = typer.Option(None, "--provider", help="ollama | openai_compatible | mock"),
    model: Optional[str] = typer.Option(None, "--model", help="Model name"),
    question: Optional[str] = typer.Option(None, "--question", "-q", help="Single non-interactive question"),
) -> None:
    """Generic chat runner loading any ForgeAI agent_definition.json."""
    overrides: dict[str, object] = {}
    if provider:
        overrides["forgeai_provider"] = provider
    if model:
        overrides["forgeai_model"] = model
    settings = get_settings(**overrides)
    llm = create_provider(settings, role="agent")

    runtime = AgentRuntime.from_definition_file(
        definition_path=agent,
        docs_dir=docs,
        provider=llm,
        embedding_backend_pref=settings.forgeai_embedding_backend,
    )
    console.print(
        Panel(
            f"Loaded [bold]{runtime.definition.identity.name}[/bold] (v{runtime.definition.identity.version})\n"
            f"Tools: {', '.join(runtime.definition.selected_tools) or 'None'}\n"
            f"Mode: {'mock' if llm.is_mock else 'real'} ({llm.model_name})",
            title="ForgeAI Generic Chat Runner",
        )
    )

    if question:
        resp = runtime.ask(question)
        console.print(resp.answer)
        if resp.citations:
            console.print("[dim]Citations:[/dim]", [f"{c.filename} | {c.page_or_section}" for c in resp.citations])
        return

    history: list[dict[str, str]] = []
    while True:
        user_q = typer.prompt("\nYou (type 'exit' to quit)")
        if user_q.strip().lower() in {"exit", "quit"}:
            break
        resp = runtime.ask(user_q, history=history)
        history.append({"role": "user", "content": user_q})
        history.append({"role": "assistant", "content": resp.answer})
        console.print(f"\n[bold cyan]Assistant:[/bold cyan] {resp.answer}")
        if resp.tool_calls:
            console.print(
                "[dim]Tools called:[/dim]",
                json.dumps([t.model_dump() for t in resp.tool_calls], default=str),
            )
        if resp.citations:
            console.print(
                "[dim]Citations:[/dim]",
                [f"{c.filename} | {c.page_or_section}" for c in resp.citations],
            )


if __name__ == "__main__":
    app()
