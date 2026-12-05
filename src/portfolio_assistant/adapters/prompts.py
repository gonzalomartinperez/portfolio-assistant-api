"""Load the git-versioned prompt files and verify them against prompts.lock."""

from functools import cache
from importlib.resources import files
from types import MappingProxyType
from typing import TYPE_CHECKING

from portfolio_assistant.domain.prompts import PromptSpec, verify_lock

if TYPE_CHECKING:
    from collections.abc import Mapping
    from importlib.resources.abc import Traversable

LOCK = "prompts.lock"


def prompt_files(root: Traversable) -> dict[str, bytes]:
    """Read the Markdown prompt files in a directory by name."""
    return {item.name: item.read_bytes() for item in root.iterdir() if item.name.endswith(".md")}


def load_prompts(root: Traversable | None = None) -> dict[str, PromptSpec]:
    """Load prompts from a directory and verify them against the lock file."""
    root = root or files("portfolio_assistant") / "prompts"
    return verify_lock(prompt_files(root), (root / LOCK).read_text(encoding="utf-8"))


@cache
def default_prompts() -> Mapping[str, PromptSpec]:
    """Return the packaged prompts, loaded once and read-only."""
    return MappingProxyType(load_prompts())
