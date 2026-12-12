# Repository Structure & Plugin Contract

## Layout
- `app.py`: Streamlit multipage entrypoint (6 shared pages)
- `starterkit/core/`: `plugins.py` (`DomainPlugin`, `PluginRegistry`, `ServiceContext`), `runtime.py`, `approvals.py`
- `starterkit/db/`: `models.py` (SQLModel tables), `repository.py` (domain+workspace scoped queries)
- `starterkit/services/`: `storage.py`, `ingestion.py`, `extraction.py`, `scheduling.py`, `reports.py`
- `starterkit/ui/`: `context.py`, `widgets.py`, `pages.py`
- `starterkit/domains/<domain>/`: `plugin.py`, `schemas.py`, `rules.py`, `tools.py`, `dashboard.py`, `prompt.md`
- `infra/`: Terraform root module + `tests/infra.tftest.hcl`
- `tests/`: `unit/`, `integration/`, `ui/`

## Adding a Domain Plugin
1. Create `starterkit/domains/<new_domain>/` implementing `DomainPlugin`.
2. Register it in `build_default_registry()` in `starterkit/core/plugins.py`.
3. No edits to core runtime, persistence, approvals, or shared UI pages are required.
