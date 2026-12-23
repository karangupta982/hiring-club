"""Application ports - hexagonal architecture boundaries.

This package defines Protocol classes that establish the contracts between
the application layer and infrastructure adapters. These ports ensure:

1. Source adapters receive only policy-constrained capabilities
2. Adapters cannot enable themselves or bypass policy
3. Infrastructure concerns (HTTP, storage, scheduling) are abstracted
4. The application layer remains framework-independent

Port categories:
- adapter: Source adapter contract and collection context
- application: Main application service interface
- commands: Application command models
- views: Application view models
- registry: Source and policy registry contracts
- storage: Run state and findings persistence contracts
- transport: Policy-aware HTTP and browser client contracts
- clock: Time operations abstraction
- id_generator: Unique identifier generation
- scheduler: Calendar-based scheduling
- policy_snapshot: Policy state snapshots for auditability
"""

from .adapter import (
    AdapterEvent,
    CheckpointCompleted,
    CollectionContext,
    EmptyObserved,
    JobCollected,
    SourceAdapter,
    SourceWarning,
)
from .application import CollectionApplication
from .clock import Clock
from .commands import (
    GetStatusCommand,
    ListSourcesCommand,
    ResumeCollectionCommand,
    StartCollectionCommand,
)
from .id_generator import IdGenerator
from .policy_snapshot import PolicySnapshot
from .registry import PolicyRegistry, SourceRegistry
from .scheduler import ScheduleConfig, Scheduler
from .storage import FindingsStore, ResumableRun, RunStateStore
from .transport import (
    BrowserRequest,
    BrowserResponse,
    HttpRequest,
    HttpResponse,
    PermittedBrowserClient,
    PolicyAwareHttpClient,
)
from .views import (
    RunAccepted,
    RunStatusView,
    SourceListItem,
    SourceListView,
    SourceStatusView,
)

__all__ = [
    # Adapter
    "AdapterEvent",
    "CheckpointCompleted",
    "CollectionContext",
    "EmptyObserved",
    "JobCollected",
    "SourceAdapter",
    "SourceWarning",
    # Application
    "CollectionApplication",
    # Clock
    "Clock",
    # Commands
    "GetStatusCommand",
    "ListSourcesCommand",
    "ResumeCollectionCommand",
    "StartCollectionCommand",
    # ID Generator
    "IdGenerator",
    # Policy Snapshot
    "PolicySnapshot",
    # Registry
    "PolicyRegistry",
    "SourceRegistry",
    # Scheduler
    "ScheduleConfig",
    "Scheduler",
    # Storage
    "FindingsStore",
    "ResumableRun",
    "RunStateStore",
    # Transport
    "BrowserRequest",
    "BrowserResponse",
    "HttpRequest",
    "HttpResponse",
    "PermittedBrowserClient",
    "PolicyAwareHttpClient",
    # Views
    "RunAccepted",
    "RunStatusView",
    "SourceListItem",
    "SourceListView",
    "SourceStatusView",
]
