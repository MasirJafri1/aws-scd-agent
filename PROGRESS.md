# Universal Agent Starter Kit — Progress Log

## Phase 1 — Local Environment and AWS Smoke Test

**Status:** Complete (Offline Gate PASSED; Live Bedrock Gate BLOCKED — continuing offline work per plan)

### Environment & Tooling Verified
- **OS:** Windows 11
- **Git:** `git version 2.46.2.windows.1` (repository initialized)
- **Python:** `Python 3.12.10` (`py -3.12`, virtual environment `.venv` created; Python 3.11 not installed, 3.12.10 & 3.13.3 available)
- **AWS CLI:** `aws-cli/2.34.48`
- **Terraform:** `Terraform v1.15.4` (windows_amd64)
- **Docker:** `Docker version 29.8.0, build 88096ef`

### Key Dependency Versions (`.venv`, `pip check` exit code 0)
- `strands-agents==1.69.0`
- `boto3==1.44.23`
- `streamlit==1.68.0`
- `plotly==7.2.0`
- `sqlmodel==0.0.50`
- `pydantic==2.14.4`
- `pandas==3.1.2`
- `openpyxl==3.1.5`
- `pymupdf==2.2`
- `pillow==13.0.0`
- `ortools==9.15.6755`
- `python-dotenv==1.2.4`
- `pytest==9.2.0`
- `ruff==0.17.7`
- Full pinned lockfile: `requirements.lock.txt`

### Executed Checks & Results
| Check | Command | Exit Code | Result |
|---|---|---|---|
| `pip check` | `.\.venv\Scripts\python.exe -m pip check` | `0` | `No broken requirements found.` |
| `aws sts get-caller-identity` | `aws sts get-caller-identity` | `0` | Account `956867427809`, User `arn:aws:iam::956867427809:user/masir-iam`, Region `ap-south-1` |
| `aws bedrock list-foundation-models` | `aws bedrock list-foundation-models --region ap-south-1 --by-provider Amazon` | `0` | `amazon.nova-lite-v1:0`, `amazon.nova-2-lite-v1:0`, `amazon.nova-pro-v1:0`, `amazon.nova-micro-v1:0` listed `ACTIVE` |
| `aws bedrock list-inference-profiles` | `aws bedrock list-inference-profiles --region ap-south-1` | `0` | `apac.amazon.nova-lite-v1:0`, `global.amazon.nova-2-lite-v1:0` listed `ACTIVE` |
| Live Bedrock Smoke Test | `.\.venv\Scripts\python.exe scripts\smoke_bedrock.py` | `1` | **BLOCKED** `[ValidationException]: Operation not allowed` on `amazon.nova-lite-v1:0`, `apac.amazon.nova-lite-v1:0`, `global.amazon.nova-2-lite-v1:0` (`ap-south-1`) and `us.amazon.nova-lite-v1:0` (`us-east-1`) |

### Blockers
- **Live Bedrock Invocation (`ValidationException: Operation not allowed`):** Bedrock model invocation is currently blocked for `masir-iam` (likely requires enabling model access / Bedrock terms in AWS Console or switching to an organizer-provided hackathon account/role). Per Phase 1 gate rules, the live AWS gate is marked **BLOCKED** with exact error, and offline implementation/testing continues.

### Architectural Decisions
- Using `Python 3.12.10` in `.venv` (all required packages including `ortools`, `pymupdf`, and `strands-agents` installed with zero dependency conflicts).
- Default `.env.example` configured for `ap-south-1` and `apac.amazon.nova-lite-v1:0` (overridable via `.env`).
- `.env`, `.venv/`, `data/`, and Terraform state/plan files excluded via `.gitignore`.

---

## Phase 2 — Repository and Plugin Contract

**Status:** Complete (Gate PASSED)

### Implemented
- `pyproject.toml`: pytest (`pythonpath`, `live` marker) and Ruff (`py312`, line-length 100) config.
- `starterkit/config.py`: `AppConfig` and `load_config()` with timezone, agent mode, storage provider, and upload cap validation.
- `starterkit/schemas/common.py`: UTC normalization (`ensure_utc`, `to_local_tz`), `TimeInterval`, `DocumentContract`, `TaskContract`, `RiskContract`, `ProposedActionContract`, `ToolEventContract`, `Metric`, and `ChartSpec`.
- `starterkit/core/plugins.py`: `ServiceContext`, `DomainPlugin`, `PluginRegistry`, `UnknownDomainError`, and `build_default_registry()`.
- Four stub domain plugins under `starterkit/domains/`: `academic` (CampusPilot), `finance` (Vyapar360), `healthcare` (CareBridge), and `productivity` (LifeOps).

