"""Interactive responsive TUI package for fvLab (lazy-imports Textual so tui.state stays zero-dep)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .app import FvLabApp

__all__ = ["FvLabApp", "run_tui"]


def run_tui(initial_lab: str | None = None) -> int:
    from .app import run_tui as _run_tui

    return _run_tui(initial_lab=initial_lab)


def __getattr__(name: str) -> Any:
    if name == "FvLabApp":
        from .app import FvLabApp

        return FvLabApp
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
