import sys
from types import SimpleNamespace
from typing import TypedDict

sys.modules["typing_extensions"] = SimpleNamespace(TypedDict=TypedDict)
sys.modules["src.agents.items"] = SimpleNamespace(TResponseInputItem=dict)
sys.modules["src.agents.memory.session_settings"] = SimpleNamespace(
    SessionSettings=object, coerce_session_settings=None, resolve_session_limit=None
)

# Bind the current SDK's actual mutation helper before installing legacy type shims.
from src.agents.memory import sqlite_session as _sqlite  # noqa: E402, F401