### Executed Checks & Results
| Check | Command | Exit Code | Result |
|---|---|---|---|
| Ruff lint | `.\.venv\Scripts\python.exe -m ruff check starterkit tests scripts` | `0` | `All checks passed!` |
| Phase 2 unit tests | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_phase2_registry_and_schemas.py -v` | `0` | `7 passed in 0.55s` |

---

## Phase 3 — Persistence, Agent Runtime, and Approval

**Status:** Complete (Offline Gate PASSED; Live Bedrock smoke test remains BLOCKED from Phase 1)

### Implemented
- `starterkit/db/models.py`: SQLModel tables (`workspaces`, `documents`, `domain_records`, `tasks`, `risks`, `actions`, `chat_messages`, `tool_events`) with domain+workspace indexes and UTC timestamps.
- `starterkit/db/repository.py`: `Repository` with `PRAGMA foreign_keys=ON`, short-lived sessions, domain+workspace scoping on every query, and explicit `reset_workspace()`.
- `starterkit/core/approvals.py`: `ApprovalService` enforcing `pending -> approved/rejected -> executing -> succeeded/failed`, immutable payloads, idempotency, cross-workspace/domain guards, and internal-only handlers (`create_task`, `export_draft`, `create_calendar_event`).
- `starterkit/core/runtime.py`: `AgentRuntime`, `ToolTraceHook` (Strands `HookProvider` with `BeforeToolCallEvent`/`AfterToolCallEvent`), and `FakeOfflineRuntime` with `[OFFLINE DEMO MODE]` labeling and real tool trace persistence.

### Executed Checks & Results
| Check | Command | Exit Code | Result |
|---|---|---|---|
| Ruff lint | `.\.venv\Scripts\python.exe -m ruff check starterkit tests scripts` | `0` | `All checks passed!` |
| Phase 2–3 unit tests | `.\.venv\Scripts\python.exe -m pytest tests/unit -v` | `0` | `10 passed in 3.68s` |

---

## Phase 4 — Shared Ingestion and Extraction

**Status:** Complete (Offline Gate PASSED)

### Implemented
- `starterkit/services/storage.py`: `LocalStorageAdapter` (safe filenames, path-traversal rejection, SHA-256, 10 MB cap) and `S3StorageAdapter` (private bucket, AES256 encryption, scoped prefix).
- `starterkit/services/ingestion.py`: `parse_document_bytes()` and `ingest_file()` supporting `.csv`, `.json`, `.xlsx`, `.pdf` (`pymupdf`), `.png`/`.jpg`/`.jpeg` (`Pillow`), and `.txt` with row/page caps and SHA-256 deduplication.
- `starterkit/services/extraction.py`: `extract_document()` with Pydantic validation, 1 bounded repair attempt, source provenance, unverified field flagging, and `commit_confirmed_records()`.

### Executed Checks & Results
| Check | Command | Exit Code | Result |
|---|---|---|---|
| Ruff lint | `.\.venv\Scripts\python.exe -m ruff check starterkit tests scripts` | `0` | `All checks passed!` |
| Phase 2–4 unit tests | `.\.venv\Scripts\python.exe -m pytest tests/unit -v` | `0` | `15 passed in 6.63s` |

---

## Phase 5 — Shared Scheduling, Risks, and Reporting

**Status:** Complete (Gate PASSED)

### Implemented
- `starterkit/services/scheduling.py`: OR-Tools CP-SAT `schedule_tasks()` with integer minute slots, fixed commitments, flexible tasks, working windows, breaks, deadlines, dependencies, cycle/conflict detection, weighted priority + disruption minimization, 3s solver bound, and independent `verify_schedule_result()`.
- `starterkit/services/reports.py`: `build_risk_card()`, `export_report_csv()`, and `export_report_markdown()`.

### Executed Checks & Results
| Check | Command | Exit Code | Result |
|---|---|---|---|
| Ruff lint | `.\.venv\Scripts\python.exe -m ruff check starterkit tests scripts` | `0` | `All checks passed!` |
| Phase 2–5 unit tests | `.\.venv\Scripts\python.exe -m pytest tests/unit -v` | `0` | `20 passed in 6.09s` |

---

## Phase 6 — Universal Browser UI

**Status:** Complete (Gate PASSED)

### Implemented
- `app.py`: Streamlit multipage entrypoint using `st.navigation` and `st.Page`.
- `starterkit/ui/context.py`: `init_ui_session()`, cached `Repository` and `PluginRegistry`, and storage adapter factory.
- `starterkit/ui/widgets.py`: Shared `render_metrics_row()`, `render_chart_spec()` (Plotly), and `render_risk_cards()` without unsafe HTML.
- `starterkit/ui/pages.py`: Sidebar (domain switch, workspace, live/offline mode, confirmed demo reset) + all 6 shared pages (`Overview`, `Agent`, `Documents`, `Planner`, `Actions`, `Activity`).
- `tests/ui/test_phase6_ui.py`: Streamlit `AppTest` suite verifying all 6 pages, action approval, chat rerun idempotency, and domain switching.

### Executed Checks & Results
| Check | Command | Exit Code | Result |
|---|---|---|---|
| Ruff lint | `.\.venv\Scripts\python.exe -m ruff check app.py starterkit tests scripts` | `0` | `All checks passed!` |
| Phase 2–6 unit & UI tests | `.\.venv\Scripts\python.exe -m pytest tests/unit tests/ui -v` | `0` | `22 passed in 17.77s` |

---

## Phase 7 — Academic Plugin: CampusPilot

**Status:** Complete (Offline Gate PASSED)

### Implemented
- `starterkit/domains/academic/schemas.py`: `SubjectAttendanceInput`, `SubjectMarksInput`, `ExamInput`, `AssignmentInput`.
- `starterkit/domains/academic/rules.py`: `calculate_attendance_recovery_core()`, `simulate_absence_core()`, `calculate_required_marks_core()`, `analyze_academic_risks()`, and `seed_academic_demo()` (4 subjects, 2 attendance risks, 4 exams, 6 assignments, 2 fixed lectures).
- `starterkit/domains/academic/tools.py`: 7 Strands `@tool`s (`get_student_profile`, `calculate_attendance_recovery`, `calculate_required_marks`, `identify_academic_risks`, `optimize_study_schedule`, `simulate_absence`, `draft_faculty_email`).
- `starterkit/domains/academic/dashboard.py`: KPIs, attendance bar chart, eligibility table, interactive absence simulator, marks & exam countdown.

### Executed Checks & Results
| Check | Command | Exit Code | Result |
|---|---|---|---|
| Ruff lint | `.\.venv\Scripts\python.exe -m ruff check app.py starterkit tests scripts` | `0` | `All checks passed!` |
| Phase 2–7 unit & UI tests | `.\.venv\Scripts\python.exe -m pytest tests/unit tests/ui -v` | `0` | `26 passed in 15.66s` |

---

## Phase 8 — Finance Plugin: Vyapar360

**Status:** Complete (Offline Gate PASSED)

### Implemented
- `starterkit/domains/finance/schemas.py`: `LedgerTransactionInput` with `Decimal` amounts and GST rates.
- `starterkit/domains/finance/rules.py`: `calculate_cashflow_core()`, `calculate_profit_margin_core()`, `identify_overdue_payments_core()`, `detect_duplicate_transactions_core()`, `simulate_business_scenario_core()`, `forecast_cash_balance_core()`, `calculate_gst_summary_core()` (with `Decimal` rounding), `analyze_finance_risks()`, and `seed_finance_demo()` (90-day synthetic ledger).
- `starterkit/domains/finance/tools.py`: 8 Strands `@tool`s including `draft_payment_reminder` (proposes action only).
- `starterkit/domains/finance/dashboard.py`: Revenue/cash/receivables/shortage KPIs, forecast chart, ₹25,000 inventory purchase simulator, overdue & duplicate tables.

### Executed Checks & Results
| Check | Command | Exit Code | Result |
|---|---|---|---|
| Ruff lint | `.\.venv\Scripts\python.exe -m ruff check app.py starterkit tests scripts` | `0` | `All checks passed!` |
| Phase 2–8 unit & UI tests | `.\.venv\Scripts\python.exe -m pytest tests/unit tests/ui -v` | `0` | `29 passed in 16.94s` |

---

## Phase 9 — Healthcare Plugin: CareBridge

**Status:** Complete (Offline Gate PASSED)

### Implemented
- `starterkit/domains/healthcare/schemas.py`: `LabMarkerInput`, `PrescriptionItemInput`.
- `starterkit/domains/healthcare/rules.py`: `evaluate_marker_status()`, `compare_lab_markers_core()` (refuses incompatible units), `check_missing_instructions_core()`, `build_prescribed_medication_schedule_core()` (blocks unverified Rx; fixed timing for verified Rx), `analyze_healthcare_risks()`, and `seed_healthcare_demo()`.
- `starterkit/domains/healthcare/tools.py`: 7 Strands `@tool`s including `generate_consultation_summary` (source-linked draft for approval).
- `starterkit/domains/healthcare/dashboard.py`: Lab marker trend chart, range status table, prescription verification alerts, fixed care schedule, appointments.

### Executed Checks & Results
| Check | Command | Exit Code | Result |
|---|---|---|---|
| Ruff lint | `.\.venv\Scripts\python.exe -m ruff check app.py starterkit tests scripts` | `0` | `All checks passed!` |
| Phase 2–9 unit & UI tests | `.\.venv\Scripts\python.exe -m pytest tests/unit tests/ui -v` | `0` | `32 passed in 16.55s` |

---

## Phase 10 — Productivity Plugin: LifeOps

**Status:** Complete (Offline Gate PASSED)

### Implemented
- `starterkit/domains/productivity/schemas.py`: `RawCommitmentInput`.
- `starterkit/domains/productivity/rules.py`: `extract_tasks_from_text_core()` (no guessed dates), `detect_schedule_conflicts_core()`, `calculate_task_priority_core()`, `optimize_daily_schedule_core()`, `reschedule_unfinished_tasks_core()`, `analyze_productivity_risks()`, and `seed_productivity_demo()` (10 tasks, 2 fixed meetings).
- `starterkit/domains/productivity/tools.py`: 8 Strands `@tool`s including `propose_calendar_event` and `draft_email`.
- `starterkit/domains/productivity/dashboard.py`: Active/fixed/workload/conflict KPIs and interactive urgent-meeting replan simulator.

### Executed Checks & Results
| Check | Command | Exit Code | Result |
|---|---|---|---|
| Ruff lint | `.\.venv\Scripts\python.exe -m ruff check app.py starterkit tests scripts` | `0` | `All checks passed!` |
| Phase 2–10 unit & UI tests | `.\.venv\Scripts\python.exe -m pytest tests/unit tests/ui -v` | `0` | `36 passed in 18.19s` |

---

## Phase 11 — Integration, Security, and Regression

**Status:** Complete (Offline Gate PASSED; `live` marker deselected/blocked from Phase 1)

### Implemented
- `scripts/run_checks.ps1`: Regression script running Ruff, offline pytest (`-m "not live"`), `pip check`, and Terraform checks.
- `tests/integration/test_phase11_integration_security.py`: End-to-end `upload -> confirm -> analyze -> agent -> action -> audit` tests across all 4 domains (< 3s deterministic target verified), prompt-injection safety, cross-domain action guard, and graceful `NoCredentialsError` handling.
- `tests/integration/test_live_bedrock.py`: Opt-in `@pytest.mark.live` test wrapping `scripts/smoke_bedrock.py`.

### Executed Checks & Results
| Check | Command | Exit Code | Result |
|---|---|---|---|
| Ruff lint | `.\.venv\Scripts\python.exe -m ruff check .` | `0` | `All checks passed!` |
| Full offline suite | `.\.venv\Scripts\python.exe -m pytest tests/unit tests/integration tests/ui -q -m "not live"` | `0` | `42 passed, 1 deselected in 20.10s` |
| `pip check` | `.\.venv\Scripts\python.exe -m pip check` | `0` | `No broken requirements found.` |

---

## Phase 12 & 13 — Packaging, Terraform IaC, and Kiro Handoff

**Status:** Complete (Offline & Mocked IaC Gates PASSED; Live AWS Apply NOT RUN / Bedrock Live Gate BLOCKED)

### Implemented
- `Dockerfile` & `.dockerignore`: Python 3.12-slim non-root container exposing port 8501 with `/app/data` volume and zero `.env`/credential copying.
- `infra/`: Terraform root module (`versions.tf`, `providers.tf`, `variables.tf`, `main.tf`, `storage.tf`, `iam.tf`, `compute.tf`, `outputs.tf`, `terraform.tfvars.example`, `README.md`, `.terraform.lock.hcl`) with `enable_s3=false` and `enable_ec2=false` by default, plus `infra/tests/infra.tftest.hcl`.
- `.kiro/steering/`: `product.md`, `tech.md`, `structure.md`.
- `.kiro/specs/reference_specs.md`: Reference requirements/design/test mapping for all 4 domains.
- `README.md`: Quick start, domain switching, test suite, Docker, Terraform, and troubleshooting guide.

### Executed Checks & Results
| Check | Command | Exit Code | Result |
|---|---|---|---|
| Terraform format & validate | `terraform -chdir=infra fmt -check -recursive; terraform -chdir=infra validate` | `0` | `Success! The configuration is valid.` |
| Terraform mocked tests | `terraform -chdir=infra test` | `0` | `3 passed, 0 failed` (`disabled_by_default`, `private_encrypted_s3`, `ec2_imdsv2_encrypted_no_public_ingress`) |
| Streamlit HTTP check | `streamlit run app.py --server.address 127.0.0.1 --server.port 8501` | `0` | `HTTP_STATUS=200` |
| Live AWS Apply / Bedrock | — | — | Live apply not run (requires explicit approval); Live Bedrock smoke test remains **BLOCKED** (`ValidationException: Operation not allowed`) |

---

## Scope Finalization — LifeOps (`productivity`) Only

**Status:** Complete (Gate PASSED)

- Removed `academic` (CampusPilot), `finance` (Vyapar360), and `healthcare` (CareBridge) plugins, their unit tests, and their `.kiro/specs/` folders.
- Set default `APP_DOMAIN=productivity` in `.env`, `.env.example`, `starterkit/config.py`, `starterkit/core/plugins.py`, and `starterkit/ui/context.py`.
- Updated `tests/unit/test_phase2_registry_and_schemas.py`, `tests/unit/test_phase4_ingestion_and_extraction.py`, `tests/ui/test_phase6_ui.py`, and `tests/integration/test_phase11_integration_security.py` to target `productivity` (`LifeOps`).
- Updated `.kiro/steering/product.md`, `.kiro/specs/reference_specs.md`, and `README.md`.

### Executed Checks & Results
| Check | Command | Exit Code | Result |
|---|---|---|---|
| Ruff lint | `.\.venv\Scripts\python.exe -m ruff check .` | `0` | `All checks passed!` |
| Offline test suite | `.\.venv\Scripts\python.exe -m pytest tests/unit tests/integration tests/ui -v -m "not live"` | `0` | `29 passed, 1 deselected in 52.43s` |

---

## Live AWS Deployment (Terraform Apply — S3 + IAM + SG + EC2)

**Status:** Applied (`9 added, 0 changed, 0 destroyed`) — S3 Roundtrip **PASSED**; EC2 SSM **NOT REGISTERED** (private subnet without NAT/VPC endpoints)

### Provisioned Resources (`ap-south-1`, Account `956867427809`)
- **S3 Bucket:** `universal-agent-956867427809-ap-south-1` (private, public access blocked, `AES256`)
- **EC2 Instance:** `i-0a372de8bbbc65ac2` (`t3.small`, `ami-088eb9d59b000755d`, 20 GB encrypted `gp3`, IMDSv2 required, no public IP)
- **IAM Role / Profile:** `universal-agent-ec2-role` / `universal-agent-instance-profile`
- **Security Group:** `sg-0bed752f12ac5efb2` (zero public inbound ports)

### Executed Live Verification
| Check | Result |
|---|---|
| `terraform apply demo.tfplan` | `Apply complete! Resources: 9 added, 0 changed, 0 destroyed.` |
| Live S3 upload & read (`S3StorageAdapter`) | `S3_ROUNDTRIP_OK: s3://universal-agent-956867427809-ap-south-1/universal-agent/productivity/default/e2c57e9cd3e7475fbc5299b38c29657b_demo_tasks.csv 212 bytes` |
| Live EC2 SSM registration check | Empty — `i-0a372de8bbbc65ac2` has no public IP and subnet `subnet-0f16480950fca2b7a` lacks outbound internet/VPC endpoints for SSM and Docker pull |
| Live LLM provider | `.env` configured with `LLM_PROVIDER=groq` (`openai/gpt-oss-120b`), `STORAGE_PROVIDER=s3` |

### EC2 Docker Deployment Update (`associate_public_ip = true`, zero inbound ports)
- Replaced EC2 instance via Terraform with `i-02aaa978d8ea00325` (`associate_public_ip_address = true` for outbound HTTPS to SSM/S3/Groq while keeping zero public inbound ports on `sg-0bed752f12ac5efb2`).
- SSM Agent status: `Online` (`Amazon Linux`, agent `3.3.5828.0`).
- Updated `Dockerfile` to include `.streamlit/` and `sample_data/` and skip Windows-only `pywin32==` on Linux.
- Deployed via AWS SSM `send-command` (`babf76da-f7c4-44c2-b246-9534a393e86e`):
  - `STATUS=Success`
  - `HTTP_STATUS=200` on `http://127.0.0.1:8501`
  - `lifeops-agent Up 10 seconds 0.0.0.0:8501->8501/tcp` (configured with `LLM_PROVIDER=groq`, `STORAGE_PROVIDER=s3`, `S3_BUCKET=universal-agent-956867427809-ap-south-1`).














