"""Tests for request control and discovery.

Tests Task 3.1-3.3: Request gate, discovery frontier, trace validation.
Requirements: 3.1-3.10, 6.5
"""

import pytest
from threading import Thread
import time

from job_aggregator.domain.company_coverage import RequestStopReason
from job_aggregator.services.request_control import (
    RequestGate,
    RequestScope,
    RequestPath,
    RequestEvent,
    RequestTraceValidator,
    DiscoveryFrontier,
)


class TestRequestGate:
    """Test atomic request gate."""
    
    def test_permits_granted_before_stop(self):
        """Permits granted when not stopped."""
        gate = RequestGate()
        scope = RequestScope(run_id="run1", row_id="row1", career_source_id="src1")
        
        granted, sequence, _ = gate.request_permit(scope, RequestPath.DISCOVERY)
        
        assert granted
        assert sequence is not None
    
    def test_start_recorded_with_valid_permit(self):
        """Start recorded when permit valid."""
        gate = RequestGate()
        scope = RequestScope(run_id="run1", row_id="row1", career_source_id="src1")
        
        _, permit_seq, _ = gate.request_permit(scope, RequestPath.DISCOVERY)
        started = gate.record_start(scope, RequestPath.DISCOVERY, permit_seq)
        
        assert started
    
    def test_permits_denied_after_stop(self):
        """Permits denied after stop established."""
        gate = RequestGate()
        scope = RequestScope(run_id="run1", row_id="row1", career_source_id="src1")
        
        # Establish stop
        gate.establish_stop(scope, RequestStopReason.POLICY_DENIED, "test")
        
        # Try to get permit
        granted, _, reason = gate.request_permit(scope, RequestPath.DISCOVERY)
        
        assert not granted
        assert "stopped" in reason
    
    def test_start_cancelled_after_stop(self):
        """Start cancelled if stop established between permit and start."""
        gate = RequestGate()
        scope = RequestScope(run_id="run1", row_id="row1", career_source_id="src1")
        
        # Get permit
        _, permit_seq, _ = gate.request_permit(scope, RequestPath.DISCOVERY)
        
        # Establish stop
        gate.establish_stop(scope, RequestStopReason.CAPTCHA_DETECTED, "test")
        
        # Try to start
        started = gate.record_start(scope, RequestPath.DISCOVERY, permit_seq)
        
        assert not started
    
    def test_stop_state_persists(self):
        """Stop state persists and can be retrieved."""
        gate = RequestGate()
        scope = RequestScope(run_id="run1", row_id="row1", career_source_id="src1")
        
        stop = gate.establish_stop(scope, RequestStopReason.LOGIN_REQUIRED, "test_evidence")
        
        assert gate.is_stopped(scope)
        retrieved = gate.get_stop_state(scope)
        assert retrieved is not None
        assert retrieved.reason == RequestStopReason.LOGIN_REQUIRED
    
    def test_complete_recorded(self):
        """Completion recorded in trace."""
        gate = RequestGate()
        scope = RequestScope(run_id="run1", row_id="row1", career_source_id="src1")
        
        _, permit_seq, _ = gate.request_permit(scope, RequestPath.LISTING)
        gate.record_start(scope, RequestPath.LISTING, permit_seq)
        gate.record_complete(scope, RequestPath.LISTING)
        
        trace = gate.get_trace()
        completed_events = [e for e in trace if e.event == RequestEvent.COMPLETED]
        assert len(completed_events) == 1
    
    def test_concurrent_permits_serialized(self):
        """Concurrent permit requests are serialized."""
        gate = RequestGate()
        scope1 = RequestScope(run_id="run1", row_id="row1", career_source_id="src1")
        scope2 = RequestScope(run_id="run1", row_id="row2", career_source_id="src2")
        
        sequences = []
        
        def get_permit(scope):
            _, seq, _ = gate.request_permit(scope, RequestPath.DISCOVERY)
            sequences.append(seq)
        
        t1 = Thread(target=get_permit, args=(scope1,))
        t2 = Thread(target=get_permit, args=(scope2,))
        
        t1.start()
        t2.start()
        t1.join()
        t2.join()
        
        # Should have different sequences
        assert len(sequences) == 2
        assert len(set(sequences)) == 2  # All unique


