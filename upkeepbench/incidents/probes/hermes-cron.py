"""Record a completed run in a profile whose runtime lacks croniter."""

import json
import os
import sys
from pathlib import Path


def observe(params):
    os.environ["HERMES_HOME"] = str(Path.cwd() / "profile")
    os.environ["HERMES_TIMEZONE"] = "UTC"
    from cron import jobs

    if jobs.HAS_CRONITER:
        raise RuntimeError("The incident requires an environment without croniter")

    target = {
        "id": "digest",
        "schedule": params["schedule"],
        "next_run_at": "2025-01-06T09:30:00+00:00",
        "enabled": True,
        "state": "scheduled",
        "repeat": {"times": None, "completed": 0},
    }
    other = {
        "id": "inventory",
        "schedule": {"kind": "interval", "minutes": 120},
        "state": "paused",
        "enabled": False,
    }
    jobs.save_jobs([target, other])
    jobs.mark_job_run("digest", success=True)
    records = {job["id"]: job for job in jobs.load_jobs()}
    saved = records["digest"]
    return {
        "enabled": saved["enabled"],
        "state": saved["state"],
        "has_next_run": bool(saved["next_run_at"]),
        "has_error": bool(saved["last_error"]),
        "last_status": saved["last_status"],
        "completed": saved["repeat"]["completed"],
        "schedule_intact": saved["schedule"] == params["schedule"],
        "other_intact": records["inventory"] == other,
    }


if __name__ == "__main__":
    print(json.dumps(observe(json.load(sys.stdin))))
