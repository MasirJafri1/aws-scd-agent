# Proposed Solution — LifeOps: AWS-Native AI Productivity & Schedule Optimizer

## Live Deployment & Key Resources

| Resource | Live Value |
|---|---|
| **Live Application URL (EC2 + Docker)** | **http://65.2.179.56:8501** |
| **AWS Region** | `ap-south-1` (Mumbai) |
| **EC2 Instance** | `i-02aaa978d8ea00325` (`t3.small`, Amazon Linux 2023, encrypted 20 GB `gp3`, IMDSv2 hop limit `2`) |
| **Amazon S3 Bucket (Encrypted)** | `universal-agent-956867427809-ap-south-1` (private, `AES256`, all public access blocked) |
| **IAM Instance Role / Profile** | `universal-agent-ec2-role` / `universal-agent-instance-profile` (least-privilege S3 + Bedrock; zero static AWS keys on EC2) |
| **Security Group** | `sg-0bed752f12ac5efb2` (TCP `8501` open temporarily for live jury demo) |
| **Infrastructure as Code** | Terraform `>= 1.7` (`infra/*.tf`, mocked tests passing `3 passed, 0 failed`) |
| **Active Live LLM (Demo Fallback)** | Groq `openai/gpt-oss-120b` via Strands `OpenAIModel` (switches to Amazon Bedrock with `LLM_PROVIDER=bedrock`) |

---

## 1. Problem Statement

Professionals, students, and founders constantly deal with messy commitments — bulleted notes, spreadsheets, PDFs, fixed meetings, and sudden urgent disruptions. Standard LLM chatbots fail in real scheduling workflows because they:
- **Hallucinate times** and double-book immutable meetings.
- **Invent missing deadlines** instead of asking for confirmation.
- **Lack auditability** (no real tool trace, no persistent state, no approval gate).
- **Treat untrusted uploads as instructions**, creating prompt-injection risk.

---

## 2. Proposed Solution: LifeOps (Neuro-Symbolic Agent Architecture)

**LifeOps** is a browser-based **AI Productivity & Constraint Schedule Optimizer** that separates **language understanding** from **mathematical truth**:

- **AI Layer (Strands Agents SDK + Amazon Bedrock):** Interprets natural language, selects typed tools, extracts structured tasks from messy notes, and explains trade-offs.
- **Deterministic Solver Layer (Google OR-Tools CP-SAT):** Guarantees zero-overlap schedules across integer minute slots, preserves fixed meetings and completed tasks, respects deadlines/dependencies, and computes exact before/after replanning diffs.
- **Trust & Governance Layer:** Untrusted uploads are validated with Pydantic v2, deduplicated via SHA-256, stored in **encrypted Amazon S3**, and every calendar write or email draft passes through an **idempotent human approval queue** (`pending → approved → executing → succeeded/failed`).

```text
Browser (http://65.2.179.56:8501)
   ↓
Streamlit Light-Theme SaaS UI (6 pages)
   ↓
Strands Agents SDK (Agent + ToolTraceHook + 8 typed @tool functions)
   ├── LLM_PROVIDER=bedrock → Amazon Bedrock (Nova Lite: amazon.nova-lite-v1:0 / apac.amazon.nova-lite-v1:0)
   └── LLM_PROVIDER=groq    → Groq OpenAI-compatible API (openai/gpt-oss-120b) [active demo fallback]
   ↓
Deterministic Core (OR-Tools CP-SAT, Pydantic v2, Approval State Machine)
   ↓
Amazon S3 (AES-256 encrypted uploads via EC2 IAM Role) + SQLite Persistent Audit Store
```

---

## 3. Core Technology Pillars

### A. Kiro (Spec-Driven & Steering-Guided Development)
LifeOps is structured natively for **Kiro** inside `.kiro/`:
- **Steering Context (`.kiro/steering/`):**
  - `product.md` — mission, LifeOps scope, and non-goals.
  - `tech.md` — approved AWS stack, safety rules, and testing standards.
  - `structure.md` — clean layered architecture and plugin contract.
- **Structured Spec (`.kiro/specs/productivity/`):**
  - `requirements.md` — testable acceptance criteria for extraction safety, fixed meeting integrity, urgent replanning, and approval gates.
  - `design.md` — data flow, tool boundaries, and UI architecture.
  - `tasks.md` — traceable task list mapped to automated tests (`tests/unit/test_phase10_productivity.py`, `tests/integration/test_phase11_integration_security.py`).
- **Workflow Advantage:** Using Kiro's **Spec** mode for requirements/design traceability and **Vibe** mode for rapid UI/tool iteration keeps safety invariants intact while shipping fast.

