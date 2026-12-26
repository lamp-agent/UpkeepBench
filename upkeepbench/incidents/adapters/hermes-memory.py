import sys
from types import ModuleType

# The store writes Markdown. The utils package imports a YAML module it never calls here.
sys.modules["hermes_yaml"] = ModuleType("hermes_yaml")
