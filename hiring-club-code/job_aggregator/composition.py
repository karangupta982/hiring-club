"""Composition root for the job aggregator application.

This module provides dependency injection and application setup. It:
1. Creates and wires all components (registries, services, adapters, transports)
2. Loads configuration from YAML files
3. Registers all source adapters
4. Provides factory functions for different modes (CLI, REST, testing)
5. Keeps configuration external and extensible

The composition root is the ONLY place that knows about concrete implementations.
All other code depends on protocols/interfaces.

Usage:
    # CLI mode
    app = create_cli_application()
    
    # REST mode
    app = create_rest_application()
    
    # Testing mode (in-memory stores)
    app = create_test_application(config_dir=Path("test-fixtures"))
"""

import logging
from pathlib import Path
from typing import Protocol

from job_aggregator.adapters.browser_client import PolicyAwareBrowserClientImpl
from job_aggregator.adapters.config_extraction_adapter import ConfigExtractionAdapter
from job_aggregator.adapters.filesystem_findings_store import FilesystemFindingsStore
from job_aggregator.adapters.http_client import PolicyAwareHttpClientImpl
from job_aggregator.adapters.memory_state_store import InMemoryStateStore
from job_aggregator.adapters.monthly_opendata_adapter import MonthlyOpenDataAdapter
from job_aggregator.adapters.sources.example_daily_api import ExampleDailyApiAdapter
from job_aggregator.adapters.sources.example_greenhouse_ats import (
    ExampleGreenhouseAtsAdapter,
)
from job_aggregator.adapters.sources.example_ondemand_opportunities import (
    ExampleOnDemandOpportunitiesAdapter,
)
from job_aggregator.adapters.system_clock import SystemClock
from job_aggregator.adapters.yaml_extraction_registry import (
    YamlExtractionProfileRegistry,
)
from job_aggregator.adapters.yaml_registry import (
    YamlPolicyRegistry,
    YamlSourceRegistry,
)
from job_aggregator.application.collection_application import (
    CollectionApplicationService,
)
from job_aggregator.application.company_parser import CompanyFileParser
from job_aggregator.application.company_resolver import CompanyResolver
from job_aggregator.application.deduplicator import SourceDeduplicator
from job_aggregator.application.extraction_engine import ExtractionEngine
from job_aggregator.application.orchestrator import SourceOrchestrator
from job_aggregator.application.policy_enforcement import PolicyEnforcementService
from job_aggregator.application.record_normalizer import RecordNormalizer
from job_aggregator.application.run_planner import RunPlanningService
from job_aggregator.domain import InvalidConfigurationError
from job_aggregator.ports.adapter import SourceAdapter
from job_aggregator.ports.clock import Clock
from job_aggregator.ports.id_generator import IdGenerator
from job_aggregator.ports.registry import PolicyRegistry, SourceRegistry
from job_aggregator.ports.storage import FindingsStore, RunStateStore
from job_aggregator.ports.transport import (
    PermittedBrowserClient,
    PolicyAwareHttpClient,
)

logger = logging.getLogger(__name__)


class SimpleIdGenerator:
    """Simple UUID-based ID generator.
    
    Generates run IDs, source work IDs, and checkpoint IDs.
    """

    def generate_run_id(self) -> str:
        """Generate a unique run identifier."""
        import uuid
        return f"run-{uuid.uuid4().hex[:12]}"

    def generate_work_id(self, source_id: str, run_id: str) -> str:
        """Generate a unique work item identifier."""
        return f"{run_id}-{source_id}"

    def generate_checkpoint_id(self) -> str:
        """Generate a unique checkpoint identifier."""
        import uuid
        return f"cp-{uuid.uuid4().hex[:8]}"


class ApplicationContainer:
    """Container for all application components.
    
    This holds all wired dependencies and provides access to the main
    application service. It's created by factory functions based on the
    deployment mode (CLI, REST, test).
    """

    def __init__(
        self,
        # Core services
        application: CollectionApplicationService,
        
        # Registries
        source_registry: SourceRegistry,
        policy_registry: PolicyRegistry,
        extraction_registry: YamlExtractionProfileRegistry | None,
        
        # Adapters registry
        adapters: dict[str, SourceAdapter],
        
        # Infrastructure
        clock: Clock,
        id_generator: IdGenerator,
        state_store: RunStateStore,
        findings_store: FindingsStore,
        http_client: PolicyAwareHttpClient,
        browser_client: PermittedBrowserClient | None,
    ):
        """Initialize the application container.
        
        Args:
            application: Main application service
            source_registry: Source configuration registry
            policy_registry: Policy configuration registry
            extraction_registry: Optional extraction profile registry
            adapters: Registered source adapters by adapter_id
            clock: Clock for timestamps
            id_generator: ID generator for runs, work items, checkpoints
            state_store: State persistence store
            findings_store: Findings output store
            http_client: HTTP transport client
            browser_client: Optional browser transport client
        """
        self.application = application
        self.source_registry = source_registry
        self.policy_registry = policy_registry
        self.extraction_registry = extraction_registry
        self.adapters = adapters
        self.clock = clock
        self.id_generator = id_generator
        self.state_store = state_store
        self.findings_store = findings_store
        self.http_client = http_client
        self.browser_client = browser_client


