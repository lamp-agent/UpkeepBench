"""Offline regression checks for paired agent runs."""

from .adapters import as_run, compare_files, compare_runs
from .core import Case, Run, Step, pair_runs

__all__ = ["Case", "Run", "Step", "as_run", "compare_files", "compare_runs", "pair_runs"]
