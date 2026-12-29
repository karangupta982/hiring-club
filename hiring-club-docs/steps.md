Priority 1: Core Functionality (Make What Exists Work End-to-End)
P1.1 - Implement Canada Job Bank CSV Dataset Import
Why first: Only enabled dataset, framework exists, immediate value Effort: 2-3 hours What: Build CSV parser for monthly Canada Job Bank data files Delivers: First working dataset collection

P1.2 - Wire HTTP Transport for 3 Enabled Job Boards
Why: Complete the collection loop for already-enabled sources Effort: 3-4 hours What: Implement actual HTTP requests for Remote OK, USAJOBS, ReliefWeb Delivers: First working job board collections

P1.3 - End-to-End Integration Test
Why: Validate complete pipeline works Effort: 1-2 hours What: Run full collection across all three phases, validate output Delivers: Confidence in production readiness

Priority 2: Expand Job Board Coverage (High-Value Sources)
P2.1 - Research & Enable 5 High-Value Job Boards
Why: Maximize immediate job coverage Effort: 1-2 days What: Research evidence, create profiles, add tests for:

Indeed (if permissible)
Dice (tech jobs)
Stack Overflow Jobs
AngelList (startups)
We Work Remotely (remote)
Delivers: 8 total enabled job boards

P2.2 - Research & Enable 5 More Job Boards
Why: Continue expansion Effort: 1-2 days What: Add next tier sources based on evidence research Delivers: 13 total enabled job boards

Priority 3: Feed & Browser Connectors (Unlock More Sources)
P3.1 - Implement Feed Connector (RSS/Atom)
Why: Many job boards offer RSS feeds Effort: 4-6 hours What: Build RSS/Atom parsing, wire to orchestrator Delivers: Support for feed-based sources

P3.2 - Implement Browser Connector
Why: Some sources require JavaScript/browser rendering Effort: 1-2 days What: Integrate Playwright/Selenium, build scraping logic Delivers: Support for browser-only sources

P3.3 - Enable 5 Feed/Browser-Based Sources
Why: Apply new connector capabilities Effort: 1 day What: Research and enable sources requiring these methods Delivers: 18 total enabled job boards

Priority 4: Operational Quality (Reliability & Monitoring)
P4.1 - Implement URL Freshness Validation
Why: Maintain quality of 16 link-only platforms Effort: 2-3 hours What: HTTP HEAD checks, freshness tracking, stale URL detection Delivers: Confidence in link-only platform URLs

P4.2 - Implement Checkpoint/Resume System
Why: Handle large collections reliably Effort: 4-6 hours What: State persistence, resumption logic, failure recovery Delivers: Fault-tolerant collection runs

P4.3 - Add Collection Monitoring & Alerting
Why: Detect failures, track success rates Effort: 4-6 hours What: Metrics collection, success/failure tracking, notifications Delivers: Operational visibility

P4.4 - Performance Optimization
Why: Handle scale efficiently Effort: 1-2 days What: Parallel collection, connection pooling, memory optimization Delivers: Faster, more efficient collections

Priority 5: Scale to Complete Coverage (All 53 Job Boards)
P5.1 - Research Evidence for Remaining ~35 Job Boards
Why: Complete Phase 2 vision Effort: 1-2 weeks What: Systematic evidence research for all remaining sources Delivers: Complete evidence inventory

P5.2 - Create Profiles & Tests for Remaining Sources
Why: Enable all researched sources Effort: 1-2 weeks What: Build profiles, contract tests for all researched sources Delivers: 53 total enabled job boards

Priority 6: Periodic Sources Expansion (More Datasets & Platforms)
P6.1 - Research & Add 3-5 Government Datasets
Why: High-quality, structured data Effort: 1 week What: Research datasets (UK, Australia, EU), create importers Delivers: 4-6 total datasets

P6.2 - Research & Enable 3-5 More Periodic Platforms
Why: Expand beyond link-only where permissible Effort: 1 week What: Research evidence, determine collection feasibility Delivers: More listing-capable periodic sources

Priority 7: Automation & Scheduling (Hands-Off Operation)
P7.1 - Implement Scheduling System
Why: Automated periodic collection Effort: 3-5 days What: Cron/scheduler integration, job management, error handling Delivers: Automated monthly/quarterly runs

P7.2 - Add Email/Slack Notifications
Why: Stay informed without manual checks Effort: 1 day What: Success/failure notifications, summary reports Delivers: Operational awareness

P7.3 - Build Admin Dashboard (Optional)
Why: Visual monitoring and control Effort: 1-2 weeks What: Web UI for status, manual triggers, configuration Delivers: User-friendly operation

Priority 8: Data Quality & Deduplication (Polish)
P8.1 - Implement Cross-Source Deduplication
Why: Remove duplicate jobs from different sources Effort: 1 week What: Job similarity detection, merge logic, identity tracking Delivers: Cleaner output data

P8.2 - Add Job Classification & Tagging
Why: Enhance job metadata Effort: 1 week What: Auto-classify by role, seniority, remote, etc. Delivers: More useful job data

P8.3 - Implement Data Quality Validation
Why: Catch bad data early Effort: 3-5 days What: Schema validation, field completeness, anomaly detection Delivers: Higher confidence in output

Quick Reference: First 10 Tasks to Ask For
"Implement Canada Job Bank CSV parser" (P1.1)
"Wire HTTP transport for Remote OK, USAJOBS, ReliefWeb" (P1.2)
"Run end-to-end integration test across all three phases" (P1.3)
"Research and enable 5 high-value job boards" (P2.1)
"Implement Feed Connector for RSS/Atom sources" (P3.1)
"Implement URL freshness validation" (P4.1)
"Research and enable 5 more job boards" (P2.2)
"Implement Browser Connector" (P3.2)
"Implement checkpoint/resume system" (P4.2)
"Add collection monitoring & alerting" (P4.3)
Recommended Starting Point
Start with P1.1: "Implement Canada Job Bank CSV parser"

This gives you immediate tangible value with minimal complexity, and validates the dataset framework end-to-end.