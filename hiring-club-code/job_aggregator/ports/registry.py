"""Registry ports for source configuration and access policy.

These ports define the contracts for loading source configuration and
access policies. Infrastructure adapters implement these protocols.
"""

from typing import Protocol

from job_aggregator.domain import (
    AccessPolicy,
    PolicyDecision,
    SourceDefinition,
)


class SourceRegistry(Protocol):
    """Port for loading source configuration.

    Source configuration includes adapter mapping, enabled modes,
    enablement status, and optional extraction profiles.
    """

    def load_sources(self) -> dict[str, SourceDefinition]:
        """Load all configured sources.

        Returns:
            Dictionary mapping source_id to SourceDefinition
        """
        ...

    def get_source(self, source_id: str) -> SourceDefinition | None:
        """Get a specific source by ID.

        Args:
            source_id: The source identifier

        Returns:
            SourceDefinition if found, None otherwise
        """
        ...


class PolicyRegistry(Protocol):
    """Port for loading and evaluating access policies.

    Access policies include automation permission, redistribution rules,
    operating limits, verification evidence, and enablement status.
    """

    def load_policies(self) -> dict[str, AccessPolicy]:
        """Load all access policies.

        Returns:
            Dictionary mapping source_id to AccessPolicy
        """
        ...

    def get_policy(self, source_id: str) -> AccessPolicy | None:
        """Get access policy for a specific source.

        Args:
            source_id: The source identifier

        Returns:
            AccessPolicy if found, None otherwise
        """
        ...

    def evaluate(self, source_id: str, policy: AccessPolicy) -> PolicyDecision:
        """Evaluate whether a source is permitted for collection.

        Checks automation permission, redistribution rules, verification evidence,
        operating limits, and enablement status. Returns a decision with outcome,
        reason code, and policy metadata.

        Args:
            source_id: The source identifier
            policy: The access policy to evaluate

        Returns:
            PolicyDecision with permit/skip/exclude/block outcome
        """
        ...
