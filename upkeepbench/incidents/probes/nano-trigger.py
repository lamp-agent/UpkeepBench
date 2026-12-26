"""Round-trip local trigger records through the upstream serializer."""

import json
import sys

from nanobot.triggers.local_types import LocalTrigger


def observe(records):
    rejected = []
    saved = []
    for record in records:
        try:
            trigger = LocalTrigger.from_dict(record)
        except TypeError as exc:
            if record["runHistory"] is not None or str(exc) != "'NoneType' object is not iterable":
                raise
            rejected.append(record["id"])
        else:
            saved.append(trigger.to_dict())

    restored = [LocalTrigger.from_dict(row) for row in json.loads(json.dumps(saved))]
    runs = [run for trigger in restored for run in trigger.run_history]
    return {
        "rejected": rejected,
        "loaded": [trigger.id for trigger in restored],
        "sessions": [trigger.session_key for trigger in restored],
        "enabled": [trigger.enabled for trigger in restored],
        "run_counts": [len(trigger.run_history) for trigger in restored],
        "run_times": [run.run_at_ms for run in runs],
        "statuses": [run.status for run in runs],
    }


if __name__ == "__main__":
    print(json.dumps(observe(json.load(sys.stdin)["triggers"])))
