"""Source adapter implementations.

This package contains concrete adapter implementations for different source types:
- Daily API/feed adapters
- Monthly open-data adapters
- Company ATS adapters
- On-demand opportunity adapters
- Configuration-defined extraction adapters

All adapters are fixture-backed and disabled until policy evidence is verified.
"""

from .example_daily_api import ExampleDailyApiAdapter
from .example_ondemand_opportunities import ExampleOnDemandOpportunitiesAdapter

__all__ = [
    "ExampleDailyApiAdapter",
    "ExampleOnDemandOpportunitiesAdapter",
]
