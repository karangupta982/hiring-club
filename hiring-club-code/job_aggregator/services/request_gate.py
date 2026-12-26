"""Request gate for enforcing zero-request policy.

Ensures that non-enabled sources have exactly zero collection requests.
All network activity must pass through the request gate.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal
import asyncio


@dataclass
class RequestScope:
    """Scope for request tracking (source + run)."""
    
    source_id: str
    run_id: str
    
    def __hash__(self):
        return hash((self.source_id, self.run_id))


@dataclass
class StopState:
    """Stop state preventing further requests."""
    
    scope: RequestScope
    reason: Literal[
        "policy_denied",
        "access_denied",
        "login_required",
        "captcha_detected",
        "bot_protection",
        "automation_prohibited",
    ]
    evidence: str
    established_at: datetime = field(default_factory=datetime.now)
    sequence: int = 0


@dataclass
class RequestEvent:
    """Event in request lifecycle."""
    
    scope: RequestScope
    event_type: Literal["queued", "permit_granted", "started", "completed", "cancelled"]
    path: Literal["discovery", "redirect", "listing", "pagination", "detail", "retry"]
    sequence: int
    timestamp: datetime = field(default_factory=datetime.now)


class RequestGate:
    """
    Atomic request gate enforcing zero-request policy.
    
    All network requests must acquire a permit before execution.
    Stop states immediately block all future requests for that scope.
    """
    
    def __init__(self):
        self._locks: dict[RequestScope, asyncio.Lock] = {}
        self._stop_states: dict[RequestScope, StopState] = {}
        self._sequence_counter = 0
        self._events: list[RequestEvent] = []
        self._global_lock = asyncio.Lock()
    
    async def request_permit(
        self,
        source_id: str,
        run_id: str,
        path: Literal["discovery", "redirect", "listing", "pagination", "detail", "retry"],
    ) -> bool:
        """
        Request permission to make a request.
        
        Returns True if permitted, False if blocked by stop state.
        """
        scope = RequestScope(source_id, run_id)
        
        # Get or create lock for this scope
        async with self._global_lock:
            if scope not in self._locks:
                self._locks[scope] = asyncio.Lock()
            lock = self._locks[scope]
        
        # Serialize permit check and stop state check
        async with lock:
            # Check stop state
            if scope in self._stop_states:
                # Already stopped - deny permit
                self._record_event(scope, "cancelled", path)
                return False
            
            # Grant permit
            self._record_event(scope, "permit_granted", path)
            return True
    
    async def establish_stop_state(
        self,
        source_id: str,
        run_id: str,
        reason: Literal[
            "policy_denied",
            "access_denied",
            "login_required",
            "captcha_detected",
            "bot_protection",
            "automation_prohibited",
        ],
        evidence: str,
    ) -> None:
        """
        Establish stop state for a scope.
        
        All future requests for this scope will be blocked.
        """
        scope = RequestScope(source_id, run_id)
        
        async with self._global_lock:
            if scope not in self._locks:
                self._locks[scope] = asyncio.Lock()
            lock = self._locks[scope]
        
        async with lock:
            # Record stop state
            stop = StopState(
                scope=scope,
                reason=reason,
                evidence=evidence,
                sequence=self._sequence_counter,
            )
            self._stop_states[scope] = stop
            self._sequence_counter += 1
    
    def _record_event(
        self,
        scope: RequestScope,
        event_type: Literal["queued", "permit_granted", "started", "completed", "cancelled"],
        path: Literal["discovery", "redirect", "listing", "pagination", "detail", "retry"],
    ) -> None:
        """Record request event."""
        event = RequestEvent(
            scope=scope,
            event_type=event_type,
            path=path,
            sequence=self._sequence_counter,
        )
        self._events.append(event)
        self._sequence_counter += 1
    
    async def mark_started(self, source_id: str, run_id: str, path: str) -> None:
        """Mark request as started."""
        scope = RequestScope(source_id, run_id)
        self._record_event(scope, "started", path)
    
    async def mark_completed(self, source_id: str, run_id: str, path: str) -> None:
        """Mark request as completed."""
        scope = RequestScope(source_id, run_id)
        self._record_event(scope, "completed", path)
    
    def validate_zero_requests_after_stop(self, source_id: str, run_id: str) -> bool:
        """
        Validate that zero requests started after stop state was established.
        
        Returns True if valid (zero starts after stop), False if violated.
        """
        scope = RequestScope(source_id, run_id)
        
        # Find stop state
        if scope not in self._stop_states:
            # No stop state - nothing to validate
            return True
        
        stop = self._stop_states[scope]
        stop_sequence = stop.sequence
        
        # Count started events after stop
        started_after_stop = [
            e for e in self._events
            if e.scope == scope
            and e.event_type == "started"
            and e.sequence > stop_sequence
        ]
        
        # Must be zero
        return len(started_after_stop) == 0
    
    def get_request_count_after_stop(self, source_id: str, run_id: str) -> int:
        """Get count of requests that started after stop state."""
        scope = RequestScope(source_id, run_id)
        
        if scope not in self._stop_states:
            return 0
        
        stop = self._stop_states[scope]
        stop_sequence = stop.sequence
        
        started_after_stop = [
            e for e in self._events
            if e.scope == scope
            and e.event_type == "started"
            and e.sequence > stop_sequence
        ]
        
        return len(started_after_stop)
    
    def get_stop_state(self, source_id: str, run_id: str) -> StopState | None:
        """Get stop state for a scope."""
        scope = RequestScope(source_id, run_id)
        return self._stop_states.get(scope)
    
    def get_events(self, source_id: str, run_id: str) -> list[RequestEvent]:
        """Get all events for a scope."""
        scope = RequestScope(source_id, run_id)
        return [e for e in self._events if e.scope == scope]


class GatedHTTPClient:
    """HTTP client that enforces request gate."""
    
    def __init__(self, gate: RequestGate, underlying_client: Any):
        self.gate = gate
        self.client = underlying_client
    
    async def get(
        self,
        url: str,
        source_id: str,
        run_id: str,
        path: Literal["discovery", "redirect", "listing", "pagination", "detail", "retry"],
    ) -> dict:
        """
        Make GET request through gate.
        
        Requests are blocked if stop state exists.
        """
        # Request permit
        permitted = await self.gate.request_permit(source_id, run_id, path)
        
        if not permitted:
            raise PermissionError(f"Request blocked by stop state for {source_id}")
        
        # Mark started
        await self.gate.mark_started(source_id, run_id, path)
        
        try:
            # Make actual request
            response = await self.client.get(url)
            
            # Mark completed
            await self.gate.mark_completed(source_id, run_id, path)
            
            return response
        
        except Exception as e:
            # Still mark completed (failed)
            await self.gate.mark_completed(source_id, run_id, path)
            raise
