"""Resume local Nanobot invoice collection from an exact, ordered reply prefix."""

from __future__ import annotations

import argparse
import sqlite3
import subprocess
import sys
from contextlib import closing, contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from upkeepbench.incidents.study import save
from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import canonical, parse
from upkeepbench.native.nanobot import assets, contract, panel, providers, study
from upkeepbench.native.nanobot.runtime import Native


class Journal:
    """Reuse each completed call at its original position only, including invalid replies."""

    def __init__(self, work, provider, device):
        self.work = work
        self.provider = provider
        self.header = {
            "schema": "upkeepbench.invoice-prefix/2",
            "protocol": study.checked(),
            "provider": provider.who,
            "device": device,
        }
        work.mkdir(parents=True, exist_ok=True)
        marker = work / "identity.json"
        self.db = work / "progress.sqlite"
        if not marker.exists() and any(p != self.db for p in work.iterdir()):
            raise ValueError("unidentified work directory")
        with self._writer() as db:
            if not marker.exists():
                db.execute("CREATE TABLE tip (size INTEGER, digest TEXT)")
                db.execute("INSERT INTO tip VALUES (0, ?)", (hash_value(self.header),))
                save(marker, self.header)
            self.rows = self._load(db)
        self.index = 0

    @contextmanager
    def _writer(self):
        # Hold one cross-process writer across the request and checkpoint.
        try:
            with closing(sqlite3.connect(self.db, timeout=0)) as db:
                db.execute("BEGIN IMMEDIATE")
                yield db
                db.commit()
        except sqlite3.Error as exc:
            raise ValueError(
                "invoice progress unavailable or another writer is active"
            ) from exc

    def _load(self, db):
        marker = self.work / "identity.json"
        if canonical(parse(marker.read_bytes())) != canonical(self.header):
            raise ValueError("invoice protocol, model, build or device changed")
        metadata = {marker.name, self.db.name, self.db.name + "-journal"}
        names = {p.name for p in self.work.iterdir()} - metadata
        if names != {f"{i:06}.json" for i in range(len(names))}:
            raise ValueError("invoice replies must form a continuous prefix")
        rows = []
        previous = hash_value(self.header)
        for i in range(len(names)):
            item = parse((self.work / f"{i:06}.json").read_bytes())
            if (
                not isinstance(item, dict)
                or set(item) != {"request", "record", "digest"}
                or item["digest"]
                != hash_value([i, previous, item["request"], item["record"]])
            ):
                raise ValueError(f"damaged invoice reply {i}")
            previous = item["digest"]
            rows.append(item)
        if db.execute("SELECT size,digest FROM tip").fetchall() != [
            (len(rows), previous)
        ]:
            raise ValueError("invoice progress differs from the recorded prefix")
        return rows

    def __call__(self, view):
        i = self.index
        request = hash_value(contract.request(view))
        if i == len(self.rows):
            with self._writer() as db:
                if canonical(self._load(db)) != canonical(self.rows):
                    raise ValueError("another writer updated the invoice prefix")
                previous = self.rows[-1]["digest"] if i else hash_value(self.header)
                record = self.provider(view)
                row = {
                    "request": request,
                    "record": record,
                    "digest": hash_value([i, previous, request, record]),
                }
                save(self.work / f"{i:06}.json", row)
                db.execute("UPDATE tip SET size=?,digest=?", (i + 1, row["digest"]))
            self.rows.append(row)
        item = self.rows[i]
        if item["request"] != request:
            raise ValueError(f"invoice request changed at position {i}")
        self.index += 1
        return item["record"]

    def verify(self, doc=None):
        with self._writer() as db:
            if self.index != len(self.rows) or canonical(self.rows) != canonical(
                self._load(db)
            ):
                raise ValueError("trailing or changed invoice records")
        if doc is not None:
            calls = []
            for opening in panel.OPENINGS:
                tags = [opening] + [
                    f"{opening}/{b}/{s}"
                    for b in panel.BRANCHES
                    for s in ("resume", "fresh")
                ]
                for tag in tags:
                    calls.extend(doc["turns"][tag]["calls"])
            saved = [{k: r[k] for k in ("request", "record")} for r in self.rows]
            if canonical(calls) != canonical(saved):
                raise ValueError("reported invoice responses differ from the journal")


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
