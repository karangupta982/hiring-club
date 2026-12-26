"""Evidence evaluation and enablement service.

This service implements evidence-gated enablement for global job board connectors,
ensuring sources can only be collected with current evidence and passing contract tests.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from job_aggregator.domain.source_classification import (
    CandidateClassification,
)
from job_aggregator.domain.evidence import (
    AccessEvidenceRecord,
    SourceContractTestRecord,
    EvidenceEvaluation,
    evaluate_evidence,
    compute_effective_limits,
)
from job_aggregator.domain.manifest import (
    SourceCoverageEntry,
    CoverageManifest,
    OperatingLimits,
)


@dataclass(frozen=True)
class EnablementDecision:
    """Decision about whether a source can be enabled for collection."""
    
    source_id: str
    enabled: bool
    reason: str
    
    # Evidence state
    has_evidence: bool = False
    evidence_current: bool = False
    has_contract_test: bool = False
    contract_test_passing: bool = False
    
    # Effective limits (if enabled)
    effective_limits: OperatingLimits | None = None
    
    # Policy outcome
    policy_outcome: Literal[
        "enabled",
        "evidence_pending",
        "evidence_expired",
        "contract_failed",
        "partner_only",
        "prohibited",
        "delegated",
    ] = "evidence_pending"


@dataclass(frozen=True)
class PolicyOutcome:
    """Non-enabled policy outcome with zero source requests."""
    
    source_id: str
    classification: CandidateClassification
    outcome: str  # Stable outcome code
    reason: str  # Human-readable reason
    request_count: int = 0  # Must be zero
    
    # Evidence references
    evidence_refs: tuple[str, ...] = ()


class EvidenceService:
    """Service for evidence evaluation and enablement decisions."""
    
    def __init__(
        self,
        manifest: CoverageManifest,
        evidence_records: dict[str, AccessEvidenceRecord],
        contract_tests: dict[str, SourceContractTestRecord],
    ):
        self.manifest = manifest
        self.evidence_records = evidence_records
        self.contract_tests = contract_tests
    
    def evaluate_enablement(
        self,
        source_id: str,
        as_of: datetime | None = None,
    ) -> EnablementDecision:
        """
        Evaluate whether a source can be enabled for collection.
        
        Requires:
        - Current matching access evidence
        - Passing matching source contract test
        - Enabled classification (not partner-only, prohibited, etc.)
        """
        # Get manifest entry
        entry = None
        for e in self.manifest.entries:
            if e.source_id == source_id:
                entry = e
                break
        
        if entry is None:
            return EnablementDecision(
                source_id=source_id,
                enabled=False,
                reason="Source not in manifest",
                policy_outcome="evidence_pending",
            )
        
        # Check classification first
        if entry.classification == CandidateClassification.PARTNER_ONLY:
            return EnablementDecision(
                source_id=source_id,
                enabled=False,
                reason="Requires commercial agreement or partner credential",
                policy_outcome="partner_only",
            )
        
        if entry.classification == CandidateClassification.PROHIBITED_EXCLUDED:
            return EnablementDecision(
                source_id=source_id,
                enabled=False,
                reason="Policy or technical controls prohibit collection",
                policy_outcome="prohibited",
            )
        
        if entry.classification == CandidateClassification.DELEGATED:
            return EnablementDecision(
                source_id=source_id,
                enabled=False,
                reason="Owned by another specification",
                policy_outcome="delegated",
            )
        
        if entry.classification == CandidateClassification.EVIDENCE_PENDING_DISABLED:
            return EnablementDecision(
                source_id=source_id,
                enabled=False,
                reason="Evidence missing, expired, or inconclusive",
                policy_outcome="evidence_pending",
            )
        
        # Must be ENABLED_WITH_VERIFIED_METHOD at this point
        if entry.classification != CandidateClassification.ENABLED_WITH_VERIFIED_METHOD:
            return EnablementDecision(
                source_id=source_id,
                enabled=False,
                reason=f"Unexpected classification: {entry.classification}",
                policy_outcome="evidence_pending",
            )
        
        # Get evidence record
        evidence = self.evidence_records.get(source_id)
        if evidence is None:
            return EnablementDecision(
                source_id=source_id,
                enabled=False,
                reason="No access evidence record found",
                has_evidence=False,
                policy_outcome="evidence_pending",
            )
        
        # Evaluate evidence currency
        evaluation = evaluate_evidence(
            evidence,
            intended_method="api",
            intended_redistribution_fields=("title", "location", "url"),
        )
        
        if not evaluation.can_enable:
            return EnablementDecision(
                source_id=source_id,
                enabled=False,
                reason=f"Evidence evaluation failed: {evaluation.evaluation_status}",
                has_evidence=True,
                evidence_current=False,
                policy_outcome="evidence_expired",
            )
        
        # Check contract test
        contract_key = f"{source_id}:{entry.connector_profile_id}"
        contract_test = self.contract_tests.get(contract_key)
        
        if contract_test is None:
            return EnablementDecision(
                source_id=source_id,
                enabled=False,
                reason="No contract test record found",
                has_evidence=True,
                evidence_current=True,
                has_contract_test=False,
                policy_outcome="contract_failed",
            )
        
        if not contract_test.passed:
            return EnablementDecision(
                source_id=source_id,
                enabled=False,
                reason=f"Contract test failed: {contract_test.failure_summary}",
                has_evidence=True,
                evidence_current=True,
                has_contract_test=True,
                contract_test_passing=False,
                policy_outcome="contract_failed",
            )
        
        # Compute effective limits
        effective_limits = compute_effective_limits(
            evidence_limits=evidence.operating_limits,
            manifest_limits=entry.operating_limits,
            run_limits=None,
        )
        
        # All checks passed - enabled!
        return EnablementDecision(
            source_id=source_id,
            enabled=True,
            reason="Evidence current and contract test passing",
            has_evidence=True,
            evidence_current=True,
            has_contract_test=True,
            contract_test_passing=True,
            effective_limits=effective_limits,
            policy_outcome="enabled",
        )
    
    def get_policy_outcome(
        self,
        source_id: str,
        as_of: datetime | None = None,
    ) -> PolicyOutcome:
        """
        Get stable policy outcome for non-enabled sources.
        
        These outcomes have zero source requests and are reportable.
        """
        decision = self.evaluate_enablement(source_id, as_of)
        
        # Get manifest entry for classification
        entry = None
        for e in self.manifest.entries:
            if e.source_id == source_id:
                entry = e
                break
        
        if entry is None:
            return PolicyOutcome(
                source_id=source_id,
                classification=CandidateClassification.EVIDENCE_PENDING_DISABLED,
                outcome="unknown",
                reason="Source not in manifest",
            )
        
        return PolicyOutcome(
            source_id=source_id,
            classification=entry.classification,
            outcome=decision.policy_outcome,
            reason=decision.reason,
            request_count=0,  # Zero requests for non-enabled
            evidence_refs=(entry.evidence_record_id,) if entry.evidence_record_id else (),
        )
    
    def reevaluate_before_collection(
        self,
        source_id: str,
    ) -> EnablementDecision:
        """
        Reevaluate evidence and classification before transport construction.
        
        This is called immediately before the first request to ensure
        evidence hasn't expired and classification hasn't changed.
        """
        return self.evaluate_enablement(source_id, datetime.now())
    
    def invalidate_on_change(
        self,
        source_id: str,
        change_type: Literal[
            "terms_changed",
            "behavior_changed",
            "method_changed",
            "redistribution_changed",
            "profile_version_changed",
            "evidence_version_changed",
        ],
    ) -> bool:
        """
        Determine if prior enablement should be invalidated due to changes.
        
        Returns True if enablement should be invalidated.
        """
        # Any change to these critical fields invalidates enablement
        return True  # Conservative: always invalidate on change


def create_zero_request_outcome(
    source_id: str,
    classification: CandidateClassification,
    reason: str,
) -> PolicyOutcome:
    """
    Create a policy outcome with zero source requests.
    
    Used for evidence-pending, partner-only, prohibited, and delegated sources.
    """
    outcome_map = {
        CandidateClassification.EVIDENCE_PENDING_DISABLED: "evidence_pending",
        CandidateClassification.PARTNER_ONLY: "partner_only",
        CandidateClassification.PROHIBITED_EXCLUDED: "prohibited",
        CandidateClassification.DELEGATED: "delegated",
    }
    
    return PolicyOutcome(
        source_id=source_id,
        classification=classification,
        outcome=outcome_map.get(classification, "unknown"),
        reason=reason,
        request_count=0,
    )
