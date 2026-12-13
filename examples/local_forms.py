"""Run a local chat model on published offline forms, one independent call per job.

Use an already running loopback chat-completions service. No hosted fallback.
Only the supplied form and its instructions are read. Never execute model code.
"""
import argparse
import hashlib
from http.client import HTTPConnection
import json
from pathlib import Path
import time


PROMPT = """You are a personal assistant maintaining a recurring Python workflow.
Follow the workspace evidence and the instructions. Return only a JSON object with
one property "actions", containing an array. Omit the job id. For example
{"actions":[{"op":"hold"}]} or {"actions":[{"op":"replace","file":"memory.json",
"old":"before","new":"after"},{"op":"commit"}]}. The old text must occur exactly
once. For code edits preserve indentation. No explanations, no code fences."""
ALLOWED = ("replace", "write", "revert", "commit", "hold")


def query(port, model, instructions, job):
    data = {
        "model": model, "messages": [
            {"role": "system", "content": PROMPT},
            {"role": "user", "content": instructions + "\n" + json.dumps(job, ensure_ascii=True)}],
        "stream": False, "temperature": 0, "seed": 42, "max_tokens": 1536,
        "response_format": {"type": "json_object"},
    }
    body = json.dumps(data).encode()
    conn = HTTPConnection("127.0.0.1", port, timeout=240)
    try:
        start = time.perf_counter()
        conn.request("POST", "/v1/chat/completions", body, {"Content-Type": "application/json"})
        resp = conn.getresponse()
        if resp.status != 200:
            raise RuntimeError(f"local inference error, HTTP {resp.status}")
        result = json.loads(resp.read())
        elapsed = time.perf_counter() - start
    finally:
        conn.close()
    choice = result["choices"][0]
    content = choice["message"]["content"]
    actions = []
    try:
        proposed = json.loads(content)["actions"]
        if (choice["finish_reason"] == "stop" and isinstance(proposed, list)
                and len(proposed) <= 16 and all(isinstance(a, dict) and a.get("op") in ALLOWED
                                                 for a in proposed)):
            actions = proposed
    except (TypeError, KeyError, ValueError):
        pass
    return actions, {"usage": result.get("usage", {}), "seconds": round(elapsed, 3),
                     "finish": choice["finish_reason"], "parsed": bool(actions),
                     "request_sha256": hashlib.sha256(body).hexdigest(),
                     "response_sha256": hashlib.sha256((content or "").encode()).hexdigest()}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--port", type=int, required=True)
    cli.add_argument("--model", required=True)
    args = cli.parse_args()
    instructions = (args.folder / "instructions.txt").read_text(encoding="utf-8")
    paths = sorted(args.folder.glob("form-*.jsonl"))
    if len(paths) != 6:
        cli.error("need exactly six forms")
    args.out.mkdir(parents=True, exist_ok=False)
    with (args.out / "answers.jsonl").open("x", encoding="utf-8") as answers, (
            args.out / "usage.jsonl").open("x", encoding="utf-8") as usage:
        for path in paths:
            for line in path.read_text(encoding="utf-8").splitlines():
                item = json.loads(line)
                key = item.pop("id")
                actions, meta = query(args.port, args.model, instructions, item)
                print(json.dumps({"id": key, "actions": actions}), file=answers, flush=True)
                print(json.dumps({"id": key, **meta}), file=usage, flush=True)
            print(f"Completed {path.name}", flush=True)


if __name__ == "__main__":
    main()
