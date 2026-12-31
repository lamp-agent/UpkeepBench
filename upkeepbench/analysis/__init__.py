"""Summarize matched outcomes without treating related runs as independent sources."""

from .paired import Pair, analyze

__all__ = ["Pair", "analyze"]
