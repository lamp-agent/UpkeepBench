"""Check the withheld source bundle against the public commitment without executing it."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path


def commit(folder: Path):
    """Hash normalized UTF-8 sources, dependencies and audits. Never include downloaded wheels."""
    digest = sha256(b"UpkeepBench Watch reserve 1\0")
    names = ["reserve.py", "lock.json", "audit.json", "controls.json", "nonce.txt"]
    names.extend(f"h{index}.{ext}" for index in range(1, 5) for ext in ("py", "md"))
    for name in sorted(names):
        data = (folder / name).read_text(encoding="utf-8").encode()
        digest.update(name.encode() + b"\0")
        digest.update(len(data).to_bytes(8, "big"))
        digest.update(data)
    return digest.hexdigest()


def main():
    cmd = argparse.ArgumentParser(description=__doc__)
    cmd.add_argument("folder", type=Path)
    cmd.add_argument("--commitment", type=Path,
                     default=Path("studies/watch-v0.5/reserve.json"))
    args = cmd.parse_args()
    expected = json.loads(args.commitment.read_bytes())
    if commit(args.folder) != expected["sha256"]:
        raise SystemExit("The supplied bundle does not match the recorded commitment.")
    print("Verified the contents of the four-workflow reserve.")


if __name__ == "__main__":
    main()
