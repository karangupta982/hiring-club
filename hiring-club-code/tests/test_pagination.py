"""Tests for pagination and detail retrieval.

Tests Task 5.1-5.3: Pagination strategies, details, reconciliation.
Requirements: 5.1-5.8
"""

import pytest

from job_aggregator.services.pagination import (
    PaginationEngine,
    PaginationType,
    PaginationResult,
    DetailRetriever,
    DetailRequirement,
    IdentityReconciler,
)


class TestPaginationEngine:
    """Test pagination strategies."""
    
    def test_no_pagination_single_request(self):
        """No pagination makes single request."""
        engine = PaginationEngine()
        state = engine.initialize_state(PaginationType.NONE)
        
        assert engine.should_fetch_next(state)
        
        # Process response
        result = PaginationResult(success=True, page_data=[{"id": 1}])
        should_continue = engine.process_response(state, result)
        
        assert not should_continue
        assert state.is_complete
        assert state.termination_reason == "no_pagination"
    
    def test_page_pagination_multiple_pages(self):
        """Page pagination continues until last page."""
        engine = PaginationEngine()
        state = engine.initialize_state(PaginationType.PAGE, page_size=2)
        
        # Page 0
        assert engine.should_fetch_next(state)
        result = PaginationResult(success=True, page_data=[{"id": 1}, {"id": 2}])
        should_continue = engine.process_response(state, result)
        assert should_continue
        
        # Page 1
        assert engine.should_fetch_next(state)
        result = PaginationResult(
            success=True,
            page_data=[{"id": 3}],
            is_last_page=True
        )
        should_continue = engine.process_response(state, result)
        
        assert not should_continue
        assert state.is_complete
        assert state.pages_fetched == 2
    
    def test_offset_pagination_partial_page_terminates(self):
        """Offset pagination terminates on partial page."""
        engine = PaginationEngine()
        state = engine.initialize_state(PaginationType.OFFSET, page_size=10)
        
        # First page (full)
        result = PaginationResult(success=True, page_data=[{"id": i} for i in range(10)])
        should_continue = engine.process_response(state, result)
        assert should_continue
        assert state.current_offset == 10
        
        # Second page (partial - only 5 items)
        result = PaginationResult(success=True, page_data=[{"id": i} for i in range(5)])
        should_continue = engine.process_response(state, result)
        
        assert not should_continue
        assert state.is_complete
        assert state.termination_reason == "partial_page_received"
    
    def test_cursor_pagination_until_no_cursor(self):
        """Cursor pagination continues until no next cursor."""
        engine = PaginationEngine()
        state = engine.initialize_state(PaginationType.CURSOR)
        
        # First page
        result = PaginationResult(
            success=True,
            page_data=[{"id": 1}],
            next_cursor="cursor1"
        )
        should_continue = engine.process_response(state, result)
        assert should_continue
        assert state.current_cursor == "cursor1"
        
        # Second page
        result = PaginationResult(
            success=True,
            page_data=[{"id": 2}],
            next_cursor="cursor2"
        )
        should_continue = engine.process_response(state, result)
        assert should_continue
        
        # Last page (no cursor)
        result = PaginationResult(
            success=True,
            page_data=[{"id": 3}],
            next_cursor=None
        )
        should_continue = engine.process_response(state, result)
        
        assert not should_continue
        assert state.termination_reason == "no_next_cursor"
    
    def test_cursor_loop_detection(self):
        """Cursor pagination detects loops."""
        engine = PaginationEngine()
        state = engine.initialize_state(PaginationType.CURSOR)
        
        # First page
        result = PaginationResult(
            success=True,
            page_data=[{"id": 1}],
            next_cursor="cursor1"
        )
        engine.process_response(state, result)
        
        # Second page with repeated cursor
        result = PaginationResult(
            success=True,
            page_data=[{"id": 2}],
            next_cursor="cursor1"  # Loop!
        )
        should_continue = engine.process_response(state, result)
        
        assert not should_continue
        assert state.termination_reason == "cursor_loop_detected"
    
    def test_declared_total_pagination(self):
        """Declared total pagination stops at total."""
        engine = PaginationEngine()
        state = engine.initialize_state(PaginationType.DECLARED_TOTAL, page_size=5)
        
        # First page with total
        result = PaginationResult(
            success=True,
            page_data=[{"id": i} for i in range(5)],
            total_available=12
        )
        should_continue = engine.process_response(state, result)
        assert should_continue
        assert state.declared_total == 12
        
        # Second page
        result = PaginationResult(
            success=True,
            page_data=[{"id": i} for i in range(5, 10)],
            total_available=12
        )
        should_continue = engine.process_response(state, result)
        assert should_continue
        
        # Third page (reaches total)
        result = PaginationResult(
            success=True,
            page_data=[{"id": i} for i in range(10, 12)],
            total_available=12
        )
        should_continue = engine.process_response(state, result)
        
        assert not should_continue
        assert state.termination_reason == "declared_total_reached"
    
    def test_inconsistent_total_fails(self):
        """Inconsistent declared total causes failure."""
        engine = PaginationEngine()
        state = engine.initialize_state(PaginationType.DECLARED_TOTAL)
        
        # First page
        result = PaginationResult(
            success=True,
            page_data=[{"id": 1}],
            total_available=10
        )
        engine.process_response(state, result)
        
        # Second page with different total
        result = PaginationResult(
            success=True,
            page_data=[{"id": 2}],
            total_available=20  # Changed!
        )
        should_continue = engine.process_response(state, result)
        
        assert not should_continue
        assert state.termination_reason == "inconsistent_total"
    
    def test_safety_limit_stops_pagination(self):
        """Safety limit stops pagination."""
        engine = PaginationEngine()
        state = engine.initialize_state(
            PaginationType.PAGE,
            page_size=100,
            safety_limit=250
        )
        
        # Page 0 (100 items)
        result = PaginationResult(success=True, page_data=[{"id": i} for i in range(100)])
        engine.process_response(state, result)
        
        # Page 1 (100 items)
        result = PaginationResult(success=True, page_data=[{"id": i} for i in range(100)])
        engine.process_response(state, result)
        
        # Page 2 (100 items - would exceed limit)
        result = PaginationResult(success=True, page_data=[{"id": i} for i in range(100)])
        should_continue = engine.process_response(state, result)
        
        # Should stop due to safety limit
        assert not should_continue
        assert state.termination_reason == "safety_limit_reached"
    
    def test_empty_page_terminates(self):
        """Empty page causes termination."""
        engine = PaginationEngine()
        state = engine.initialize_state(PaginationType.PAGE)
        
        # First page with data
        result = PaginationResult(success=True, page_data=[{"id": 1}])
        engine.process_response(state, result)
        
        # Empty page
        result = PaginationResult(success=True, page_data=[])
        should_continue = engine.process_response(state, result)
        
        assert not should_continue
        assert state.termination_reason == "empty_page"
    
    def test_prepare_request_params(self):
        """Request params prepared correctly for each type."""
        engine = PaginationEngine()
        
        # Page
        state = engine.initialize_state(PaginationType.PAGE)
        state.current_page = 2
        params = engine.prepare_request_params(state)
        assert params["page"] == 2
        assert params["limit"] == 50
        
        # Offset
        state = engine.initialize_state(PaginationType.OFFSET)
        state.current_offset = 100
        params = engine.prepare_request_params(state)
        assert params["offset"] == 100
        assert params["limit"] == 50
        
        # Cursor
        state = engine.initialize_state(PaginationType.CURSOR)
        state.current_cursor = "abc123"
        params = engine.prepare_request_params(state)
        assert params["cursor"] == "abc123"