### B. Strands Agents SDK (`strands-agents`)
Strands is the core agent runtime powering **LifeOps** (`starterkit/core/runtime.py`):
- **Typed Tool Calling (`@tool`):** 8 deterministic productivity tools bound to a session-scoped `ServiceContext`:
  1. `extract_tasks_from_text` — extracts messy bullets without inventing deadlines.
  2. `get_pending_tasks` — reads active workspace tasks & fixed meetings.
  3. `detect_schedule_conflicts` — flags overlapping fixed commitments.
  4. `calculate_task_priority` — deterministic priority scoring.
  5. `optimize_daily_schedule` — runs OR-Tools CP-SAT solver.
  6. `reschedule_unfinished_tasks` — inserts an urgent meeting and returns moved/deferred diff.
  7. `draft_email` — proposes an `export_draft` action requiring approval.
  8. `propose_calendar_event` — proposes a `create_calendar_event` action requiring approval.
- **Real Lifecycle Observability (`HookProvider`):** `ToolTraceHook` subscribes to `BeforeToolCallEvent` and `AfterToolCallEvent` to enforce a tool-call safety cap and persist **real** tool start/success/failure events and millisecond durations into SQLite.
- **Provider Portability:** One `build_live_model(cfg)` factory switches cleanly between Strands `BedrockModel` and Strands `OpenAIModel` (Groq) with zero changes to agent tools or UI.

### C. Amazon Bedrock (Primary Target Foundation Model)
- **Model:** **Amazon Nova Lite** (`amazon.nova-lite-v1:0` / cross-region inference profile `apac.amazon.nova-lite-v1:0`).
- **IAM Least Privilege (`infra/iam.tf`):** Scoped strictly to `bedrock:InvokeModel` and `bedrock:InvokeModelWithResponseStream` on approved model/inference-profile ARNs — no wildcard admin permissions.
- **Role in Solution:** Bedrock powers natural-language reasoning, tool selection, and schema-constrained JSON extraction from unstructured documents — never doing numerical scheduling math directly.
- **Resilient Live Fallback:** Setting `LLM_PROVIDER=bedrock` in `.env` uses `BedrockModel` directly. While account-level Bedrock model access (`ValidationException: Operation not allowed`) is pending, `LLM_PROVIDER=groq` runs the **exact same Strands agent & tools** on `openai/gpt-oss-120b` so the live EC2 demo at **http://65.2.179.56:8501** stays 100% functional.

---

## 4. Complete AWS & Supporting Services Used

| Service / Tool | Role in LifeOps |
|---|---|
| **Amazon Bedrock (Nova Lite)** | Primary LLM inference & tool calling (`LLM_PROVIDER=bedrock`) |
| **Strands Agents SDK** | Agent orchestration, `@tool` binding, `HookProvider` tracing |
| **Kiro** | Spec-driven requirements/design/tasks & steering docs (`.kiro/`) |
| **Amazon S3** | Private, `AES256`-encrypted document storage (`universal-agent-956867427809-ap-south-1`), public access blocked |
| **Amazon EC2** | Live Docker host (`i-02aaa978d8ea00325`, AL2023, encrypted gp3 EBS, IMDSv2 hop limit `2`) |
| **AWS IAM** | Scoped instance role (`universal-agent-ec2-role`) — zero static AWS keys on EC2 |
| **AWS Systems Manager (SSM)** | Remote container deployment & optional zero-SSH port forwarding |
| **Terraform (`>= 1.7`)** | Declarative IaC for all AWS resources (`infra/`), mocked provider tests passing |
| **Docker** | Non-root `python:3.12-slim` container (`lifeops-agent`) with persistent `/app/data` volume |
| **Google OR-Tools CP-SAT** | Deterministic constraint-based daily schedule optimizer |
| **Streamlit + Plotly** | Light-theme SaaS browser UI (6 pages) |
| **SQLModel + SQLite** | Workspace-scoped persistent DB & audit trail |
| **Pydantic v2** | Strict schema validation for tasks, intervals, and extractions |
| **Pandas / openpyxl / PyMuPDF / Pillow** | Multi-format ingestion (`CSV`, `XLSX`, `JSON`, `PDF`, `PNG/JPG`, `TXT`) |
| **pytest / Ruff / Streamlit AppTest** | Automated unit, integration, security (prompt injection), and UI testing |

---

## 5. Key Security, Reliability & Impact Highlights

- **Verified Live Cloud Stack:**
  - Live app reachable at **http://65.2.179.56:8501** (`HTTP 200`).
  - Live S3 read/write verified **from inside the EC2 Docker container** using IMDSv2 IAM credentials (no hardcoded AWS keys).
  - Live Strands tool calling verified (`openai/gpt-oss-120b` executing typed `@tool` calls).
- **Prompt-Injection Defense:** Uploaded documents are SHA-256 deduplicated, parsed as untrusted data, validated via Pydantic, and require human confirmation before entering state.
- **No Unapproved Side Effects:** Every email draft and calendar event requires explicit human approval with idempotency protection.
- **Automated Quality:** `ruff check .` passes, `29` offline unit/integration/UI tests pass, and `3` mocked Terraform provider tests pass.
