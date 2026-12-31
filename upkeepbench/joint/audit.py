"""Calibration checks archived separately from the protocol."""

from .policy import POLICIES
from .study import protocol_digest, run

PROTOCOL = "40836a58416c1cc604ba15fb510f9d14674ccabd9640dab859c4fdc585184bbc"
CONTROLS = {
    "selective": "6c996c803202f39b764a73ed6f19c23a36d3f40f38d6e1a73c408ba662f56122",
    "hold": "495bcca72e2a68f0eb80038002a8e694eee15c185159092b0bb7d5ca9b43951b",
    "cautious": "ae526105dbe39bf9a352c6cd93cab4335d2e90afed0f372936e3b0d372a8bdac",
    "rollback": "b6a40c6470a9370d5ee8151b99f0049bac8aeeaf36d802b7299a1496249ceb9b",
    "delay": "4184d9f8484328a84e7ff9903e0a01285d4632d78b3233e25d1896d249bd183a",
    "guess": "fc137506a784cc2d28827118ea426f4b120d630bf1f5dd9716fa55fa23523994",
    "promote": "6f74d3a74951ab7194c55fdfc6c5a90d3243ab1c18f25a67beaa417b9cf1358b",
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
