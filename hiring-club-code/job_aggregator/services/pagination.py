"""Pagination strategies and detail retrieval.

Task 5.1-5.3: Pagination, details, reconciliation.
Requirements: 5.1-5.8

Design principles:
- Support all pagination types (none, page, offset, cursor, next_link, total)
- Truthful termination (contract predicate observed)
- Required detail completion
- Disjoint identity reconciliation
"""

from dataclasses import dataclass, field
from typing import Any, Literal
from enum import Enum


# ============================================================================
# Pagination Types
# ============================================================================

class PaginationType(str, Enum):
    """Supported pagination strategies."""
    
    NONE = "none"
    PAGE = "page"
    OFFSET = "offset"
    CURSOR = "cursor"
    NEXT_LINK = "next_link"
    DECLARED_TOTAL = "declared_total"


# ============================================================================
# Pagination State
# ============================================================================

@dataclass
class PaginationState:
    """State for pagination traversal."""
    
    pagination_type: PaginationType
    
    # Current position
    current_page: int = 0
    current_offset: int = 0
    current_cursor: str | None = None
    next_link: str | None = None
    
    # Limits and totals
    page_size: int = 50
    declared_total: int | None = None
    safety_limit: int = 10000
    
    # Traversal state
    pages_fetched: int = 0
    items_discovered: int = 0
    is_complete: bool = False
    termination_reason: str | None = None
    
    # Loop detection
    seen_cursors: set[str] = field(default_factory=set)
    seen_pages: set[int] = field(default_factory=set)


# ============================================================================
# Pagination Result
# ============================================================================

@dataclass(frozen=True)
class PaginationResult:
    """Result of one pagination request."""
    
    success: bool
    page_data: list[dict] = field(default_factory=list)
    next_cursor: str | None = None
    next_link: str | None = None
    total_available: int | None = None
    is_last_page: bool = False
    termination_reason: str | None = None


# ============================================================================
# Pagination Engine
# ============================================================================

class PaginationEngine:
    """Handles all pagination strategies.
    
    Continues until contract termination predicate.
    Fails on premature limits, loops, inconsistent totals.
    """
    
    def __init__(self):
        pass
    
    def initialize_state(
        self,
        pagination_type: PaginationType,
        page_size: int = 50,
        safety_limit: int = 10000,
    ) -> PaginationState:
        """Initialize pagination state."""
        return PaginationState(
            pagination_type=pagination_type,
            page_size=page_size,
            safety_limit=safety_limit,
        )
    
    def should_fetch_next(self, state: PaginationState) -> bool:
        """Check if should fetch next page."""
        if state.is_complete:
            return False
        
        # Safety limit check - before we start fetching
        if state.items_discovered >= state.safety_limit:
            return False
        
        # Type-specific checks
        if state.pagination_type == PaginationType.NONE:
            return state.pages_fetched == 0
        
        if state.pagination_type == PaginationType.CURSOR:
            if state.pages_fetched == 0:
                return True  # First page
            return state.current_cursor is not None and state.current_cursor not in state.seen_cursors
        
        if state.pagination_type == PaginationType.NEXT_LINK:
            if state.pages_fetched == 0:
                return True
            return state.next_link is not None
        
        if state.pagination_type == PaginationType.DECLARED_TOTAL:
            if state.declared_total is not None:
                return state.items_discovered < state.declared_total
            return True  # Continue until total declared
        
        # PAGE and OFFSET: continue until termination
        return True
    
    def prepare_request_params(self, state: PaginationState) -> dict[str, Any]:
        """Prepare request parameters for pagination."""
        params = {}
        
        if state.pagination_type == PaginationType.PAGE:
            params["page"] = state.current_page
            params["limit"] = state.page_size
        
        elif state.pagination_type == PaginationType.OFFSET:
            params["offset"] = state.current_offset
            params["limit"] = state.page_size
        
        elif state.pagination_type == PaginationType.CURSOR:
            if state.current_cursor:
                params["cursor"] = state.current_cursor
            params["limit"] = state.page_size
        
        elif state.pagination_type == PaginationType.DECLARED_TOTAL:
            params["page"] = state.current_page
            params["limit"] = state.page_size
        
        return params
    
    def process_response(
        self,
        state: PaginationState,
        result: PaginationResult,
    ) -> bool:
        """Process pagination response and update state.
        
        Returns:
            True if should continue, False if complete
        """
        if not result.success:
            state.is_complete = True
            state.termination_reason = "request_failed"
            return False
        
        # Update counts
        state.pages_fetched += 1
        state.items_discovered += len(result.page_data)
        
        # Check safety limit after adding items
        if state.items_discovered >= state.safety_limit:
            state.is_complete = True
            state.termination_reason = "safety_limit_reached"
            return False
        
        # Check for empty page (termination)
        if len(result.page_data) == 0:
            state.is_complete = True
            state.termination_reason = "empty_page"
            return False
        
        # Type-specific handling
        if state.pagination_type == PaginationType.NONE:
            state.is_complete = True
            state.termination_reason = "no_pagination"
            return False
        
        elif state.pagination_type == PaginationType.PAGE:
            if result.is_last_page:
                state.is_complete = True
                state.termination_reason = "last_page_reached"
                return False
            
            # Check for repeated page (loop)
            if state.current_page in state.seen_pages:
                state.is_complete = True
                state.termination_reason = "pagination_loop_detected"
                return False
            
            state.seen_pages.add(state.current_page)
            state.current_page += 1
        
        elif state.pagination_type == PaginationType.OFFSET:
            state.current_offset += len(result.page_data)
            
            # Check if less than page size (last page)
            if len(result.page_data) < state.page_size:
                state.is_complete = True
                state.termination_reason = "partial_page_received"
                return False
        
        elif state.pagination_type == PaginationType.CURSOR:
            if result.next_cursor is None:
                state.is_complete = True
                state.termination_reason = "no_next_cursor"
                return False
            
            # Check for cursor loop
            if result.next_cursor in state.seen_cursors:
                state.is_complete = True
                state.termination_reason = "cursor_loop_detected"
                return False
            
            state.seen_cursors.add(result.next_cursor)
            state.current_cursor = result.next_cursor
        
        elif state.pagination_type == PaginationType.NEXT_LINK:
            if result.next_link is None:
                state.is_complete = True
                state.termination_reason = "no_next_link"
                return False
            
            state.next_link = result.next_link
        
        elif state.pagination_type == PaginationType.DECLARED_TOTAL:
            if result.total_available is not None:
                if state.declared_total is None:
                    state.declared_total = result.total_available
                elif state.declared_total != result.total_available:
                    # Inconsistent total
                    state.is_complete = True
                    state.termination_reason = "inconsistent_total"
                    return False
            
            state.current_page += 1
            
            # Check if reached total
            if state.declared_total and state.items_discovered >= state.declared_total:
                state.is_complete = True
                state.termination_reason = "declared_total_reached"
                return False
        
        return not state.is_complete


