# Global Job Aggregation Platform

A Python collection platform for global technical-job listings. The platform supports daily, monthly, company ATS, and on-demand collection flows with policy-enforced source access and redistribution controls.

## Architecture Overview

The platform uses a clean hexagonal architecture (ports and adapters):

```
┌─────────────────────────────────────────────────────────────┐
│                        Triggers                              │
│  CLI Transport │ Internal REST Transport │ Calendar Scheduler│
└────────────────┬──────────────────────────┬─────────────────┘
                 │                          │
                 v                          v
┌─────────────────────────────────────────────────────────────┐
│               Application Layer (to be implemented)          │
│  Commands │ Orchestration │ Planning │ Progress Tracking    │
└────────────────┬──────────────────────────┬─────────────────┘
                 │                          │
                 v                          v
┌─────────────────────────────────────────────────────────────┐
│                    Domain Layer ✅ COMPLETE                  │
│                                                              │
│  Collection Modes │ Source Descriptors │ Access Policies    │
│  Job Records │ Provenance │ Statuses │ Checkpoints          │
│  Findings Documents │ Validation Rules                      │
│                                                              │
│  Pure business logic - no framework dependencies            │
└────────────────┬──────────────────────────┬─────────────────┘
                 │                          │
                 v                          v
┌─────────────────────────────────────────────────────────────┐
│                 Ports (to be implemented)                    │
│  Adapter Contract │ State Store │ Findings Store            │
│  Registry Store │ HTTP Client │ Browser Client              │
└────────────────┬──────────────────────────┬─────────────────┘
                 │                          │
                 v                          v
┌─────────────────────────────────────────────────────────────┐
│            Infrastructure Adapters (to be implemented)       │
│  API Adapters │ RSS Adapters │ ATS Adapters                │
│  SQLite State │ Filesystem Output │ HTTP Transport          │
└─────────────────────────────────────────────────────────────┘
```

## Package Structure

```
job_aggregator/
├── __init__.py          # Package root
├── domain/              # Domain layer - pure business logic
│   ├── __init__.py      # Domain exports
│   ├── models.py        # Core data models
│   ├── constants.py     # Domain constants
│   ├── exceptions.py    # Domain exceptions
│   ├── validation.py    # Domain validation rules
│   └── value_objects.py # Value objects and helpers
├── application/         # Application layer (to be implemented)
├── adapters/            # Infrastructure adapters (to be implemented)
├── ports/               # Port interfaces (to be implemented)
└── cli/                 # CLI interface (to be implemented)
```

## Domain Layer

The domain layer contains all core business models and rules without dependencies on CLI, REST frameworks, databases, schedulers, or source clients.

### Key Models

- **Collection Modes**: Daily, Monthly, Company ATS, On-Demand
- **Source Descriptors**: Adapter metadata and source configuration
- **Access Policies**: Access method, automation permission, redistribution rules, evidence, operating limits
- **Job Records**: Normalized job data with explicit nullable fields and provenance
- **Statuses**: Run, source, and company status enums
- **Checkpoints**: Progress markers for resumable collection
- **Findings**: Complete output document structure

### Design Principles

1. **Explicit Nullability**: All normalized job fields are explicitly nullable when unavailable
2. **Immutability**: Domain models use frozen dataclasses
3. **Framework Independence**: No imports from CLI, REST, database, or scheduler frameworks
4. **Policy Enforcement**: LinkedIn and Naukri are fixed excluded sources
5. **Provenance Preservation**: Every job record includes source attribution and collection metadata

## Development

### Requirements

- Python 3.11+
- No external dependencies in the domain layer

### Quick Start

1. **Verify the domain models:**
   ```bash
   python verify_domain.py
   ```

2. **Run tests:**
   ```bash
   python -m pytest tests/ -v
   ```

3. **Install development dependencies (optional):**
   ```bash
   pip install -e ".[dev]"
   ```

### Testing

Tests use `pytest` for unit tests. Property-based testing with Hypothesis will be added for correctness properties.

**Current test coverage:**
- Domain models: 8 tests
- Domain validation: 20 tests
- **Total: 28 tests, all passing ✅**

## License

[To be determined]
