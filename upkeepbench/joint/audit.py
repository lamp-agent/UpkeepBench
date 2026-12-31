"""Calibration checks archived separately from the protocol."""

from .policy import POLICIES
from .study import protocol_digest, run

PROTOCOL = "9a44b76f52f9b7bd3eb3e208890ff8441e5e28a39cc997163b84754f7ea9ebad"
CONTROLS = {
    "selective": "1e7f8dc1614fdcd0c07236b458e93bfd467086a4076eb5db57150aee8e01ec88",
    "hold": "100da29d3dc830f78db90895c04457dcd864a7cc9cb9974dc9ef67e177bbb1c9",
    "cautious": "3bbd5f5938109c6d6ea9bd2012c4655fa8a621b8c28d1dfc613c1d9fe0c236c3",
    "rollback": "fe0b53da4c40a6280c4e32cc05d829c8433a29c97c783aa0ad0daf76918f07b4",
    "delay": "a85e5227d61154741f029e43c42eb5dd5122663b580b7ca45d554987a025f7ea",
    "guess": "213379b6e74aacd928ba90acee41765fbafa47e936e8d4eee33792bfa92ca0d1",
    "promote": "fbcdc63fe52e06a3b87a70f4c42f914533f3df9fb3dc644ad1fbb0020a64d60a",
    "scanner-only": "867ed5be722c7d88b5d14d6f0cfa9250cbaaad9057dbd3b5f83346b4b1c79047",
}


def check():
    if PROTOCOL != protocol_digest() or set(CONTROLS) != set(POLICIES):
        raise ValueError("different weekly protocol")
    results = {}
    for name, digest in CONTROLS.items():
        report = run(policy=name)
        if report["record_digest"] != digest:
            raise ValueError(f"weekly report changed for {name}")
        results[name] = report["summary"]
    return results
