"""Infrastructure adapters - concrete implementations of ports.

This package contains adapters that implement the port protocols defined
in the ports package. These adapters handle:

- Registry loading from YAML files
- State persistence (in-memory for first milestone)
- Findings persistence (filesystem with atomic writes)
- HTTP/browser transport
- CLI and REST interfaces (future)
"""

from .browser_client import create_browser_client
from .filesystem_findings_store import FilesystemFindingsStore
from .http_client import create_http_client
from .memory_state_store import InMemoryStateStore
from .simple_scheduler import SimpleScheduler, CalendarInterval, ScheduledExecution
from .system_clock import SystemClock
from .yaml_registry import YamlPolicyRegistry, YamlSourceRegistry

__all__ = [
    "YamlPolicyRegistry",
    "YamlSourceRegistry",
    "create_http_client",
    "create_browser_client",
    "InMemoryStateStore",
    "FilesystemFindingsStore",
    "SimpleScheduler",
    "CalendarInterval",
    "ScheduledExecution",
    "SystemClock",
]
