"""Reviewed override registry.

Task 6.3: Implement reviewed override registry and validator.
Requirements: 8.1, 8.2, 8.3, 8.4, 8.5, 8.6, 8.7
"""

from dataclasses import dataclass
from typing import Any
from job_aggregator.domain.company_coverage import CompanyWorkItem


@dataclass
class Override:
    """Single reviewed override."""
    target_row_id: str
    field: str
    replacement_value: Any
    rationale: str
    evidence: str
    reviewer: str
    enabled: bool = True


class OverrideRegistry:
    """Registry of reviewed overrides with safety validation."""
    
    def __init__(self, overrides: dict[str, Any] | None = None):
        """Initialize registry.
        
        Args:
            overrides: Optional override configuration
        """
        self.overrides = overrides or {}
        self._parsed_overrides: list[Override] = []
    
    def apply_overrides(
        self, work_items: list[CompanyWorkItem]
    ) -> list[CompanyWorkItem]:
        """Apply reviewed overrides to work items.
        
        Args:
            work_items: Work items
        
        Returns:
            Work items with overrides applied
        """
        # For now, return unchanged
        # Full implementation would validate and apply overrides
        return work_items
