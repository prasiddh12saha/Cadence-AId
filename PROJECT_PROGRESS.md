
# CadenceAI — Project Progress Tracker

## Project
Intelligent EDA Automation and Self-Healing Framework
for Cadence Virtuoso.

## Completed Milestones

### 1. Foundation and Event Processing
- [x] Windows-RHEL SSH communication
- [x] Project structure and Python environment
- [x] Standardized Cadence event model
- [x] Central Event Processor
- [x] Fault-tolerant event handlers

### 2. Database and Rule-Based Analysis
- [x] SQLite database and core tables
- [x] Seven predefined Cadence error rules
- [x] Python rule-based analyzer
- [x] Diagnosis storage and event linking

### 3. AGY Diagnostic Integration
- [x] AGY CLI bridge
- [x] Structured diagnostic prompt builder
- [x] AGY response parser
- [x] Local parser tests
- [x] Mocked bridge-parser integration test
- [x] AGY diagnosis database storage

### 4. Selective AI Escalation
- [x] Optional AGY bridge injection into EventProcessor
- [x] Known errors handled by Python only
- [x] Unknown ERROR/FATAL events escalated when AGY is enabled
- [x] Unknown WARNING/INFO events not escalated
- [x] AGY failures isolated from Python diagnosis
- [x] Mocked selective escalation tests passed

## Current Milestone

### 5. AI-Generated Error-Rule Management
- [ ] Extract suggested rules from AGY diagnoses
- [ ] Store suggestions as pending and disabled
- [ ] Retrieve pending rules for review
- [ ] Manually validate or reject suggestions
- [ ] Enable only validated rules
- [ ] Test rule lifecycle

## Upcoming Milestones
- [ ] Live CIW event monitoring and structured event generation
- [ ] Simulation, DRC and LVS monitors
- [ ] Live end-to-end AGY integration
- [ ] Controlled recovery and approval workflow
- [ ] Automated rerun and verification
- [ ] FastAPI backend and dashboard
- [ ] End-to-end testing and documentation

## Engineering Notes
- AGY-generated rules must never become active automatically.
- Every suggested rule requires manual validation.
- Existing Python diagnosis must remain available if AGY fails.
- Mocked tests do not count as live AGY integration tests.