def create_cli_application(
    config_dir: Path | None = None,
    findings_dir: Path | None = None,
    state_store: RunStateStore | None = None,
) -> ApplicationContainer:
    """Create application configured for CLI usage.
    
    This creates a production-ready configuration with:
    - File-based registries (YAML)
    - In-memory or provided state store
    - Filesystem findings store
    - All representative adapters registered
    - HTTP client with policy enforcement
    - Optional browser client (if configured)
    
    Args:
        config_dir: Directory containing configuration files
                   (sources.yaml, policies.yaml, extraction_profiles.yaml)
                   Defaults to current directory
        findings_dir: Directory for findings output
                     Defaults to ./findings
        state_store: Optional state store (defaults to in-memory)
    
    Returns:
        ApplicationContainer with wired components
        
    Raises:
        InvalidConfigurationError: If configuration files are missing or invalid
    """
    if config_dir is None:
        config_dir = Path.cwd()
    if findings_dir is None:
        findings_dir = Path.cwd() / "findings"
        
    logger.info(f"Creating CLI application: config_dir={config_dir}, findings_dir={findings_dir}")
    
    # Create infrastructure components
    clock = SystemClock()
    id_generator = SimpleIdGenerator()
    
    # Create stores
    if state_store is None:
        state_store = InMemoryStateStore()
    findings_store = FilesystemFindingsStore(base_path=findings_dir)
    
    # Note: HTTP and browser clients are created per-source by the orchestrator
    # with policy-specific limits. We don't create them here.
    
    # Create registries
    sources_path = config_dir / "sources.yaml"
    policies_path = config_dir / "policies.yaml"
    extraction_profiles_path = config_dir / "extraction_profiles.yaml"
    
    if not sources_path.exists():
        raise InvalidConfigurationError(f"Source configuration not found: {sources_path}")
    if not policies_path.exists():
        raise InvalidConfigurationError(f"Policy configuration not found: {policies_path}")
    
    source_registry = YamlSourceRegistry(config_path=sources_path)
    policy_registry = YamlPolicyRegistry(config_path=policies_path)
    
    extraction_registry = None
    if extraction_profiles_path.exists():
        extraction_registry = YamlExtractionProfileRegistry(config_path=extraction_profiles_path)
    
    # Register all source adapters
    # Note: Adapters receive transport clients from the orchestrator at collection time
    adapters = _create_adapter_registry()
    
    # Create application services
    policy_enforcement = PolicyEnforcementService(
        source_registry=source_registry,
        policy_registry=policy_registry,
    )
    
    normalizer = RecordNormalizer()
    
    # Deduplicator factory - creates deduplicator per-source at runtime
    def create_deduplicator(run_id: str, source_id: str):
        from job_aggregator.application.deduplicator import SourceDeduplicator
        from job_aggregator.domain.deduplication import DefaultDeduplicationIdentifier
        return SourceDeduplicator(
            source_id=source_id,
            run_id=run_id,
            identity_computer=DefaultDeduplicationIdentifier(),
            state_store=state_store,
            clock=clock,
        )
    
    company_parser = CompanyFileParser(clock=clock)
    # TODO: Create a CompanyMappingRegistry implementation
    # For now, CompanyResolver is not fully wired
    company_resolver = None  # CompanyResolver(mapping_registry=..., source_registry=source_registry)
    
    orchestrator = SourceOrchestrator(
        source_registry=source_registry,
        policy_enforcement=policy_enforcement,
        state_store=state_store,
        findings_store=findings_store,
        normalizer=normalizer,
        deduplicator=create_deduplicator,  # Factory function
        http_client_factory=PolicyAwareHttpClientImpl,
        browser_client_factory=PolicyAwareBrowserClientImpl,
        clock=clock,
    )
    
    run_planner = RunPlanningService(
        source_registry=source_registry,
        policy_enforcement=policy_enforcement,
        id_generator=id_generator,
        clock=clock,
    )
    
    application = CollectionApplicationService(
        source_registry=source_registry,
        policy_registry=policy_registry,
        policy_enforcement=policy_enforcement,
        run_planner=run_planner,
        orchestrator=orchestrator,
        state_store=state_store,
        clock=clock,
    )
    
    return ApplicationContainer(
        application=application,
        source_registry=source_registry,
        policy_registry=policy_registry,
        extraction_registry=extraction_registry,
        adapters=adapters,
        clock=clock,
        id_generator=id_generator,
        state_store=state_store,
        findings_store=findings_store,
        http_client=None,  # Created per-source by orchestrator
        browser_client=None,  # Created per-source by orchestrator
    )


