# Requirements — LifeOps (Productivity Plugin)

## Acceptance Criteria
1. **Extraction Safety:** Task extraction from messy text does not silently invent missing deadlines and requires confirmation.
2. **Schedule Integrity:** Fixed meetings and completed tasks are preserved unchanged; overlapping fixed meetings are flagged.
3. **Urgent Replanning:** Introducing an urgent fixed meeting replans flexible work only and reports moved/deferred tasks.
4. **Human Approval:** `propose_calendar_event` and `draft_email` require human approval before creating a single local record.