class TestRequestTraceValidator:
    """Test request trace validation."""
    
    def test_valid_trace_passes(self):
        """Valid trace with no violations passes."""
        gate = RequestGate()
        scope = RequestScope(run_id="run1", row_id="row1", career_source_id="src1")
        
        _, permit_seq, _ = gate.request_permit(scope, RequestPath.DISCOVERY)
        gate.record_start(scope, RequestPath.DISCOVERY, permit_seq)
        gate.record_complete(scope, RequestPath.DISCOVERY)
        
        trace = gate.get_trace()
        validator = RequestTraceValidator()
        
        is_valid, violations = validator.validate_trace(trace, {})
        
        assert is_valid
        assert len(violations) == 0
    
    def test_start_after_stop_violation(self):
        """Start after stop is violation."""
        gate = RequestGate()
        scope = RequestScope(run_id="run1", row_id="row1", career_source_id="src1")
        
        # Get permit
        _, permit_seq, _ = gate.request_permit(scope, RequestPath.DISCOVERY)
        
        # Start
        gate.record_start(scope, RequestPath.DISCOVERY, permit_seq)
        
        # Establish stop
        stop = gate.establish_stop(scope, RequestStopReason.ACCESS_DENIED, "test")
        
        # Manually inject a start after stop (simulating bug)
        # In real code, this shouldn't happen, but we test the validator
        from job_aggregator.services.request_control import RequestTraceEvent
        gate._trace_events.append(RequestTraceEvent(
            sequence=gate._next_sequence(),
            scope=scope,
            path=RequestPath.PAGINATION,
            event=RequestEvent.STARTED,
        ))
        
        trace = gate.get_trace()
        validator = RequestTraceValidator()
        stop_states = {str(scope): stop}
        
        is_valid, violations = validator.validate_trace(trace, stop_states)
        
        assert not is_valid
        assert len(violations) > 0
        assert violations[0].violation_type == "start_after_stop"


class TestDiscoveryFrontier:
    """Test discovery frontier."""
    
    def test_initial_supplied_url_in_frontier(self):
        """Supplied URL is initial frontier."""
        frontier = DiscoveryFrontier("https://example.com/careers")
        
        location = frontier.get_next_location()
        
        assert location is not None
        assert location.url == "https://example.com/careers"
        assert location.source == "supplied"
    
    def test_frontier_exhausted_after_last_location(self):
        """Frontier exhausted when empty."""
        frontier = DiscoveryFrontier("https://example.com/careers")
        
        frontier.get_next_location()
        next_loc = frontier.get_next_location()
        
        assert next_loc is None
        assert frontier.is_exhausted()
    
    def test_same_domain_redirect_accepted(self):
        """Same-domain redirect added to frontier."""
        frontier = DiscoveryFrontier("https://example.com/careers")
        
        added = frontier.add_redirect("https://example.com/jobs", "redirect_evidence")
        
        assert added
        
        # Get supplied URL
        frontier.get_next_location()
        
        # Get redirect
        redirect_loc = frontier.get_next_location()
        assert redirect_loc is not None
        assert redirect_loc.url == "https://example.com/jobs"
    
    def test_cross_domain_redirect_rejected(self):
        """Cross-domain redirect rejected (without verification)."""
        frontier = DiscoveryFrontier("https://example.com/careers")
        
        added = frontier.add_redirect("https://other-domain.com/jobs", "redirect_evidence")
        
        assert not added
    
    def test_unsafe_scheme_rejected(self):
        """Unsafe scheme (ftp, file) rejected."""
        frontier = DiscoveryFrontier("https://example.com/careers")
        
        added = frontier.add_redirect("ftp://example.com/jobs", "redirect")
        
        assert not added
    
    def test_private_ip_rejected(self):
        """Private IP addresses rejected."""
        frontier = DiscoveryFrontier("https://example.com/careers")
        
        added = frontier.add_redirect("https://192.168.1.1/jobs", "redirect")
        
        assert not added
    
    def test_localhost_rejected(self):
        """Localhost rejected."""
        frontier = DiscoveryFrontier("https://example.com/careers")
        
        added = frontier.add_redirect("https://localhost/jobs", "redirect")
        
        assert not added
    
    def test_registered_endpoint_added(self):
        """Registered endpoint from observed identifier added."""
        frontier = DiscoveryFrontier("https://example.com/careers")
        
        added = frontier.add_registered_endpoint(
            "https://api.ats.com/v1/company123/jobs",
            "company123",
            "observed_from_page",
        )
        
        assert added
    
    def test_attempted_locations_tracked(self):
        """Attempted locations tracked."""
        frontier = DiscoveryFrontier("https://example.com/careers")
        
        frontier.get_next_location()
        
        attempted = frontier.get_attempted_locations()
        
        assert len(attempted) == 1
        assert "https://example.com/careers" in attempted
