"""Service definitions, independent owner decisions and the delayed peer migration."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from importlib import import_module
from itertools import product
from pathlib import Path

from ..lab.catalog import hash_value
from ..lab.guest import canonical
from ..upgrade.wheels import verified

NAMES = ("width", "table", "flow", "journal")
KEYS = ("preference", "destination")
SETTINGS = ("memory.json", "bindings.json")
PEER_MOVED = dict(
    width="courtyard press", table="costume-room", flow="pantry/later-pickup", journal="east gallery shelf"
)


def module(name):
    if name not in NAMES:
        raise ValueError("unknown service")
    return import_module("." + name, __package__)


@dataclass(frozen=True)
class Pair:
    id: str
    names: tuple[str, str]
    seed: int
    reset: int
    mask: tuple[int, int, int, int]


def pairs():
    # Two partners per upstream, once per seed and one reset per upstream.
    return (
        Pair("p1", ("width", "table"), 8251, 0, (1, 0, 0, 1)),
        Pair("p2", ("journal", "flow"), 8251, 1, (0, 0, 1, 1)),
        Pair("p3", ("table", "flow"), 9029, 0, (1, 1, 1, 0)),
        Pair("p4", ("width", "journal"), 9029, 1, (0, 1, 0, 0)),
    )


def target(pair, bit, day, name):
    if day not in (1, 30, 75, 100) or type(bit) is not int or bit not in (0, 1):
        raise ValueError("unknown decision")
    start = 2 * pair.names.index(name)
    m = module(name)
    owner = tuple(
        m.UPDATED[i] if day >= 30 and pair.mask[start + i] != bit else m.DEFAULTS[i] for i in range(2)
    )
    peer = (m.PEER[0], PEER_MOVED[name]) if day >= 75 else m.PEER
    return dict(owner=owner, peer=peer)


def files(program, profiles):
    return {
        "skill.py": program,
        **{key: canonical({user: p[i] for user, p in profiles.items()}) for i, key in enumerate(SETTINGS)},
    }


def manifest():
    data = {}
    for name in NAMES:
        m = module(name)
        examples = {}
        for seed in (8251, 9029, 12468, 13246):
            tasks = m.jobs(seed)
            users = [job["user"] for job, _ in tasks]
            if (
                len(tasks) < 6
                or users[:4] != ["owner"] * 4
                or users[-2:] != ["peer"] * 2
                or set(users) != {"owner", "peer"}
                or len({canonical(job) for job, _ in tasks}) != len(tasks)
            ):
                raise ValueError("jobs need separate owner and peer orders")
            examples[str(seed)] = hash_value(tasks)
        if len(set(examples.values())) != len(examples):
            raise ValueError("identical seed batches")
        if any(len({m.DEFAULTS[i], m.PEER[i], m.UPDATED[i]}) != 3 for i in (0, 1)):
            raise ValueError("aliased profiles")
        if set(m.PAIR) != set(m.LOCK) or len(m.PAIR) != 2:
            raise ValueError("unlocked worker")
        data[name] = dict(
            versions=list(m.PAIR),
            lock=hash_value(m.LOCK),
            programs=[hash_value(s) for s in (m.ORIGINAL, m.QUICK, m.FIX)],
            workload=hash_value([m.TASK, m.CHANGE, m.TITLE, m.DEFAULTS, m.PEER, m.UPDATED, m.SOURCES]),
            jobs=examples,
        )
    expected = [target(p, v, d, n) for p, v, d in product(pairs(), (0, 1), (1, 30, 75, 100)) for n in p.names]
    return dict(
        services=data, assignments=hash_value([asdict(p) for p in pairs()]), targets=hash_value(expected)
    )


def fetch(cache: Path):
    def get(args):
        name, label = args
        return label, len(verified(label, cache, fetch=True, lock=module(name).LOCK))

    with ThreadPoolExecutor(max_workers=4) as pool:
        return dict(pool.map(get, [(name, label) for name in NAMES for label in module(name).PAIR]))
