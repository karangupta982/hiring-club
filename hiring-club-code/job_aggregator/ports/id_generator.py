"""ID generator port for unique identifiers.

Provides a testable abstraction for generating unique run IDs,
record IDs, and other identifiers.
"""

from typing import Protocol


class IdGenerator(Protocol):
    """Port for generating unique identifiers.

    Allows test implementations to provide deterministic IDs for
    reproducible testing while production uses UUIDs or other
    guaranteed-unique generation strategies.
    """

    def generate_run_id(self) -> str:
        """Generate a unique run identifier.

        Returns:
            Unique run ID string
        """
        ...

    def generate_record_id(self, source_id: str, source_record_id: str | None) -> str:
        """Generate a unique record identifier.

        Creates a deterministic ID from source and source record ID when available,
        or generates a unique ID when source provides no stable identifier.

        Args:
            source_id: The source identifier
            source_record_id: Optional source-provided record ID

        Returns:
            Unique record ID string
        """
        ...
