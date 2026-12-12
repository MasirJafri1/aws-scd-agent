# Product Steering — LifeOps (Productivity Agent)

## Mission
Provide a local-first, browser-based Python productivity copilot powered by **Strands Agents SDK**, **Amazon Bedrock**, **SQLModel/SQLite**, and **OR-Tools CP-SAT**:
- **LifeOps** (`productivity`): task extraction from messy text, conflict detection, deterministic prioritization, urgent-meeting replanning, and human-approved calendar/email drafts.

## Non-Goals (MVP)
- No autonomous external email sends, calendar writes, or destructive actions.
- No multi-agent orchestration framework, React frontend, or external vector database.
- No real sensitive PII sent to Bedrock during development.
