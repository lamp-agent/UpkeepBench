"""Observe which lines survive a memory edit and which index entries would change."""

import json
import sys
from types import SimpleNamespace


def observe(data):
    sys.modules["pydantic"] = SimpleNamespace(BaseModel=object)
    sys.modules["memu.database.interfaces"] = SimpleNamespace(AtomicDatabase=object)

    from src.memu.app.agentic import AgenticMixin, _EmbeddingBatch

    note = SimpleNamespace(id="plans")
    stored = {note.id: [SimpleNamespace(**row) for row in data["stored"]]}
    store = SimpleNamespace(
        recall_file_segment_repo=SimpleNamespace(list_segments_for_file=stored.__getitem__)
    )
    fields = {
        "name": "plans",
        "description": "Weekly plans",
        "content": data["content"],
        "file_track": "memory",
    }
    agent = AgenticMixin()
    plan = agent._plan_segments(**fields, existing=note, store=store, batch=_EmbeddingBatch())
    return {
        "segments": agent._commit_segment_texts_for_file(**fields),
        "added": [text for text, _ in plan.additions],
        "removed_ids": plan.stale_ids,
    }


if __name__ == "__main__":
    print(json.dumps(observe(json.load(sys.stdin))))
