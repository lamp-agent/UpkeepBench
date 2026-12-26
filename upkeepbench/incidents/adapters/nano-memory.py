import sys
from types import SimpleNamespace

sys.modules["filelock"] = SimpleNamespace(FileLock=None)
sys.modules["json_repair"] = SimpleNamespace()
sys.modules["nanobot.agent.tools.tool_search"] = SimpleNamespace(is_discovery_search=None)
sys.modules["nanobot.providers.fallback_provider"] = SimpleNamespace(FallbackProvider=None)
