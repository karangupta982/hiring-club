"""Policy snapshot value object.

Immutable snapshot of policy state at the time of a collection run.
Used for auditability and resume validation.
"""

from dataclasses import dataclass

from job_aggregator.domain import (
    AccessMethod,
    OperatingLimits,
    PolicyEvidence,
    RedistributionPolicy,
)


@dataclass(frozen=True)
class PolicySnapshot:
    """Immutable snapshot of access policy at collection time.

    Stored with each source result for auditability. Resume validates
    that current policy still permits collection before continuing work.
    """

    source_id: str
    policy_version: str
    access_method: AccessMethod
    automation_permitted: bool
    redistribution: RedistributionPolicy
    evidence: PolicyEvidence
    limits: OperatingLimits
    snapshot_timestamp: str