class TestDetailRetriever:
    """Test detail retrieval."""
    
    def test_needs_detail_when_required_field_missing(self):
        """Needs detail when required field missing."""
        retriever = DetailRetriever()
        requirement = DetailRequirement(
            required_fields=("description",),
            detail_url_template="https://api.com/jobs/{id}"
        )
        
        job = {"id": "123", "title": "Engineer"}
        
        needs = retriever.needs_detail(job, requirement)
        assert needs
    
    def test_no_detail_when_all_fields_present(self):
        """No detail needed when all fields present."""
        retriever = DetailRetriever()
        requirement = DetailRequirement(
            required_fields=("description",),
            detail_url_template="https://api.com/jobs/{id}"
        )
        
        job = {"id": "123", "title": "Engineer", "description": "Great job"}
        
        needs = retriever.needs_detail(job, requirement)
        assert not needs
    
    def test_merge_detail_adds_fields(self):
        """Merge detail adds missing fields."""
        retriever = DetailRetriever()
        requirement = DetailRequirement(
            required_fields=("description",),
            optional_fields=("salary",)
        )
        
        job = {"id": "123", "title": "Engineer"}
        detail = {"description": "Great job", "salary": "$100k"}
        
        merged = retriever.merge_detail(job, detail, requirement)
        
        assert merged["id"] == "123"
        assert merged["title"] == "Engineer"
        assert merged["description"] == "Great job"
        assert merged["salary"] == "$100k"
    
    def test_merge_detail_marks_missing_optional_as_null(self):
        """Missing optional fields marked as null."""
        retriever = DetailRetriever()
        requirement = DetailRequirement(
            optional_fields=("salary", "location")
        )
        
        job = {"id": "123"}
        detail = {"salary": "$100k"}  # location missing
        
        merged = retriever.merge_detail(job, detail, requirement)
        
        assert merged["salary"] == "$100k"
        assert merged["location"] is None


class TestIdentityReconciler:
    """Test identity reconciliation."""
    
    def test_valid_reconciliation(self):
        """Valid reconciliation with all roles."""
        reconciler = IdentityReconciler()
        
        result = reconciler.reconcile(
            discovered_ids=["1", "2", "3", "4", "5"],
            emitted_ids=["1", "2"],
            duplicate_ids=["3"],
            failed_detail_ids=["4"],
            skipped_ids=["5"],
        )
        
        assert result.is_valid
        assert len(result.missing_ids) == 0
        assert len(result.overlapping_ids) == 0
    
    def test_missing_identity_fails(self):
        """Missing identity in roles fails."""
        reconciler = IdentityReconciler()
        
        result = reconciler.reconcile(
            discovered_ids=["1", "2", "3"],
            emitted_ids=["1"],
            duplicate_ids=["2"],
            failed_detail_ids=[],
            skipped_ids=[],  # 3 is missing!
        )
        
        assert not result.is_valid
        assert "3" in result.missing_ids
    
    def test_unexplained_identity_fails(self):
        """Unexplained identity (not discovered) fails."""
        reconciler = IdentityReconciler()
        
        result = reconciler.reconcile(
            discovered_ids=["1", "2"],
            emitted_ids=["1", "2", "3"],  # 3 not discovered!
            duplicate_ids=[],
            failed_detail_ids=[],
            skipped_ids=[],
        )
        
        assert not result.is_valid
        assert "3" in result.unexplained_ids
    
    def test_overlapping_roles_fails(self):
        """Identity in multiple roles fails."""
        reconciler = IdentityReconciler()
        
        result = reconciler.reconcile(
            discovered_ids=["1", "2"],
            emitted_ids=["1"],
            duplicate_ids=["1"],  # 1 in both emitted and duplicate!
            failed_detail_ids=[],
            skipped_ids=["2"],
        )
        
        assert not result.is_valid
        assert "1" in result.overlapping_ids
