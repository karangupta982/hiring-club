"""Transport layer - framework-neutral interfaces for CLI and REST.

This module provides transport-independent request/response models and
mapping logic. The actual framework implementations (FastAPI, etc.) are
kept as thin wrappers that delegate to these framework-neutral handlers.
"""

from .rest_handler import (
    RestHandler,
    RestResumeRequest,
    RestRunStatusResponse,
    RestSourceItem,
    RestSourcesResponse,
    RestStartRequest,
    RestStartResponse,
)

__all__ = [
    "RestHandler",
    "RestResumeRequest",
    "RestRunStatusResponse",
    "RestSourceItem",
    "RestSourcesResponse",
    "RestStartRequest",
    "RestStartResponse",
]
