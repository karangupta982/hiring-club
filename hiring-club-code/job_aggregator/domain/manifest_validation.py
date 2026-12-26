"""Manifest version and removal validation.

This module implements manifest versioning logic and validates that sources
cannot be silently dropped without approved removal records.
"""

from dataclasses import dataclass
from datetime import datetime

from job_aggregator.domain.manifest import (
    ApprovedRemovalRecord,
    CoverageManifest,
)


# ============================================================================
# Validation Results
# ============================================================================

@dataclass(frozen=True)
class ManifestComparisonResult:
    """Result of comparing two manifest versions."""
    
    # Sources in current but not in previous
    added_sources: frozenset[str]
    
    # Sources in previous but not in current
    removed_sources: frozenset[str]
    
    # Sources that changed classification
    reclassified_sources: frozenset[str]
    
    # Validation errors
    errors: tuple[str, ...]
    
    @property
    def is_valid(self) -> bool:
        """Check if comparison is valid (no errors)."""
        return len(self.errors) == 0


# ============================================================================
# Version Comparison
# ============================================================================

def compare_manifest_versions(
    current: CoverageManifest,
    previous: CoverageManifest | None,
) -> ManifestComparisonResult:
    """Compare current manifest with previous version.
    
    Validates that:
    1. Sources cannot be removed without approved removal records
    2. Reclassifications are tracked
    3. Additions are recorded
    
    Args:
        current: Current manifest version
        previous: Previous manifest version (None if this is the first version)
    
    Returns:
        ManifestComparisonResult with added/removed/reclassified sources and any errors
    """
    if previous is None:
        # First version - no comparison needed
        current_ids = {entry.source_id for entry in current.entries}
        return ManifestComparisonResult(
            added_sources=frozenset(current_ids),
            removed_sources=frozenset(),
            reclassified_sources=frozenset(),
            errors=(),
        )
    
    # Build ID sets
    current_ids = {entry.source_id for entry in current.entries}
    previous_ids = {entry.source_id for entry in previous.entries}
    
    # Find changes
    added = current_ids - previous_ids
    removed = previous_ids - current_ids
    
    # Find reclassifications
    reclassified = set()
    for source_id in current_ids & previous_ids:
        current_entry = current.get_entry(source_id)
        previous_entry = previous.get_entry(source_id)
        if current_entry and previous_entry:
            if current_entry.classification != previous_entry.classification:
                reclassified.add(source_id)
    
    # Validate removals have approved records
    errors = []
    for removed_id in removed:
        # Check if there's an approved removal record
        has_approval = any(
            record.source_id == removed_id
            for record in current.removal_records
        )
        if not has_approval:
            errors.append(
                f"Source '{removed_id}' removed without approved removal record"
            )
    
    return ManifestComparisonResult(
        added_sources=frozenset(added),
        removed_sources=frozenset(removed),
        reclassified_sources=frozenset(reclassified),
        errors=tuple(errors),
    )


def validate_removal_record_complete(record: ApprovedRemovalRecord) -> tuple[str, ...]:
    """Validate that a removal record is complete.
    
    Args:
        record: Removal record to validate
    
    Returns:
        Tuple of error messages (empty if valid)
    """
    errors = []
    
    if not record.source_id:
        errors.append("Removal record missing source_id")
    
    if not record.removal_rationale:
        errors.append(f"Removal record for '{record.source_id}' missing rationale")
    
    if not record.approval_reference:
        errors.append(f"Removal record for '{record.source_id}' missing approval reference")
    
    if not record.effective_version:
        errors.append(f"Removal record for '{record.source_id}' missing effective version")
    
    return tuple(errors)


def validate_manifest_history(
    current: CoverageManifest,
    previous: CoverageManifest | None,
) -> tuple[str, ...]:
    """Validate manifest version history and removal records.
    
    Args:
        current: Current manifest version
        previous: Previous manifest version (None if first version)
    
    Returns:
        Tuple of error messages (empty if valid)
    """
    errors = []
    
    # Validate version chain
    if previous is not None:
        if current.previous_version != previous.manifest_version:
            errors.append(
                f"Version chain broken: current.previous_version='{current.previous_version}' "
                f"!= previous.manifest_version='{previous.manifest_version}'"
            )
    else:
        # First version should have no previous_version
        if current.previous_version is not None:
            errors.append(
                f"First version should have previous_version=None, got '{current.previous_version}'"
            )
    
    # Validate removal records are complete
    for record in current.removal_records:
        record_errors = validate_removal_record_complete(record)
        errors.extend(record_errors)
    
    # Compare versions and validate removals
    comparison = compare_manifest_versions(current, previous)
    errors.extend(comparison.errors)
    
    return tuple(errors)


