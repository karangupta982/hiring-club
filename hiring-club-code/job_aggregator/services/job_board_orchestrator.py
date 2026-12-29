"""Job board collection orchestrator.

Orchestrates evidence-gated collection from job board connectors.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from job_aggregator.domain.manifest import CoverageManifest
from job_aggregator.domain.evidence import AccessEvidenceRecord, SourceContractTestRecord
from job_aggregator.domain.source_classification import CandidateClassification
from job_aggregator.services.evidence_service import EvidenceService, PolicyOutcome
from job_aggregator.services.coverage_reporter import generate_coverage_json
from job_aggregator.services.http_connector import create_http_connector
from job_aggregator.data.connector_profiles_data import get_profile_for_source


@dataclass(frozen=True)
class JobBoardCollectionResult:
    """Result of job board collection run."""
    
    run_id: str
    started_at: str
    completed_at: str
    
    # Selection
    sources_selected: int
    sources_enabled: int
    sources_zero_request: int
    
    # Execution
    sources_executed: int
    sources_succeeded: int
    sources_failed: int
    
    # Jobs
    total_jobs_collected: int
    
    # Policy outcomes
    policy_outcomes: list[PolicyOutcome]
    
    # Coverage report (53 rows)
    coverage: dict
    
    # Errors
    errors: list[str]


class JobBoardOrchestrator:
    """Orchestrator for job board collection."""
    
    def __init__(
        self,
        manifest: CoverageManifest,
        evidence_records: dict[str, AccessEvidenceRecord],
        contract_tests: dict[str, SourceContractTestRecord],
        credentials: dict[str, str] | None = None,
        max_pages_per_source: int | None = None,
    ):
        self.manifest = manifest
        self.evidence_service = EvidenceService(
            manifest, evidence_records, contract_tests
        )
        self.evidence_records = evidence_records
        self.contract_tests = contract_tests
        self.credentials = credentials or {}
        self.max_pages_per_source = max_pages_per_source
    
    def run_job_board_collection(
        self,
        source_selection: list[str] | None = None,
        run_mode: Literal["all_enabled", "specific"] = "all_enabled",
    ) -> JobBoardCollectionResult:
        """Run job board collection with evidence gating.
        
        Args:
            source_selection: Optional list of specific source IDs to collect
            run_mode: Collection mode ("all_enabled" or "specific")
        
        Returns:
            JobBoardCollectionResult with collection outcomes and coverage
        """
        run_id = f"job-board-run-{datetime.now().isoformat()}"
        started_at = datetime.now()
        
        errors = []
        policy_outcomes = []
        run_results = {}
        
        # Determine source selection
        if run_mode == "all_enabled":
            # Select all enabled sources
            selected_sources = [
                entry.source_id
                for entry in self.manifest.entries
                if entry.classification == CandidateClassification.ENABLED_WITH_VERIFIED_METHOD
            ]
        elif run_mode == "specific":
            # Use provided selection
            selected_sources = source_selection or []
        else:
            raise ValueError(f"Unknown run_mode: {run_mode}")
        
        sources_selected = len(selected_sources)
        sources_enabled = 0
        sources_zero_request = 0
        sources_executed = 0
        sources_succeeded = 0
        sources_failed = 0
        total_jobs_collected = 0
        
        # Process each selected source
        for source_id in selected_sources:
            # Evaluate enablement
            decision = self.evidence_service.evaluate_enablement(source_id)
            
            if decision.enabled:
                sources_enabled += 1
                
                # Execute HTTP collection using real connector
                try:
                    # Get connector profile for source
                    profile = get_profile_for_source(source_id)
                    
                    if profile:
                        # Create HTTP connector with profile
                        connector = create_http_connector(
                            profile,
                            credentials=self.credentials,
                            max_pages=self.max_pages_per_source,
                        )
                        
                        # Run collection
                        collection_result = connector.collect()
                        
                        if collection_result.success:
                            result = {
                                "status": "complete",
                                "timestamp": datetime.now().isoformat(),
                                "jobs_collected": collection_result.records_collected,
                                "pages_fetched": collection_result.pages_fetched,
                                "duration_ms": collection_result.duration_ms,
                            }
                            run_results[source_id] = result
                            total_jobs_collected += collection_result.records_collected
                            sources_succeeded += 1
                        else:
                            errors.append(f"Source {source_id} collection failed: {collection_result.errors}")
                            sources_failed += 1
                    else:
                        # No profile available - skip
                        result = {
                            "status": "skipped",
                            "reason": "no_profile",
                            "timestamp": datetime.now().isoformat(),
                        }
                        run_results[source_id] = result
                        sources_succeeded += 1  # Skipped counts as success
                    
                    sources_executed += 1
                    
                except Exception as e:
                    errors.append(f"Source {source_id} failed: {str(e)}")
                    sources_executed += 1
                    sources_failed += 1
            else:
                # Non-enabled source - record policy outcome
                sources_zero_request += 1
                outcome = self.evidence_service.get_policy_outcome(source_id)
                policy_outcomes.append(outcome)
        
        # Generate coverage report
        coverage = generate_coverage_json(
            self.manifest,
            self.evidence_records,
            self.contract_tests,
            run_results,
        )
        
        completed_at = datetime.now()
        
        return JobBoardCollectionResult(
            run_id=run_id,
            started_at=started_at.isoformat(),
            completed_at=completed_at.isoformat(),
            sources_selected=sources_selected,
            sources_enabled=sources_enabled,
            sources_zero_request=sources_zero_request,
            sources_executed=sources_executed,
            sources_succeeded=sources_succeeded,
            sources_failed=sources_failed,
            total_jobs_collected=total_jobs_collected,
            policy_outcomes=policy_outcomes,
            coverage=coverage,
            errors=errors,
        )


def run_job_board_collection(
    manifest: CoverageManifest,
    evidence_records: dict[str, AccessEvidenceRecord],
    contract_tests: dict[str, SourceContractTestRecord],
    source_selection: list[str] | None = None,
    run_mode: Literal["all_enabled", "specific"] = "all_enabled",
    credentials: dict[str, str] | None = None,
    max_pages_per_source: int | None = None,
) -> JobBoardCollectionResult:
    """Convenience function to run job board collection.
    
    Args:
        manifest: Coverage manifest
        evidence_records: Evidence registry
        contract_tests: Contract test registry
        source_selection: Optional specific sources
        run_mode: "all_enabled" or "specific"
        credentials: Optional API credentials
        max_pages_per_source: Optional max pages per source
    
    Returns:
        JobBoardCollectionResult
    """
    orchestrator = JobBoardOrchestrator(
        manifest, evidence_records, contract_tests, credentials, max_pages_per_source
    )
    return orchestrator.run_job_board_collection(source_selection, run_mode)
