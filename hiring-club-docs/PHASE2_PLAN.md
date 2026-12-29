# Phase 2: Global Job Board Connectors - Implementation Plan

## Status: IN PROGRESS
Started: [Current Session]

## Goal
Extend the platform from company career portals to 53 tracked global job board sources, implementing evidence-gated connectors with API, Feed, and Permitted Browser families.

## Infrastructure Assessment

### ✅ Completed (60%)
1. **Manifest Infrastructure**
   - `manifest.py`: 53-source versioning, removal records, validation
   - `manifest_validation.py`: Version comparison, removal approval
   - `source_classification.py`: 5 classifications, ownership categories

2. **Evidence System**
   - `evidence.py`: AccessEvidenceRecord, ContractTestRecord, evaluation
   - `evidence_service.py`: Enablement decisions, policy outcomes, effective limits

3. **Connector Profiles**
   - `connector_profiles.py`: API/Feed/Browser profile models
   - Pagination strategies: page, offset, cursor, next-link

4. **API Connector**
   - `api_connector.py`: Generic API collection, rate limiting
   - Multiple pagination support

### 🔨 In Progress (40%)

#### Week 1: Foundation & Testing (Priority P1)
- [ ] **Day 1-2: Manifest Instantiation**
  - Create actual 53-source manifest instance
  - Add classification rationale for each source
  - Define Fixed delegations (Canada Job Bank, Gupy ATS)
  - Define Hard exclusions (LinkedIn, Naukri)
  - Validate manifest completeness

- [ ] **Day 3-4: Contract Test Framework**
  - Design fixture-based contract test system
  - Implement test runner for profiles
  - Create scenarios: pagination, detail collection, normalization
  - Add passing/failing record tracking

- [ ] **Day 5: Feed & Browser Connectors**
  - Implement FeedConnector (RSS/Atom parsing)
  - Implement BrowserConnector (permitted public pages only)
  - Add barrier detection (login, CAPTCHA, paywall)

#### Week 2: Source Onboarding (Priority P1)
- [ ] **Top 10-15 High-Value Sources**
  - Remote OK (API, remote focus) [STARTED]
  - Remotive (API/Feed, remote focus)
  - We Work Remotely (Feed/Public, remote focus)
  - USAJOBS (API, government, well-documented)
  - ReliefWeb (API, humanitarian, public)
  - Himalayas (API/Public)
  - Working Nomads (Feed/Public)
  - Arbeitnow (API/Public)
  - Get on Board (API/Public)
  - Hacker News Who Is Hiring (API, deterministic)

  For each source:
  1. Research and document evidence (access + redistribution)
  2. Create connector profile
  3. Create fixture set
  4. Write contract tests
  5. Add to manifest as Enabled_With_Verified_Method
  6. Integration test

#### Week 3: Coverage & Reporting (Priority P1)
- [ ] **Coverage Report Generation**
  - Implement 53-row coverage.json projection
  - Add status for all classifications
  - Include evidence state, limits, capabilities
  - Validate exact 53-source count

- [ ] **Failure Reporting**
  - Implement failures.json schema
  - Add sanitized failure data
  - Preserve unaffected source findings
  - Side-by-side with findings.json

- [ ] **Orchestration Integration**
  - Wire connector subsystem to main orchestrator
  - Add job board run mode
  - Support mixed company + job board runs

#### Week 4: Remaining Sources & Polish (Priority P2)
- [ ] **Classify Remaining 43 Sources**
  - Evidence-Pending: Sources needing investigation
  - Partner-Only: Jooble, Careerjet, etc.
  - Prohibited: Beyond LinkedIn/Naukri if needed
  - Delegated: Canada Job Bank, Gupy ATS

- [ ] **Property Tests** (21 tests from tasks.md)
  - Ownership disjoint
  - Manifest completeness
  - Evidence-gated enablement
  - Zero-request enforcement
  - Coverage metrics
  - Checkpoint durability
  - Deduplication with provenance

- [ ] **Documentation & Examples**
  - Add source onboarding guide
  - Document evidence evaluation process
  - Add connector profile examples

## Success Criteria

### Must Have (P0)
- [x] Manifest infrastructure operational
- [x] Evidence service operational
- [ ] 10-15 sources fully enabled with passing contract tests
- [ ] Coverage.json reports all 53 sources
- [ ] Zero source requests for delegated/prohibited sources
- [ ] Integration tests passing

### Should Have (P1)
- [ ] Feed and Browser connectors operational
- [ ] Contract test framework complete
- [ ] Failure reporting working
- [ ] Orchestration integration complete

### Nice to Have (P2)
- [ ] All 53 sources classified with evidence
- [ ] All 21 property tests passing
- [ ] Checkpoint/incremental collection working
- [ ] Cross-source deduplication

## Current Focus
Starting with manifest instantiation and high-value source onboarding (Remote OK, USAJOBS, ReliefWeb).

## Notes
- Reusing Phase 1 platform (JobRecord, findings.json, state management)
- Following evidence-gated design: no collection without current evidence
- Maintaining manifest invariants: exactly 53 sources, no silent drops