# ============================================================================
# Manifest Update Helpers
# ============================================================================

@dataclass(frozen=True)
class ManifestUpdateRequest:
    """Request to create a new manifest version."""
    
    base_version: str  # Version to build upon
    new_version: str  # New version identifier
    
    # Changes to apply
    added_entries: tuple  # New SourceCoverageEntry items
    removed_source_ids: frozenset[str]
    updated_entries: tuple  # Modified SourceCoverageEntry items
    
    # Removal approvals (required for removals)
    removal_approvals: dict[str, ApprovedRemovalRecord]
    
    def __post_init__(self) -> None:
        """Validate update request consistency."""
        # Ensure removal approvals exist for all removed sources
        for source_id in self.removed_source_ids:
            if source_id not in self.removal_approvals:
                raise ValueError(
                    f"Cannot remove source '{source_id}' without approved removal record"
                )


def create_manifest_successor(
    previous: CoverageManifest,
    update: ManifestUpdateRequest,
) -> CoverageManifest:
    """Create a new manifest version as successor to previous.
    
    This helper ensures version chain consistency and removal record tracking.
    
    Args:
        previous: Previous manifest version
        update: Update request with changes and approvals
    
    Returns:
        New CoverageManifest with changes applied
    
    Raises:
        ValueError: If update is invalid or version chain is broken
    """
    # Validate base version matches
    if update.base_version != previous.manifest_version:
        raise ValueError(
            f"Update base_version '{update.base_version}' != "
            f"previous manifest_version '{previous.manifest_version}'"
        )
    
    # Build new entry set
    # Start with previous entries
    entries_dict = {entry.source_id: entry for entry in previous.entries}
    
    # Remove sources
    for source_id in update.removed_source_ids:
        if source_id not in entries_dict:
            raise ValueError(f"Cannot remove non-existent source '{source_id}'")
        del entries_dict[source_id]
    
    # Update existing entries
    for updated_entry in update.updated_entries:
        if updated_entry.source_id not in entries_dict and updated_entry.source_id not in update.removed_source_ids:
            raise ValueError(
                f"Cannot update non-existent source '{updated_entry.source_id}'"
            )
        entries_dict[updated_entry.source_id] = updated_entry
    
    # Add new entries
    for new_entry in update.added_entries:
        if new_entry.source_id in entries_dict:
            raise ValueError(
                f"Cannot add source '{new_entry.source_id}' that already exists"
            )
        entries_dict[new_entry.source_id] = new_entry
    
    # Merge removal records
    all_removal_records = list(previous.removal_records)
    for removal_record in update.removal_approvals.values():
        all_removal_records.append(removal_record)
    
    # Create new manifest
    new_manifest = CoverageManifest(
        manifest_version=update.new_version,
        previous_version=previous.manifest_version,
        published_at=datetime.now(),
        entries=tuple(entries_dict.values()),
        removal_records=tuple(all_removal_records),
    )
    
    # Validate the new manifest against previous
    history_errors = validate_manifest_history(new_manifest, previous)
    if history_errors:
        raise ValueError(
            f"New manifest failed history validation: {', '.join(history_errors)}"
        )
    
    return new_manifest


# ============================================================================
# Preservation and Retrieval
# ============================================================================

def get_classification_history(
    manifests: list[CoverageManifest],
    source_id: str,
) -> list[tuple[str, str]]:
    """Get classification history for a source across manifest versions.
    
    Args:
        manifests: List of manifests in chronological order (oldest first)
        source_id: Source to track
    
    Returns:
        List of (version, classification) tuples
    """
    history = []
    for manifest in manifests:
        entry = manifest.get_entry(source_id)
        if entry:
            history.append((manifest.manifest_version, entry.classification.value))
    return history


def find_removal_record(
    manifest: CoverageManifest,
    source_id: str,
) -> ApprovedRemovalRecord | None:
    """Find removal record for a source in manifest history.
    
    Args:
        manifest: Manifest to search
        source_id: Source identifier
    
    Returns:
        ApprovedRemovalRecord if found, None otherwise
    """
    for record in manifest.removal_records:
        if record.source_id == source_id:
            return record
    return None