def create_rest_application(
    config_dir: Path | None = None,
    findings_dir: Path | None = None,
    state_store: RunStateStore | None = None,
) -> ApplicationContainer:
    """Create application configured for REST API usage.
    
    This uses the same composition as CLI mode - the application service
    is framework-neutral and can be used by both CLI and REST transports.
    
    Args:
        config_dir: Directory containing configuration files
        findings_dir: Directory for findings output
        state_store: Optional state store (defaults to in-memory)
    
    Returns:
        ApplicationContainer with wired components
        
    Raises:
        InvalidConfigurationError: If configuration files are missing or invalid
    """
    # REST mode uses the same composition as CLI mode
    # The difference is in the transport layer (FastAPI vs argparse)
    return create_cli_application(
        config_dir=config_dir,
        findings_dir=findings_dir,
        state_store=state_store,
    )


def create_test_application(
    config_dir: Path | None = None,
    findings_dir: Path | None = None,
    adapters: dict[str, SourceAdapter] | None = None,
) -> ApplicationContainer:
    """Create application configured for testing.
    
    This uses in-memory stores and allows injection of test adapters.
    
    Args:
        config_dir: Directory containing test configuration files
        findings_dir: Directory for test findings output (optional, uses temp)
        adapters: Optional custom adapter registry for testing
    
    Returns:
        ApplicationContainer with wired components (in-memory stores)
        
    Raises:
        InvalidConfigurationError: If configuration files are missing or invalid
    """
    if config_dir is None:
        config_dir = Path.cwd()
    if findings_dir is None:
        # Use in-memory findings store for tests
        import tempfile
        findings_dir = Path(tempfile.mkdtemp())
    
    logger.info(f"Creating test application: config_dir={config_dir}")
    
    # Always use in-memory state store for tests
    state_store = InMemoryStateStore()
    
    # Create the application with test configuration
    container = create_cli_application(
        config_dir=config_dir,
        findings_dir=findings_dir,
        state_store=state_store,
    )
    
    # Replace adapters if provided
    if adapters is not None:
        container.adapters = adapters
    
    return container


def _create_adapter_registry() -> dict[str, SourceAdapter]:
    """Create and register all source adapters.
    
    This registers the 4 representative adapters:
    1. Daily API adapter (example_daily_api)
    2. Monthly open-data adapter (monthly_opendata) - requires config, registered as placeholder
    3. Company ATS adapter (example_greenhouse_ats)
    4. On-demand adapter (example_ondemand_opportunities)
    5. Config extraction adapter (config_extraction) - registered as placeholder
    
    Adapters receive HTTP/browser clients from the orchestrator at
    collection time via CollectionContext, not at registration time.
    
    Note: Some adapters like MonthlyOpenDataAdapter and ConfigExtractionAdapter
    require source-specific configuration and are instantiated per-source
    by the orchestrator, not registered globally.
    
    Returns:
        Dictionary mapping adapter_id to SourceAdapter instance
    """
    adapters: dict[str, SourceAdapter] = {}
    
    # Register daily API adapter
    daily_adapter = ExampleDailyApiAdapter()
    adapters[daily_adapter.descriptor.adapter_id] = daily_adapter
    
    # Monthly open-data adapter requires source-specific config (dataset_path)
    # It's instantiated per-source by the orchestrator
    # We register a placeholder to indicate the adapter type exists
    # adapters["monthly_opendata"] = MonthlyOpenDataAdapter(...)
    
    # Register company ATS adapter (Greenhouse example)
    greenhouse_adapter = ExampleGreenhouseAtsAdapter()
    adapters[greenhouse_adapter.descriptor.adapter_id] = greenhouse_adapter
    
    # Register on-demand adapter
    ondemand_adapter = ExampleOnDemandOpportunitiesAdapter()
    adapters[ondemand_adapter.descriptor.adapter_id] = ondemand_adapter
    
    # Configuration-driven extraction adapter requires extraction engine and config
    # It's instantiated per-source by the orchestrator
    # adapters["config_extraction"] = ConfigExtractionAdapter(...)
    
    logger.info(f"Registered {len(adapters)} source adapters: {list(adapters.keys())}")
    
    return adapters


def setup_logging(level: str = "INFO") -> None:
    """Configure application logging.
    
    Args:
        level: Log level (DEBUG, INFO, WARNING, ERROR)
    """
    logging.basicConfig(
        level=getattr(logging, level.upper()),
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    
    # Reduce noise from dependencies
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
