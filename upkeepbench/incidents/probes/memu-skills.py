"""Inspect which skills and index entries a recall-file commit would change."""

import json
import sys
from types import SimpleNamespace


def observe(data):
    sys.modules["pydantic"] = SimpleNamespace(BaseModel=object)
    sys.modules["memu.database.interfaces"] = SimpleNamespace(AtomicDatabase=object)

    from src.memu.app.agentic import AgenticMixin, _EmbeddingBatch

    existing = SimpleNamespace(**data["existing"])
    catalog = {"skill": {existing.id: existing}}
    segments = {existing.id: [SimpleNamespace(**data["segment"])]}
    store = SimpleNamespace(
        recall_file_repo=SimpleNamespace(list_recall_files=lambda where: catalog[where["track"]]),
        recall_file_segment_repo=SimpleNamespace(list_segments_for_file=segments.__getitem__),
    )
    plans = AgenticMixin()._plan_recall_files(
        data["files"], store=store, user_data={}, batch=_EmbeddingBatch()
    )
    return {
        "names": [p.name for p in plans],
        "contents": [p.content for p in plans],
        "updated_ids": [p.existing.id for p in plans if p.existing is not None],
        "created": [p.name for p in plans if p.create_ticket is not None],
        "dropped_segments": [key for p in plans for key in p.segments.stale_ids],
        "new_segments": [text for p in plans for text, _ in p.segments.additions],
    }


if __name__ == "__main__":
    print(json.dumps(observe(json.load(sys.stdin))))
