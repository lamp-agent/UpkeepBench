"""Version-pinned installations. The first four workflows reuse the Upgrade panel."""
from concurrent.futures import ThreadPoolExecutor
from importlib import import_module

from ..upgrade.wheels import PAIRS as PRIOR, WHEELS, packages as original, verified
from ..upgrade.runtime import run_pinned
from .lock import EXTRA

PAIRS = {
    **PRIOR,
    "clippings": ("beautifulsoup4:4.12.3", "beautifulsoup4:4.13.4"),
    "albums": ("fsspec:2023.9.2", "fsspec:2025.3.2"),
    "plugins": ("packaging:21.3", "packaging:24.2"),
    "labels": ("click:8.1.8", "click:8.2.1"),
}
DEPENDENCIES = {
    "clippings": ["soupsieve:2.7", "typing_extensions:4.13.2"],
    "plugins": ["pyparsing:3.2.3"],
}
LOCK = {**WHEELS, **EXTRA}
NEW = tuple(k for k in PAIRS if k not in PRIOR)


def packages(family, upgrade):
    if family in PRIOR:
        return original(family, upgrade)
    return [PAIRS[family][int(upgrade)]] + DEPENDENCIES.get(family, [])


def download(cache):
    def fetch(k):
        return k, len(verified(k, cache, fetch=True, lock=LOCK))
    with ThreadPoolExecutor(4) as pool:
        return dict(pool.map(fetch, LOCK))


def cases(seed=307, families=PAIRS):
    for family in families:
        namespace = "upkeepbench.upgrade" if family in PRIOR else __package__
        s = import_module("." + family, namespace).build(seed)
        if s.name != family or min(len(s.active), len(s.switched)) < 4 or len(s.protected) < 2:
            raise ValueError("incomplete workflow")
        if family in NEW and [p.request for p in s.active] != [p.request for p in s.switched]:
            raise ValueError("profile-dependent inputs in transfer workflow")
        yield seed, s


def run(family, upgrade, files, requests, cache):
    return run_pinned(packages(family, upgrade), LOCK, files, requests, cache)
