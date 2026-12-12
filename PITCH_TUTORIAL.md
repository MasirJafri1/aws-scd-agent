# LifeOps — AWS-Focused Jury Pitch Tutorial & Live Demo Playbook

This tutorial walks you **click-by-click** through delivering a winning 3–4 minute hackathon pitch for **LifeOps** using the real files in `sample_data/` and putting **AWS services & cloud architecture** front and center.

---

## 1. Pre-Demo Checklist (2 Minutes Before Pitching)

1. Confirm `.env` is configured (`LLM_PROVIDER=bedrock` when Bedrock model access is enabled, or `LLM_PROVIDER=groq` as your tested fallback — never commit `.env`).
2. Start the Streamlit app:
   ```powershell
   .\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501
   ```
3. Open **http://127.0.0.1:8501** in full-screen browser.
4. Keep these 3 demo files ready on disk inside `sample_data/`:
   - `sample_data/demo_tasks.csv` — structured upload for **Notes & Imports**
   - `sample_data/messy_notes.txt` — unstructured notes for extraction / assistant demo
   - `sample_data/prompt_injection_test.txt` — optional security demo showing prompt-injection defense
5. Keep a second tab or VS Code window open to [infra/](file:///d:/Project_masir/aws-hackathon-scd/infra/) (`iam.tf`, `storage.tf`, `compute.tf`, `tests/infra.tftest.hcl`) so you can flash your Terraform IaC to technical judges.

---

## 2. AWS Services Cheat Sheet (Say These Clearly!)

| AWS Service / Tool | How LifeOps Uses It | Judge-Friendly Talking Point |
|---|---|---|
| **Amazon Bedrock (Nova Lite)** | Foundation model for reasoning, structured extraction, and tool selection (`bedrock:InvokeModel`, `bedrock:InvokeModelWithResponseStream`) | *"We use Amazon Bedrock (`amazon.nova-lite-v1:0` / `apac.amazon.nova-lite-v1:0`) strictly for language reasoning and tool selection — never for doing scheduling math in the LLM."* |
| **Strands Agents SDK** | Official open-source AWS agent framework (`Agent`, `@tool`, `HookProvider`) | *"Strands Agents SDK wires our 8 typed `@tool` functions with real `BeforeToolCallEvent`/`AfterToolCallEvent` hooks that log millisecond timings directly into SQLite."* |
| **Amazon S3 (Optional, IaC-Ready)** | `S3StorageAdapter` + `infra/storage.tf` private encrypted bucket | *"Uploaded documents are isolated per workspace prefix with `AES256` server-side encryption, all 4 public access blocks enabled, and `force_destroy = false`."* |
| **AWS IAM (Least Privilege)** | `infra/iam.tf` scoped EC2 instance role & policy | *"Zero IAM users or hardcoded access keys in our infrastructure. Our Terraform IAM policy scopes only `bedrock:InvokeModel*` to approved model ARNs and `s3:GetObject`/`PutObject`/`ListBucket` to our project prefix."* |
| **Amazon EC2 + IMDSv2** | `infra/compute.tf` private hosting (`associate_public_ip_address = false`) | *"For cloud deployment, our container runs on EC2 with encrypted gp3 EBS, mandatory IMDSv2 (`http_tokens = required`), and zero public inbound security group ports."* |
| **AWS Systems Manager (SSM)** | `AmazonSSMManagedInstanceCore` + port forwarding | *"No SSH port 22 exposed to the internet — operators access Streamlit safely over AWS SSM Session Manager port forwarding (`AWS-StartPortForwardingSession`)."* |
| **Terraform for AWS (`>= 1.7`)** | `infra/*.tf` + `infra/tests/infra.tftest.hcl` | *"Every project-owned AWS resource is 100% Terraform-managed with mocked provider tests (`3 passed, 0 failed`), and defaults `enable_s3=false`, `enable_ec2=false` so validation never creates surprise bills."* |

---

## 3. Minute-by-Minute Live Pitch Script

### Step 1 (0:00 – 0:30) — Hook & Problem
**What to show:** The **Command Center** page.
**What to say:**
> *"Every day, engineers and founders juggle standups, sprint tasks, sudden urgent meetings, and messy notes. Regular AI chatbots hallucinate times, double-book fixed meetings, and invent fake deadlines. We built **LifeOps** — an AWS-powered **neuro-symbolic productivity agent** built with **Strands Agents SDK** and **Amazon Bedrock**, where the LLM handles reasoning and **Google OR-Tools CP-SAT** guarantees mathematically conflict-free schedules."*

---

### Step 2 (0:30 – 1:05) — Load Data & Upload `sample_data/demo_tasks.csv`
**Actions:**
1. Sidebar → check **Confirm workspace reset before loading sample day** → click **Load Sample Day**.
2. Show the **Command Center** KPIs (`Active Tasks`, `Fixed Meetings`, `Total Workload`, `Completed / Conflicts`) and the **Active Tasks by Priority** chart.
3. Click **Notes & Imports** → select `sample_data/demo_tasks.csv` → schema `commitments` → click **Ingest & Extract Preview** → show the editable preview table → click **Confirm & Save Verified Records**.

**What to say:**
> *"Notice two production-grade details: every file is SHA-256 deduplicated and capped at 10 MB, and nothing enters our database until a human confirms the Pydantic-validated preview. In production on AWS, this exact same `S3StorageAdapter` stores files inside a **private, AES-256 encrypted Amazon S3 bucket** scoped by workspace prefix."*

---

### Step 3 (1:05 – 2:00) — Live Agent Tool Calling (The WOW Moment)
**Actions:**
1. Go to **Assistant**.
2. Paste **Prompt 1** (from `sample_data/messy_notes.txt`):
   ```text
   Extract tasks from these notes:
   - Finalize AWS architecture diagram 45m P1
   - Record 3-min backup demo video 30 mins P2
   - Update Terraform variable docs 20m P3
   - Follow up with hackathon mentor on Bedrock quota 15m P2
   ```
3. Next, paste **Prompt 2** (optimize the day):
   ```text
   Check for any schedule conflicts and optimize my daily schedule.
   ```
4. Next, paste **Prompt 3** (sudden disruption):
   ```text
   I just got an urgent 2-hour incident meeting. Replan my unfinished tasks and tell me which ones moved or got deferred.
   ```
5. **Expand the `Tool Trace` dropdown** right below the assistant response!

**What to say:**
> *"Look at the live **Strands Agents SDK Tool Trace** — these are real `BeforeToolCallEvent`/`AfterToolCallEvent` hook logs with exact millisecond durations, not fake UI spinners. First, `extract_tasks_from_text` parses messy text without hallucinating missing dates. Next, `optimize_daily_schedule` and `reschedule_unfinished_tasks` invoke **OR-Tools CP-SAT** to keep our fixed meetings locked, preserve completed work, and show the exact before/after diff of moved and deferred tasks."*

---

### Step 4 (2:00 – 2:35) — Human-in-the-Loop Approvals & Security Defense
**Actions:**
1. In **Assistant**, paste **Prompt 4**:
   ```text
   Propose a calendar event called "Deep Work: Architecture Review" from 2026-12-12T10:00:00Z to 2026-12-12T11:00:00Z, and draft an email to mentor@hackathon.example letting them know our AWS architecture is ready.
   ```
2. Open **Approvals** → click **Approve & Execute** on the calendar event.
3. Open **Activity** to show the persistent **Tool Execution History** and **Action Audit Log**.
4. *(If judges ask about security)* Upload `sample_data/prompt_injection_test.txt` on **Notes & Imports** and show **zero actions were triggered**.

**What to say:**
> *"Agents never take destructive or external actions autonomously. Every calendar write and email draft goes through our **idempotent approval state machine** (`pending → approved → executing → succeeded`). Even if a user double-clicks Approve, duplicate execution is blocked. And untrusted uploaded files are isolated as data — prompt injection cannot execute tools or approve actions."*

---

### Step 5 (2:35 – 3:15) — AWS Infrastructure, Reliability & Close
**What to show:** Quickly flash `infra/iam.tf`, `infra/compute.tf`, and `infra/storage.tf` (or mention the architecture diagram from `PROJECT_DOCS.md`).

**What to say:**
> *"For cloud readiness, all project-owned AWS infrastructure is defined in **Terraform (`infra/`)**:*
> - ***Amazon S3** with public access fully blocked and AES-256 encryption.*
> - ***Least-privilege AWS IAM** scoped strictly to `bedrock:InvokeModel*` and our S3 prefix — no IAM users, no static keys.*
> - ***Amazon EC2** with encrypted EBS, mandatory **IMDSv2**, **zero public inbound ports**, accessed solely via **AWS Systems Manager (SSM) Session Manager**.*
> - *Validated with **mocked Terraform provider tests (`3 passed, 0 failed`)**, **Ruff**, **Docker** (non-root container), and **29 automated tests** across unit, integration, security, and Streamlit UI layers.*
>
> *Our runtime is **Amazon Bedrock-first** (`LLM_PROVIDER=bedrock` with Strands `BedrockModel`). For today's live resilience, we also wired a single env-flag fallback to **Groq (`openai/gpt-oss-120b`)** so the exact same Strands agent & tools work seamlessly regardless of regional model quota. Thank you — happy to take questions!"*

---

## 4. Tough Jury Q&A (Ready-Made Answers)

- **Q: "Why didn't you let the LLM just generate the schedule JSON directly?"**
  - *A:* LLMs are probabilistic and routinely double-book fixed meetings or break dependencies. By pairing **Strands + Bedrock** (intent & tool selection) with **OR-Tools CP-SAT** (constraint satisfaction), we guarantee zero overlaps and explainable infeasibility.
- **Q: "Why is `LLM_PROVIDER=groq` enabled if this is an AWS project?"**
  - *A:* Our architecture, SDK (**Strands Agents SDK**), storage (**S3**), IAM, EC2/SSM, and Terraform IaC are all AWS-native. Setting `LLM_PROVIDER=bedrock` switches directly to **Amazon Bedrock Nova Lite** with zero code changes. We added Groq strictly as an explicit env-controlled fallback while account-level Bedrock model access (`ValidationException: Operation not allowed`) is pending.
- **Q: "How do you prevent prompt injection from uploaded documents?"**
  - *A:* Uploaded content is parsed into typed Pydantic schemas with SHA-256 deduplication, wrapped in untrusted data delimiters, never injected as system instructions, and requires explicit human confirmation + action approval. Tested automatically in `tests/integration/test_phase11_integration_security.py`.
- **Q: "How much does your AWS infrastructure cost?"**
  - *A:* Zero by default — `enable_s3=false` and `enable_ec2=false` in Terraform so dev/test costs nothing. When enabled for production, there are no NAT gateways or load balancers: just one encrypted S3 bucket and an optional SSM-managed EC2 instance.
