"""Preserve weights, backend and inference usage when comparing compact local runs."""

from dataclasses import replace

from ..lab.catalog import hash_value


def _convert(record, verify, convert):
    report = verify(record)
    run = convert(report)
    identity = record["identity"]
    design = record["design"]
    budget = {
        **run.budget,
        "tokens_per_call": design["tokens_per_call"],
        "seed": design["seed"],
        "temperature": 0,
        "context": 8192,
        "slots": 1,
    }
    return replace(
        run,
        budget=budget,
        environment={**run.environment, "pilot_protocol": design["protocol"]},
        actor={
            "type": "local",
            "name": identity["weights_sha256"],
            "weights_sha256": identity["weights_sha256"],
            "device": identity["device"],
            "server_digest": hash_value(identity["server"]),
            "source_digest": hash_value(record),
            "result_digest": record["result_sha256"],
            "usage": dict(record["usage"]),
        },
    )


def service(doc):
    from ..autonomy import pilot
    from .autonomy import as_run

    return _convert(doc, pilot.inspect, as_run)


def weekly(doc):
    from ..joint import pilot
    from .joint import as_run

    return _convert(doc, pilot.inspect, as_run)
