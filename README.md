# LifeOps — Productivity Agent (Universal Agent Starter Kit)

A local-first, browser-based Python productivity copilot powered by **Streamlit**, **Strands Agents SDK**, **Amazon Bedrock**, **SQLModel/SQLite**, and **OR-Tools CP-SAT**.

## Features (`LifeOps`)
- Task extraction from messy notes (requires confirmation; never guesses missing deadlines)
- Fixed meeting & completed task preservation with conflict detection
- OR-Tools CP-SAT constraint scheduling and urgent-meeting before/after replanning
- Multi-format document ingestion (`CSV`, `JSON`, `XLSX`, `PDF`, `PNG/JPG`, `TXT`) with SHA-256 deduplication
- Human-in-the-loop approval queue for local calendar events and email drafts

---

## Quick Start (Windows PowerShell)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.lock.txt
.\.venv\Scripts\python.exe -m pip check
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501
```

Open **http://127.0.0.1:8501**. Toggle **OFFLINE (Demo Mode)** in the sidebar to test immediately without AWS Bedrock, or **LIVE (Amazon Bedrock)** once model access is enabled.

## Checks & Tests

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m pytest tests/unit tests/integration tests/ui -q -m "not live"
.\.venv\Scripts\python.exe scripts\smoke_bedrock.py
```

## Docker & Terraform

```powershell
docker build -t lifeops-agent .
docker run --rm -p 127.0.0.1:8501:8501 -v agent-data:/app/data -e AGENT_MODE=offline lifeops-agent

terraform -chdir=infra init
terraform -chdir=infra fmt -check -recursive
terraform -chdir=infra validate
terraform -chdir=infra test
```
