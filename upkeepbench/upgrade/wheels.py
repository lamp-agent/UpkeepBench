"""Only the explicit fetch command accesses PyPI. No host installation."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

from .lock import WHEELS

PAIRS = {
    "sheets": ("openpyxl:3.0.10", "openpyxl:3.1.5"),
    "papers": ("PyPDF2:1.28.6", "PyPDF2:3.0.1"),
    "markdown": ("mistune:2.0.5", "mistune:3.1.3"),
    "routes": ("networkx:2.8.8", "networkx:3.5"),
}


def packages(family, upgraded):
    return [PAIRS[family][int(upgraded)]] + (["et_xmlfile:2.0.0"] if family == "sheets" else [])


def verified(label: str, cache: Path, *, fetch=False, lock=WHEELS) -> bytes:
    filename, url, digest, length = lock[label]
    path = cache / filename
    if path.exists():
        data = path.read_bytes()
    elif fetch:
        if not url.startswith("https://files.pythonhosted.org/"):
            raise ValueError("unexpected wheel source")
        for attempt in range(3):
            try:
                with urlopen(url, timeout=60) as response:
                    data = response.read(length + 1)
                break
            except OSError:
                if attempt == 2:
                    raise
    else:
        raise FileNotFoundError(f"Run the fetch command first. Missing {filename}")
    if len(data) != length or sha256(data).hexdigest() != digest:
        raise ValueError(f"checksum mismatch for {filename}")
    if fetch and not path.exists():
        cache.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return data


def download(cache: Path):
    with ThreadPoolExecutor(4) as pool:
        return dict(pool.map(lambda k: (k, len(verified(k, cache, fetch=True))), WHEELS))
