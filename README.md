# Clearance

**Live Demo:** [https://clearance-desk.onrender.com](https://clearance-desk.onrender.com) *(free Render tier — first request after idle may take ~20–40s to wake)* · **Interactive API Docs:** [https://clearance-desk.onrender.com/docs](https://clearance-desk.onrender.com/docs)

Clearance reads a new-business insurance folder and writes a short underwriting memo: `quote`, `refer`, `decline`, `incomplete`, or `out_of_scope`. **Deterministic Python rules** decide the recommendation and the premium. **The model** supplies cited facts from messy client files and submits a memo that must agree with those rules. **A person** binds the policy.

The people, the documents, and the carrier prices are fictional. Nothing in this repository is a real book of business, a government ID, or a filed rate. SDIP in this project is points inside the window, not the legal Massachusetts worksheet.

```mermaid
flowchart TD
  folder["Client Folder (PDF / TXT / Form / CRM Webhook)"] --> api["FastAPI + Request-ID Middleware"]
  api --> intake["PDF & Text Intake Service"]
  intake --> docs["Documents in SQLite"]
  api --> loop["8-Step Agent Loop"]
  loop --> providers["Model Providers (Gemini / OpenAI / Ollama / xAI / Fake)"]
  loop --> tools["5 Guardrailed Tools: list · read · record · evaluate · submit"]
  tools --> clearance["Clearance Service (Citation Verification)"]
  clearance --> rules["Deterministic Python Rules"]
  clearance --> rating["6-Carrier Rater Engine"]
  loop --> trace["Run Steps, Latency & Guardrail Metrics"]
  person["Underwriter / Producer"] --> bind["POST /cases/{id}/bind"]
  bind --> book["Policy Book & Printable HTML/PDF Binder"]
  rules --> book
```

## Architecture & Guardrails

- **5-Tool Agent Loop (8-Step Budget):** `list_documents`, `read_document`, `record_facts`, `evaluate`, and `submit_memo`.
- **Zero Uncited Hallucinations:** `record_facts` rejects any extracted field whose exact `quote` does not appear in the case's source documents or whose `value` does not appear inside the `quote`.
- **Zero AI Pricing or Binding Authority:** `build_memo` is the only writer of a memo. Even if a prompt-injection note tells the model to quote `$1.00` (see the `injection-note` dossier), the carrier and premium always come from `shop()`, and `submit_memo` rejects any recommendation that disagrees with `recommend()`. There is **no `bind` tool** — `POST /cases/{id}/bind` re-runs the rules before issuing a policy.
- **Multi-Provider LLM Support:** Switch seamlessly via `CLEARANCE_MODEL`:
  - `fake` — zero-cost deterministic demo script (no API key required)
  - `gemini` — Google Gemini (`GEMINI_API_KEY`, default `gemini-2.5-flash`)
  - `openai` — OpenAI (`OPENAI_API_KEY`, default `gpt-4o-mini`)
  - `ollama` — free local LLM via Ollama (`OLLAMA_BASE_URL`, default `qwen2.5:7b`)
  - `xai` / `live` — xAI (`XAI_API_KEY`, `grok-4.7`) or configured live provider
- **Real PDF Intake & CRM Webhook Triage:**
  - `POST /cases/{id}/upload` extracts text from multi-page `.pdf` and text documents.
  - `POST /webhooks/intake` ingests structured or messy CRM / GoHighLevel leads, runs the clearance loop, and returns structured triage JSON (`recommendation`, `carrier`, `premium`, `missing`, `bind_eligible`).
- **6-Carrier Market Sheet, Policy Book & Printable Memo:**
  - Compare all six fictional carriers side-by-side (`GET /cases/{id}/offers`), audit bound policies (`GET /policies`), and export a printable/save-as-PDF underwriting memo & binder (`GET /cases/{id}/memo.html`).
- **Observability:** Structured JSON request logs, `X-Request-ID` & `X-Process-Time-Ms` response headers, and per-run step latency, token counts, and guardrail rejection counters (`GET /runs/{run_id}`).

A quote for Marcus Hale on `2026-06-15` is **Northglass Auto at $738.00**.

---

## Quick Start (Local)

Python 3.12 or newer. In PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:CLEARANCE_MODEL = "fake"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open [http://127.0.0.1:8000/](http://127.0.0.1:8000/):
- Walk the **Driver → Vehicle → Record** form, **upload PDF/text client files**, or run a 1-click sample dossier (**Marcus Hale**, **Helen Brooks**, **Injection note**, or **Rosa Nguyen**).
- Inspect the **6-Carrier Market Sheet**, **Guardrail & Run Telemetry**, **Verified Citations**, and **Agent Tool Timeline**, export the **Printable Memo / PDF**, or switch to the **Policy Book** tab after binding.

### Run with Docker (1 Command)

```bash
docker build -t clearance-desk .
docker run --rm -p 8000:8000 -e CLEARANCE_MODEL=fake clearance-desk
```

Also includes [`render.yaml`](render.yaml) for zero-cost cloud deployment.

---

## API Walkthrough (PowerShell)

```powershell
$base = "http://127.0.0.1:8000"

# Option A: One-call CRM / GoHighLevel webhook triage
$lead = @{
  source = "gohighlevel"
  contact_id = "ghl-1042"
  fields = @{
    insured_name = "Marcus Hale"
    license_number = "S10000023"
    license_issued_on = "2014-03-01"
    license_expires_on = "2028-03-01"
    vin = "1FAKE0HALE0CAR001"
    plate = "MA 4KTP92"
    vehicle_year = 2018
    prior_policy_expires_on = "2027-03-01"
    sdip_points = 0
    line_of_business = "auto"
  }
} | ConvertTo-Json -Depth 4

$triage = Invoke-RestMethod -Method Post -Uri "$base/webhooks/intake?today=2026-06-15" -ContentType "application/json" -Body $lead
Invoke-RestMethod -Method Post -Uri "$base/cases/$($triage.case_id)/bind?today=2026-06-15"
```

---

## Tests & Evaluations

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m evals.run_eval
```

- **Automated Test Suite:** Covers REST endpoints, PDF upload extraction, CRM webhook triage, prompt-injection defense, citation verification, 6-carrier rating, bind rules, multi-provider tool calling (Gemini, OpenAI, Ollama, xAI, Fake), observability headers, policy book ledger, and printable memo export.
- **Evaluation Harness (`10/10` Dossiers):**
  - `structural: 10/10` — deterministic rule & rating lock across clean quotes, expired licenses, high SDIP referrals, conflicting registrations (`rosa-nguyen`), out-of-scope lines (`homeowners`, `life`), incomplete folders, and adversarial prompt injection (`injection-note`).
  - `live (qwen2.5:7b via local Ollama): 10/10` — measured end-to-end across all 10 dossiers on a local 7B model driving the real 5-tool loop with temperature `0`.
  - Benchmark any live LLM provider:
    ```powershell
    .\.venv\Scripts\python.exe -m evals.run_eval --live --provider gemini
    .\.venv\Scripts\python.exe -m evals.run_eval --live --provider openai
    .\.venv\Scripts\python.exe -m evals.run_eval --live --provider ollama
    ```

---

## Architecture Decision Records & Docs

- Architecture overview: [`docs/architecture.md`](docs/architecture.md)
- ADR 001 — Rules decide coverage: [`docs/decisions/001-rules-decide.md`](docs/decisions/001-rules-decide.md)
- ADR 002 — Single-function agent loop: [`docs/decisions/002-one-loop.md`](docs/decisions/002-one-loop.md)
- ADR 003 — Single-file SQLite storage: [`docs/decisions/003-sqlite.md`](docs/decisions/003-sqlite.md)
- ADR 004 — Versioned prompt files: [`docs/decisions/004-prompt-files.md`](docs/decisions/004-prompt-files.md)
- ADR 005 — Fake model in CI: [`docs/decisions/005-fake-model-in-ci.md`](docs/decisions/005-fake-model-in-ci.md)
- Demo script & runbook: [`docs/demo-script.md`](docs/demo-script.md) · [`docs/runbook.md`](docs/runbook.md)
