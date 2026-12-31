"""UpkeepBench public development harness."""
__version__ = "0.17.0.dev1"
# Paired and Timeline observation IDs include this original protocol tag.
LEGACY_PROTOCOL = "0.1.0.dev1"

__all__ = ["LEGACY_PROTOCOL", "Benchmark", "__version__"]


def __getattr__(name: str):
    if name == "Benchmark":
        from .sdk import Benchmark

        return Benchmark
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
