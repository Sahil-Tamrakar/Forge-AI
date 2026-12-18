"""Application configuration loaded from environment variables and defaults."""

from __future__ import annotations

from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Hardcoded architectural limits enforced in Python code
HARD_MAX_CLARIFICATION_QUESTIONS: int = 5
HARD_MAX_OPTIMIZATION_ITERATIONS: int = 3
HARD_MIN_EVAL_CASES: int = 20

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROMPTS_DIR = PROJECT_ROOT / "prompts"


class ForgeSettings(BaseSettings):
    """Typed runtime settings for ForgeAI."""

    model_config = SettingsConfigDict(
        env_file=(str(PROJECT_ROOT / ".env"), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Primary LLM provider
    forgeai_provider: str = Field(default="openai_compatible")
    forgeai_model: str = Field(default="gpt-4o-mini")

    # Optional independent Judge provider
    forgeai_judge_provider: str = Field(default="openai_compatible")
    forgeai_judge_model: str = Field(default="gpt-4o-mini")

    # Ollama
    ollama_base_url: str = Field(default="http://localhost:11434")

    # OpenAI-compatible
    openai_base_url: str = Field(default="https://api.openai.com/v1")
    openai_api_key: str = Field(default="", repr=False)

    # Embeddings & Vector store
    forgeai_embedding_backend: str = Field(default="auto")
    forgeai_embedding_model: str = Field(default="all-MiniLM-L6-v2")
    forgeai_vector_store: str = Field(default="chromadb")

    # Factory limits (clamped by hard architectural ceilings)
    forgeai_max_clarification_questions: int = Field(default=5)
    forgeai_max_optimization_iterations: int = Field(default=3)
    forgeai_min_eval_cases: int = Field(default=20)
    forgeai_llm_timeout_seconds: int = Field(default=90)
    forgeai_llm_max_retries: int = Field(default=2)

    # Storage
    forgeai_workspace_dir: Path = Field(default=PROJECT_ROOT / "workspace")
    forgeai_db_path: Path = Field(default=PROJECT_ROOT / "workspace" / "forgeai.db")

    @property
    def effective_max_clarification_questions(self) -> int:
        return min(
            max(1, self.forgeai_max_clarification_questions),
            HARD_MAX_CLARIFICATION_QUESTIONS,
        )

    @property
    def effective_max_optimization_iterations(self) -> int:
        return min(
            max(0, self.forgeai_max_optimization_iterations),
            HARD_MAX_OPTIMIZATION_ITERATIONS,
        )

    @property
    def effective_min_eval_cases(self) -> int:
        return max(HARD_MIN_EVAL_CASES, self.forgeai_min_eval_cases)

    @property
    def effective_judge_provider(self) -> str:
        return self.forgeai_judge_provider.strip() or self.forgeai_provider

    @property
    def effective_judge_model(self) -> str:
        return self.forgeai_judge_model.strip() or self.forgeai_model

    def ensure_dirs(self) -> None:
        self.forgeai_workspace_dir.mkdir(parents=True, exist_ok=True)
        self.forgeai_db_path.parent.mkdir(parents=True, exist_ok=True)


def get_settings(**overrides: object) -> ForgeSettings:
    settings = ForgeSettings(**overrides)
    settings.ensure_dirs()
    return settings
