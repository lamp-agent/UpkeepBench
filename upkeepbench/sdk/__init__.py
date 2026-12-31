"""Public Python API for trusted integrations."""

from .core import Benchmark, available
from .transport import AgentError

__all__ = ["AgentError", "Benchmark", "available", "main"]


def main(argv=None):
    """Run the SDK subcommands, returning a process exit code."""
    from .__main__ import main as cli

    return cli(argv)