# ============================================================================
# Detail Retrieval
# ============================================================================

@dataclass(frozen=True)
class DetailRequirement:
    """Requirement for detail retrieval."""
    
    required_fields: tuple[str, ...] = field(default_factory=tuple)
    optional_fields: tuple[str, ...] = field(default_factory=tuple)
    detail_url_template: str | None = None
    is_required: bool = False


@dataclass
class DetailRetrievalState:
    """State for detail retrieval."""
    
    jobs_needing_details: list[str] = field(default_factory=list)
    details_fetched: int = 0
    details_failed: int = 0
    details_optional_failed: int = 0


class DetailRetriever:
    """Handles required and optional detail retrieval."""
    
    def needs_detail(
        self,
        job_data: dict,
        requirement: DetailRequirement,
    ) -> bool:
        """Check if job needs detail retrieval."""
        if not requirement.detail_url_template:
            return False
        
        # Check if required fields are missing
        for field in requirement.required_fields:
            if field not in job_data or job_data[field] is None:
                return True
        
        # Check if optional fields are missing (but don't require detail for these)
        # We retrieve if any optional field is missing, but don't fail if detail unavailable
        for field in requirement.optional_fields:
            if field not in job_data or job_data[field] is None:
                return True
        
        return False
    
    def merge_detail(
        self,
        job_data: dict,
        detail_data: dict,
        requirement: DetailRequirement,
    ) -> dict:
        """Merge detail data into job data."""
        merged = job_data.copy()
        
        # Add required fields
        for field in requirement.required_fields:
            if field in detail_data:
                merged[field] = detail_data[field]
        
        # Add optional fields
        for field in requirement.optional_fields:
            if field in detail_data:
                merged[field] = detail_data[field]
            elif field not in merged:
                # Mark as unavailable
                merged[field] = None
        
        return merged


# ============================================================================
# Identity Reconciliation
# ============================================================================

class IdentityRole(str, Enum):
    """Role for each discovered identity."""
    
    EMITTED_CANDIDATE = "emitted_candidate"
    DUPLICATE_OBSERVATION = "duplicate_observation"
    FAILED_REQUIRED_DETAIL = "failed_required_detail"
    EXPLICITLY_SKIPPED = "explicitly_skipped"


@dataclass
class ReconciliationResult:
    """Result of identity reconciliation."""
    
    is_valid: bool
    discovered_ids: set[str] = field(default_factory=set)
    emitted_ids: set[str] = field(default_factory=set)
    duplicate_ids: set[str] = field(default_factory=set)
    failed_detail_ids: set[str] = field(default_factory=set)
    skipped_ids: set[str] = field(default_factory=set)
    
    # Errors
    missing_ids: set[str] = field(default_factory=set)
    overlapping_ids: set[str] = field(default_factory=set)
    unexplained_ids: set[str] = field(default_factory=set)


class IdentityReconciler:
    """Reconciles discovered job identities into exclusive roles.
    
    Every discovered identity must be in exactly one role:
    - emitted_candidate
    - duplicate_observation
    - failed_required_detail
    - explicitly_skipped
    """
    
    def reconcile(
        self,
        discovered_ids: list[str],
        emitted_ids: list[str],
        duplicate_ids: list[str],
        failed_detail_ids: list[str],
        skipped_ids: list[str],
    ) -> ReconciliationResult:
        """Reconcile identities into exclusive roles.
        
        Returns:
            ReconciliationResult with validation status
        """
        result = ReconciliationResult(
            is_valid=True,
            discovered_ids=set(discovered_ids),
            emitted_ids=set(emitted_ids),
            duplicate_ids=set(duplicate_ids),
            failed_detail_ids=set(failed_detail_ids),
            skipped_ids=set(skipped_ids),
        )
        
        # Check all role sets are disjoint
        all_role_ids = (
            result.emitted_ids |
            result.duplicate_ids |
            result.failed_detail_ids |
            result.skipped_ids
        )
        
        # Check for overlaps
        for id_val in all_role_ids:
            count = sum([
                id_val in result.emitted_ids,
                id_val in result.duplicate_ids,
                id_val in result.failed_detail_ids,
                id_val in result.skipped_ids,
            ])
            if count > 1:
                result.overlapping_ids.add(id_val)
                result.is_valid = False
        
        # Check discovered equals roles
        if result.discovered_ids != all_role_ids:
            result.missing_ids = result.discovered_ids - all_role_ids
            unexplained = all_role_ids - result.discovered_ids
            result.unexplained_ids = unexplained
            result.is_valid = False
        
        return result
