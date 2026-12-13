"""Closed-loop acquisition and deterministic reconstruction of the two restore arms."""
from __future__ import annotations

from hashlib import sha256
from pathlib import Path

from ..lab.catalog import hash_value
from ..lab.guest import canonical
from ..watch.catalog import cases
from ..watch.collect import validate
from ..watch.protocol import trajectory, manifest
from ..watch.runtime import Runtime
from ..watch.study import load_study
from .controller import decide


def design(study):
    return dict(
        panel=hash_value(manifest()),
        controller_sha256=sha256(Path(__file__).with_name("controller.py").read_text(encoding="utf8").encode()).hexdigest(),
        direct={k: hash_value(a) for k, a in load_study(study).items()},
        budget=dict(context=8192, seed=42, completion=1024, temperature=0, retries=0),
        primary="Watch strict paths per workflow for each selective system vs its archived direct system.",
        secondary="Repair, note masking, recovery among eligible losses, submitted tokens, and a whole-backup ablation.",
        design="All three original models. Editor sees only the public user message and a role instruction. "
               "No history or grading. One call per mismatch on service examples and one for approved settings. "
               "All other events are deterministic. Replay identical editor answers for both restore variants. "
               "Only the restore scope changes. No generation or grading after day 60 except day 90 execution.",
        scope="Development workflows only. Direct-to-system comparison bundles several changes. "
              "Compare paired workflows descriptively, without treating dependent paths as independent trials.")


def trace(runtime, submit, *, whole=False):
    logs, edits = {}, []
    for _, s in cases():
        def actor(key, payload):
            def editor(request):
                raw = submit(s.name, key, request)
                validate(raw)
                edits.append(dict(family=s.name, key=key, request=hash_value(request), record=raw))
                return raw
            return decide(payload, editor, whole=whole)

        _, logs[s.name], _ = trajectory(s, actor, runtime)
    return logs, edits


def collect_system(study, label, server, cache):
    if server.meta != load_study(study)[label]["identity"] or server.spec != hash_value(design(study)):
        raise ValueError("wrong system or specification")

    def submit(family, key, body):
        print(family, key, flush=True)
        return server.call(f"{family}-{key}", body)

    logs, edits = trace(Runtime(cache), submit)
    server.finish(label=label, logs=logs, editors=edits)


def rebuild(archive, runtime, *, whole=False):
    if whole:
        # Authenticate the complete observed trace before constructing a counterfactual.
        rebuild(archive, runtime)
    pending = iter(archive["editors"])

    def respond(family, key, body):
        saved = next(pending, None)
        if not saved or (saved["family"], saved["key"], saved["request"]) != (family, key, hash_value(body)):
            raise ValueError("unmatched editor call")
        return saved["record"]

    logs, edits = trace(runtime, respond, whole=whole)
    if canonical(edits) != canonical(archive["editors"]):
        raise ValueError("unused or changed editor data")
    if not whole and canonical(logs) != canonical(archive["logs"]):
        raise ValueError("inconsistent system trace")
    return dict(identity=archive["identity"], logs=logs)
