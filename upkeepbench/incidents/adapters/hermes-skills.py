import sys
from types import ModuleType

# No YAML configuration or skill catalog operations in these profiles.
sys.modules["hermes_yaml"] = ModuleType("hermes_yaml")
_catalog = ModuleType("hermes_cli.skill_catalog")
_catalog.provenance = ModuleType("hermes_cli.skill_catalog.provenance")
sys.modules[_catalog.__name__] = _catalog
