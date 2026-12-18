"""Utility to load versioned prompt templates from the repository prompts/ directory."""

from __future__ import annotations

from pathlib import Path
from forgeai.config import PROMPTS_DIR


def load_prompt(relative_path: str) -> str:
    path = PROMPTS_DIR / relative_path
    if not path.exists():
        raise FileNotFoundError(f"Prompt template not found: {path}")
    return path.read_text(encoding="utf-8")
