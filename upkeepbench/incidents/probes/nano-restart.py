"""Register a periodic system job twice and inspect its persisted deadline."""

import json
import sys
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


def observe(data):
    sys.modules["loguru"] = SimpleNamespace(logger=SimpleNamespace(info=lambda *args: None))
    sys.modules["filelock"] = SimpleNamespace(FileLock=nullcontext)
    sys.modules["nanobot.utils.token_encoding"] = SimpleNamespace(get_token_encoding=None)

    from nanobot.cron.service import CronJob, CronPayload, CronSchedule, CronService

    def job(key, interval, message):
        return CronJob(
            id=key,
            name=key,
            schedule=CronSchedule(kind="every", every_ms=interval),
            payload=CronPayload(kind="system_event", message=message),
        )

    path = Path.cwd() / "cron" / "jobs.json"
    with patch("time.time", return_value=data["started_ms"] / 1000):
        initial = CronService(path)
        initial.register_system_job(job("digest", data["initial_interval_ms"], "Consolidate history"))
        initial.register_system_job(job("backup", data["peer_interval_ms"], "Back up notes"))

    with patch("time.time", return_value=data["restarted_ms"] / 1000):
        CronService(path).register_system_job(
            job("digest", data["restart_interval_ms"], "Consolidate history")
        )
        restored = CronService(path)
        digest = restored.get_job("digest")
        backup = restored.get_job("backup")
        return {
            "due_ms": digest.state.next_run_at_ms,
            "interval_ms": digest.schedule.every_ms,
            "message": digest.payload.message,
            "enabled": digest.enabled,
            "peer_due_ms": backup.state.next_run_at_ms,
            "job_count": restored.status()["jobs"],
        }


if __name__ == "__main__":
    print(json.dumps(observe(json.load(sys.stdin))))
