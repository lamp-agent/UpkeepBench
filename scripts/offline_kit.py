"""Bundle a verified source tree and one matching wheel for an offline reproduction."""

from __future__ import annotations

import argparse
import base64
import csv
import io
import sys
import zlib
from email.parser import BytesHeaderParser
from hashlib import sha256
from pathlib import Path
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from upkeepbench.lab.guest import parse
from upkeepbench.release import inventory

LOCK = "upkeepbench/" + inventory.LOCKNAME


def _bytes(name, data):
    return (
        data if Path(name).suffix in inventory.BINARY else data.replace(b"\r\n", b"\n")
    )


def source_files(root):
    """Take only the files named in the checked inventory, including dotfiles."""
    checked = inventory.check(source=root)
    raw = _bytes(LOCK, (root / LOCK).read_bytes())
    lock = parse(raw)
    if (
        lock != inventory._read(root / LOCK)
        or lock["release_id"] != checked["release_id"]
    ):
        raise ValueError("inventory changed during collection")
    expected = {
        **lock["public"],
        **{"upkeepbench/" + k: v for k, v in lock["package"].items()},
    }
    files = {LOCK: raw}
    for name, digest in expected.items():
        data = _bytes(name, (root / name).read_bytes())
        if sha256(data).hexdigest() != digest:
            raise ValueError(f"source changed during collection: {name}")
        files[name] = data
    return lock, files


def _members(archive, names):
    actual = archive.namelist()
    if len(actual) != len(names) or set(actual) != set(names):
        raise ValueError("unexpected, missing or repeated archive member")


def _check_record(archive, record):
    rows = csv.reader(io.StringIO(archive.read(record).decode("utf8")))
    seen = set()
    for name, digest, size in rows:
        if name in seen:
            raise ValueError("repeated wheel record")
        seen.add(name)
        expected = ("", "")
        if name != record:
            data = archive.read(name)
            encoded = (
                base64.urlsafe_b64encode(sha256(data).digest()).decode().rstrip("=")
            )
            expected = ("sha256=" + encoded, str(len(data)))
        if (digest, size) != expected:
            raise ValueError(f"wrong wheel record for {name}")
    if seen != set(archive.namelist()):
        raise ValueError("incomplete wheel record")


def wheel_name(lock):
    return f"upkeepbench-{lock['package_version']}-py3-none-any.whl"


def check_wheel(data, lock, source):
    """Check the payload and metadata produced by the project's setuptools build."""
    version = lock["package_version"]
    info = f"upkeepbench-{version}.dist-info/"
    metadata = (
        "licenses/LICENSE",
        "METADATA",
        "WHEEL",
        "entry_points.txt",
        "top_level.txt",
        "RECORD",
    )
    package = {"upkeepbench/" + name for name in lock["package"]} | {LOCK}
    with ZipFile(io.BytesIO(data)) as wheel:
        _members(wheel, package | {info + name for name in metadata})
        for name in package:
            if _bytes(name, wheel.read(name)) != source[name]:
                raise ValueError(f"wheel differs from source: {name}")
        headers = BytesHeaderParser().parsebytes(wheel.read(info + "METADATA"))
        if (
            headers.get_all("Name") != ["upkeepbench"]
            or headers.get_all("Version") != [version]
            or "Requires-Dist" in headers
        ):
            raise ValueError("different wheel metadata")
        for name, expected in {
            "entry_points.txt": b"[console_scripts]\nupkeepbench = upkeepbench.__main__:main",
            "top_level.txt": b"upkeepbench",
            "licenses/LICENSE": source["LICENSE"],
        }.items():
            if _bytes(name, wheel.read(info + name)).strip() != expected.strip():
                raise ValueError(f"different wheel {name}")
        _check_record(wheel, info + "RECORD")


