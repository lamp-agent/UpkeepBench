"""Resume local Nanobot invoice collection from an exact, ordered reply prefix."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.reply_log import ReplyLog
from upkeepbench.incidents.study import save
from upkeepbench.lab.catalog import hash_value
from upkeepbench.native.nanobot import assets, contract, panel, providers, study
from upkeepbench.native.nanobot.runtime import Native


class Journal(ReplyLog):
    """Retain the original local provider and Nanobot decision format."""

    def __init__(self, work, provider, device):
        self.provider = provider
        super().__init__(
            work,
            {
                "schema": "upkeepbench.invoice-prefix/2",
                "protocol": study.checked(),
                "provider": provider.who,
                "device": device,
            },
        )

    def __call__(self, view):
        return self.take(
            hash_value(contract.request(view)), lambda: self.provider(view)
        )

    def verify(self, doc=None):
        if doc is None:
            return super().verify()
        calls = []
        for opening in panel.OPENINGS:
            tags = [opening] + [
                f"{opening}/{b}/{s}"
                for b in panel.BRANCHES
                for s in ("resume", "fresh")
            ]
            for tag in tags:
                calls.extend(doc["turns"][tag]["calls"])
        super().verify(calls)


def collect(*, checkout, python, tokenizer, weights, port, work, device, out):
    if out.exists():
        raise FileExistsError(out)
    if out.resolve().is_relative_to(work.resolve()):
        raise ValueError("place the result outside the work directory")
    study.checked()
    provider = providers.Local(weights, port)
    providers.check_identity(provider.who)
    with Native(checkout, python, tokenizer) as engine:
        ledger = Journal(work, provider, device)
        result = panel.panel(provider.who, execute=engine, actor=ledger)
        if provider.identity() != ledger.header["provider"]:
            raise ValueError("local model changed during collection")
        doc = {
            "protocol": study.checked(),
            "provider": provider.who,
            "runtime": engine.runtime,
            **result,
        }
    study.inspect(doc)
    ledger.verify(doc)
    save(out, doc)
    return doc


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("checkout", "python", "weights", "work", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--tokenizer", type=Path, default=assets.DEFAULT_TOKENIZER)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument(
        "--device", choices=("cpu", "cuda", "metal", "other"), required=True
    )
    args = parser.parse_args(argv)
    try:
        doc = collect(**vars(args))
        counts = doc["counts"]
        print(
            f"{counts['provider_calls']} replies, {counts['passed']}/4 invoice paths passed"
        )
    except (
        OSError,
        ValueError,
        TypeError,
        RuntimeError,
        KeyError,
        IndexError,
        subprocess.SubprocessError,
    ) as exc:
        print(f"invoice collection: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
