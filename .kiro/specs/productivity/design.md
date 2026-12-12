# Design — LifeOps (Productivity Plugin)

## Architecture
- **Schemas:** `starterkit/domains/productivity/schemas.py` (`RawCommitmentInput`)
- **Rules:** `starterkit/domains/productivity/rules.py` (text extractor, conflict detector, priority scoring, urgent replanning)
- **Tools:** `starterkit/domains/productivity/tools.py` (8 Strands `@tool` functions)
- **UI:** `starterkit/domains/productivity/dashboard.py` (KPIs and urgent-meeting replan simulator)
