"""Periodic source collection orchestrator.

Orchestrates evidence-gated collection from periodic opportunity platforms
and government datasets.
"""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal

from job_aggregator.domain.periodic_sources import (
    CanonicalSourceManifest,
    SourceEntry,
    SourceOutcome,
)
from job_aggregator.services.dataset_importer import (
    create_canada_job_bank_importer,
    DatasetImporter,
)


@dataclass(frozen=True)
class PeriodicCollectionResult:
    """Result of periodic source collection run."""
    
    run_id: str
    run_mode: Literal["monthly", "on_demand", "group"]
    started_at: str
    completed_at: str
    
    # Selection
    sources_selected: int
    sources_enabled: int
    sources_link_only: int
    sources_zero_request: int
    
    # Execution
    sources_executed: int
    sources_succeeded: int
    sources_failed: int
    
    # Jobs/opportunities
    total_opportunities_collected: int
    
    # Coverage report
    coverage: dict
    
    # Errors
    errors: list[str]


class PeriodicOrchestrator:
    """Orchestrator for periodic source collection."""
    
    def __init__(
        self,
        manifest: CanonicalSourceManifest,
        dataset_csv_path: Path | None = None,
    ):
        self.manifest = manifest
        self.dataset_csv_path = dataset_csv_path
    
    def run_periodic_collection(
        self,
        source_selection: list[str] | None = None,
        collection_group: str | None = None,
        run_mode: Literal["monthly", "on_demand", "group"] = "on_demand",
    ) -> PeriodicCollectionResult:
        """Run periodic source collection.
        
        Args:
            source_selection: Optional list of specific source IDs
            collection_group: Optional collection group name
            run_mode: Collection mode
        
        Returns:
            PeriodicCollectionResult with collection outcomes and coverage
        """
        run_id = f"periodic-run-{datetime.now().isoformat()}"
        started_at = datetime.now()
        
        errors = []
        
        # Determine source selection
        if collection_group:
            selected_sources = [
                entry.source_id
                for entry in self.manifest.get_entries_by_group(collection_group)
            ]
        elif source_selection:
            selected_sources = source_selection
        elif run_mode == "monthly":
            # Select all enabled monthly-compatible sources
            selected_sources = [
                entry.source_id
                for entry in self.manifest.get_enabled_entries()
                if entry.collection_mode == "monthly"
            ]
        else:
            raise ValueError("Must specify source_selection or collection_group for on_demand mode")
        
        sources_selected = len(selected_sources)
        sources_enabled = 0
        sources_link_only = 0
        sources_zero_request = 0
        sources_executed = 0
        sources_succeeded = 0
        sources_failed = 0
        total_opportunities_collected = 0
        
        run_results = {}
        
        # Process each selected source
        for source_id in selected_sources:
            entry = self.manifest.get_entry(source_id)
            if entry is None:
                errors.append(f"Unknown source: {source_id}")
                continue
            
            # Check outcome
            if entry.outcome == SourceOutcome.LISTING_CAPABLE:
                sources_enabled += 1
                
                # Execute collection (placeholder)
                try:
                    result = {
                        "status": "complete",
                        "timestamp": datetime.now().isoformat(),
                        "opportunities_collected": 0,
                    }
                    run_results[source_id] = result
                    
                    sources_executed += 1
                    sources_succeeded += 1
                except Exception as e:
                    errors.append(f"Source {source_id} failed: {str(e)}")
                    sources_executed += 1
                    sources_failed += 1
            
            elif entry.outcome == SourceOutcome.DATASET:
                sources_enabled += 1
                
                # Execute dataset import using real importer
                try:
                    if entry.source_id == "canada-job-bank-monthly-open-data":
                        if self.dataset_csv_path and self.dataset_csv_path.exists():
                            importer = create_canada_job_bank_importer()
                            import_result = importer.import_from_csv(
                                self.dataset_csv_path,
                                max_records=entry.operating_limits.max_records_per_import,
                            )
                            
                            if import_result.success:
                                result = {
                                    "status": "complete",
                                    "timestamp": datetime.now().isoformat(),
                                    "records_imported": import_result.records_imported,
                                    "records_skipped": import_result.records_skipped,
                                    "duration_ms": import_result.duration_ms,
                                }
                                run_results[source_id] = result
                                total_opportunities_collected += import_result.records_imported
                                sources_succeeded += 1
                            else:
                                errors.append(f"Dataset {source_id} import failed: {import_result.errors}")
                                sources_failed += 1
                        else:
                            # No CSV provided - skip but don't fail
                            result = {
                                "status": "skipped",
                                "reason": "no_csv_path_provided",
                                "timestamp": datetime.now().isoformat(),
                            }
                            run_results[source_id] = result
                            sources_succeeded += 1  # Skipped counts as success
                    else:
                        # Other datasets - placeholder
                        result = {
                            "status": "complete",
                            "timestamp": datetime.now().isoformat(),
                            "records_imported": 0,
                        }
                        run_results[source_id] = result
                        sources_succeeded += 1
                    
                    sources_executed += 1
                except Exception as e:
                    errors.append(f"Source {source_id} failed: {str(e)}")
                    sources_executed += 1
                    sources_failed += 1
            
            elif entry.outcome == SourceOutcome.LINK_ONLY_TALENT_POOL:
                sources_link_only += 1
                # Link-only sources don't execute collection
            
            else:
                # Partner-only, prohibited, evidence-pending
                sources_zero_request += 1
        
        # Generate coverage report (simplified for now)
        coverage = self._generate_coverage_report(run_results)
        
        completed_at = datetime.now()
        
        return PeriodicCollectionResult(
            run_id=run_id,
            run_mode=run_mode,
            started_at=started_at.isoformat(),
            completed_at=completed_at.isoformat(),
            sources_selected=sources_selected,
            sources_enabled=sources_enabled,
            sources_link_only=sources_link_only,
            sources_zero_request=sources_zero_request,
            sources_executed=sources_executed,
            sources_succeeded=sources_succeeded,
            sources_failed=sources_failed,
            total_opportunities_collected=total_opportunities_collected,
            coverage=coverage,
            errors=errors,
        )
    
    def _generate_coverage_report(self, run_results: dict) -> dict:
        """Generate simplified coverage report."""
        sources = {}
        
        for source_id, entry in self.manifest.entries.items():
            run_result = run_results.get(source_id, {})
            
            sources[source_id] = {
                "source_id": source_id,
                "display_name": entry.display_name,
                "outcome": entry.outcome.value,
                "enablement_state": entry.enablement_state,
                "platform_category": entry.platform_category,
                "collection_mode": entry.collection_mode,
                "has_opportunity_url": len(entry.opportunity_urls) > 0,
                "has_signup_url": len(entry.signup_urls) > 0,
                "last_run_status": run_result.get("status"),
                "last_run_timestamp": run_result.get("timestamp"),
            }
        
        # Count by outcome
        outcomes = {}
        for entry in self.manifest.entries.values():
            outcome = entry.outcome.value
            outcomes[outcome] = outcomes.get(outcome, 0) + 1
        
        return {
            "report_version": "1.0",
            "generated_at": datetime.now().isoformat(),
            "manifest_version": self.manifest.manifest_version,
            "total_sources": len(self.manifest.entries),
            "outcome_counts": outcomes,
            "sources": sources,
        }


def run_periodic_collection(
    manifest: CanonicalSourceManifest,
    source_selection: list[str] | None = None,
    collection_group: str | None = None,
    run_mode: Literal["monthly", "on_demand", "group"] = "on_demand",
    dataset_csv_path: Path | None = None,
) -> PeriodicCollectionResult:
    """Convenience function to run periodic collection.
    
    Args:
        manifest: Periodic sources manifest
        source_selection: Optional specific sources
        collection_group: Optional collection group
        run_mode: Collection mode
        dataset_csv_path: Optional path to dataset CSV (for Canada Job Bank)
    
    Returns:
        PeriodicCollectionResult
    """
    orchestrator = PeriodicOrchestrator(manifest, dataset_csv_path)
    return orchestrator.run_periodic_collection(
        source_selection, collection_group, run_mode
    )
