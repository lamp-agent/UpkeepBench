"""A handoff contains exactly one matching wheel and the reviewed public files."""

from __future__ import annotations

import base64
import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from scripts import offline_kit as kit


def archive(files):
    output = io.BytesIO()
    with ZipFile(output, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return output.getvalue()


def wheel(files, version):
    info = f"upkeepbench-{version}.dist-info/"
    entries = {k: v for k, v in files.items() if k.startswith("upkeepbench/")}
    for name, data in {
        "METADATA": f"Name: upkeepbench\nVersion: {version}\n".encode(),
        "WHEEL": b"Wheel-Version: 1.0\n",
        "entry_points.txt": b"[console_scripts]\nupkeepbench = upkeepbench.__main__:main\n",
        "licenses/LICENSE": files["LICENSE"],
        "top_level.txt": b"upkeepbench\n",
    }.items():
        entries[info + name] = data
    rows = []
    for name, data in entries.items():
        encoded = base64.urlsafe_b64encode(sha256(data).digest()).rstrip(b"=").decode()
        rows.append(f"{name},sha256={encoded},{len(data)}\n")
    rows.append(f"{info}RECORD,,\n")
    entries[info + "RECORD"] = "".join(rows).encode()
    return entries


class OfflineKitTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.lock = {
            "package_version": "0.0.dev1",
            "release_id": "a" * 64,
            "protocol_id": "b" * 64,
            "package": {"__init__.py": ""},
        }
        self.source = {
            "upkeepbench/__init__.py": b"# example\n",
            kit.LOCK: b"{}\n",
            "LICENSE": b"license\n",
            ".github/workflows/test.yml": b"fixture\n",
        }
        self.entries = wheel(self.source, self.lock["package_version"])
        self.file = self.root / kit.wheel_name(self.lock)
        self.file.write_bytes(archive(self.entries))

    def build(self, name="kit"):
        return kit.build(self.root, self.root / name, self.lock, self.source)

    def test_repeatable_archive_and_separate_checksum(self):
        (self.root / "private.txt").write_bytes(b"omit")
        path, digest = self.build()
        self.assertEqual(self.build("other")[0].read_bytes(), path.read_bytes())
        self.assertEqual(
            path.with_suffix(".zip.sha256").read_text().strip(),
            f"{digest}  {path.name}",
        )
        self.assertEqual(kit.verify(path.read_bytes(), self.lock, self.source), digest)
        with ZipFile(path) as z:
            names = {item.split("/", 1)[1] for item in z.namelist()}
            expected = {"src/" + key for key in self.source}
            self.assertEqual(
                names, expected | {"START.md", "SHA256SUMS", self.file.name}
            )
        with self.assertRaises(FileExistsError):
            self.build()

    def test_wrong_source_even_with_well_formed_record(self):
        changed = dict(self.source, **{"upkeepbench/__init__.py": b"# different\n"})
        entries = wheel(changed, self.lock["package_version"])
        self.file.write_bytes(archive(entries))
        with self.assertRaisesRegex(ValueError, "wheel differs"):
            self.build()
        self.assertFalse((self.root / "kit").exists())

    def test_unexpected_file_wrong_record_and_extra_wheel(self):
        self.file.write_bytes(archive({**self.entries, "other.py": b""}))
        with self.assertRaisesRegex(ValueError, "member"):
            self.build()
        name = next(k for k in self.entries if k.endswith("/RECORD"))
        self.entries[name] = self.entries[name].replace(b"sha256=", b"sha256=x", 1)
        self.file.write_bytes(archive(self.entries))
        with self.assertRaisesRegex(ValueError, "wheel record"):
            self.build()
        (self.root / "extra.whl").touch()
        with self.assertRaisesRegex(ValueError, "one matching"):
            self.build()

    def test_archive_checks_each_file_even_without_an_external_digest(self):
        path, _ = self.build()
        with ZipFile(path) as z:
            data = {name: z.read(name) for name in z.namelist()}
        data[kit.folder(self.lock) + "/src/LICENSE"] = b"changed"
        with self.assertRaisesRegex(ValueError, "different content"):
            kit.verify(archive(data), self.lock, self.source)

    def test_check_retained_sha_without_installation(self):
        path, digest = self.build()
        args = ["check", str(path), "--sha256"]
        with (
            patch.object(kit, "source_files", return_value=(self.lock, self.source)),
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO()) as err,
        ):
            self.assertEqual(kit.main(args + [digest.upper()]), 0)
            self.assertEqual(kit.main(args + ["0" * 64]), 2)
            self.assertIn("different ZIP digest", err.getvalue())


if __name__ == "__main__":
    unittest.main()
