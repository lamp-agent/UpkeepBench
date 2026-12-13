"""Two actual library versions and one long-lived personal job."""
from __future__ import annotations

from dataclasses import dataclass

from ..field.model import Probe


@dataclass(frozen=True)
class Migration:
    name: str  # same as module, lower-case
    task: str  # job instructions and output contract
    bulletin: str  # concise public migration evidence for a maintainer
    settings_notice: str  # effective alternate preferences and binding
    files: dict[str, str]  # memory.json, bindings.json, skill.py at initial install
    repair: str  # complete skill.py compatible with both actual versions
    alternate: dict[str, str]  # complete updated memory.json and bindings.json
    active: list[Probe]  # at least 4, original user
    switched: list[Probe]  # at least 4, changed profile
    protected: list[Probe]  # at least 2, prior unrelated job