def _start(lock, digest):
    wheel = wheel_name(lock)
    return rf"""# UpkeepBench {lock["package_version"]}

[English](src/README.md) · [中文](src/README.zh-CN.md) · [PDF](src/docs/paper/upkeepbench.pdf) · [Model results](src/docs/paper/local-models.md)

Open the examples in a browser after extracting the whole archive. They work offline.

| English | 中文 |
| --- | --- |
| [Recurring orders](src/examples/orders.html) | [订单对照](src/examples/orders.zh-CN.html) |
| [Shared invoices](src/examples/invoices.html) | [发票归档](src/examples/invoices.zh-CN.html) |
| [Weekly reports](src/examples/weekly.html) | [每周走访报告](src/examples/weekly.zh-CN.html) |

## Offline reproduction · 离线复验

Use Python 3.10 or later with SQLite, venv and pip in this directory. Run one of the following blocks.
在解压后的本目录选择一组命令。请使用带 SQLite、venv 和 pip 的 Python 3.10 或更高版本。

### Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -I -m pip install --no-index --no-deps .\{wheel}
.\.venv\Scripts\python.exe -I -m upkeepbench.release check --source src
.\.venv\Scripts\python.exe -I -m upkeepbench.reproduction run --out receipt.json
.\.venv\Scripts\python.exe -I -m upkeepbench.reproduction verify receipt.json
```

### Linux / macOS

```sh
python3 -m venv .venv
.venv/bin/python -I -m pip install --no-index --no-deps ./{wheel}
.venv/bin/python -I -m upkeepbench.release check --source src
.venv/bin/python -I -m upkeepbench.reproduction run --out receipt.json
.venv/bin/python -I -m upkeepbench.reproduction verify receipt.json
```

Check the [expected outcomes](src/docs/REPRODUCTION.md) and review your local receipt before sharing it.
请对照[预期结果](src/docs/REPRODUCTION.zh-CN.md)，分享前先审阅本地生成的收据。

## Explore two more cases · 逐步查看两项实验

Start at the top of the extracted directory with Python 3.10 or later. Use `python3` if necessary. Choose new output paths.
在解压后的根目录执行以下命令。两项复验都只需 Python 标准库。请使用新的输出路径，必要时把 `python` 换成 `python3`。

```sh
cd src
python -I scripts/weekly_changes.py --check --html ../changes
python -I scripts/relay_27b.py --check --html ../relay.html
cd ..
```

- Open `changes/weekly-changes.html` to compare four replays with later decisions held fixed. [Weekly notes](src/docs/JOINT-PILOT.md)
- 打开 `changes/weekly-changes.zh-CN.html`，比较后续动作相同时，两处改动怎样影响投递。[周报分析](src/docs/JOINT-PILOT.zh-CN.md)
- Open `relay.html` for the Chinese viewer of two services across 100 days. [Study guide](src/studies/relay-v0.11/README.md)
- 打开 `relay.html`，对照保留和清空便笺时的交接记录。[双服务交接](src/docs/RELAY.zh-CN.md)

## Optional handoff rehearsal · 可选交接演练

Use the same virtual environment. The [rehearsal](src/docs/RELEASE.md) succeeds when the release check still reports missing evidence.
使用相同的虚拟环境。[演练](src/docs/RELEASE.zh-CN.md)成功时，发布检查仍会列出缺少的外部材料。

- Windows · `.\.venv\Scripts\python.exe -I src\scripts\rehearse_handoff.py --receipt receipt.json`
- Linux / macOS · `.venv/bin/python -I src/scripts/rehearse_handoff.py --receipt receipt.json`

## Identifiers · 标识

- Protocol `{lock["protocol_id"]}`
- Distribution `{lock["release_id"]}`
- Wheel SHA-256 `{digest}`
""".encode()


def contents(lock, source, wheel):
    check_wheel(wheel, lock, source)
    files = {"src/" + k: v for k, v in source.items()}
    files[wheel_name(lock)] = wheel
    files["START.md"] = _start(lock, sha256(wheel).hexdigest())
    files["SHA256SUMS"] = "".join(
        f"{sha256(files[k]).hexdigest()}  {k}\n" for k in sorted(files)
    ).encode("utf8")
    return files


def folder(lock):
    return f"UpkeepBench-{lock['package_version']}-{lock['release_id'][:9]}"


def verify(blob, lock, source):
    prefix = folder(lock) + "/"
    with ZipFile(io.BytesIO(blob)) as archive:
        expected = contents(lock, source, archive.read(prefix + wheel_name(lock)))
        _members(archive, {prefix + k for k in expected})
        for key, value in expected.items():
            if archive.read(prefix + key) != value:
                raise ValueError(f"different content for {key}")
    return sha256(blob).hexdigest()


def build(wheels, destination, lock, source):
    paths = list(wheels.glob("*.whl"))
    if len(paths) != 1 or paths[0].name != wheel_name(lock) or paths[0].is_symlink():
        raise ValueError("use a directory with one matching UpkeepBench wheel")
    name = folder(lock)
    out = destination / (name + ".zip")
    checksum = out.with_suffix(".zip.sha256")
    if out.exists() or checksum.exists():
        raise FileExistsError("use a fresh output directory")
    data = contents(lock, source, paths[0].read_bytes())
    buffer = io.BytesIO()
    with ZipFile(buffer, "w") as archive:
        for key in sorted(data):
            item = ZipInfo(name + "/" + key)
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            archive.writestr(
                item, data[key], compress_type=ZIP_DEFLATED, compresslevel=6
            )
    blob = buffer.getvalue()
    digest = verify(blob, lock, source)
    destination.mkdir(exist_ok=True, parents=True)
    with out.open("xb") as handle:
        handle.write(blob)
    with checksum.open("x", encoding="ascii", newline="\n") as handle:
        handle.write(f"{digest}  {out.name}\n")
    return out, digest


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="command", required=True)
    pack = sub.add_parser("build", help="create a new ZIP and SHA-256 file")
    pack.add_argument("--wheels", type=Path, required=True)
    pack.add_argument("--out", type=Path, required=True, help="output directory")
    check = sub.add_parser("check", help="compare a ZIP with this trusted source")
    check.add_argument("archive", type=Path)
    check.add_argument(
        "--sha256", help="also require this independently retained ZIP digest"
    )
    args = cli.parse_args(argv)
    try:
        lock, source = source_files(ROOT)
        if args.command == "build":
            path, digest = build(args.wheels, args.out, lock, source)
        else:
            path = args.archive
            data = path.read_bytes()
            if (
                args.sha256 is not None
                and args.sha256.lower() != sha256(data).hexdigest()
            ):
                raise ValueError("different ZIP digest")
            digest = verify(data, lock, source)
        print(f"{digest}  {path}")
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        BadZipFile,
        RuntimeError,
        csv.Error,
        EOFError,
        zlib.error,
    ) as exc:
        print(f"offline kit: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
