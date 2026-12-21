from io import BytesIO
from pathlib import Path
import sqlite3
from datetime import date

from pypdf import PdfReader

from app.agent.loop import run_case
from app.errors import ClearanceError
from app.providers.base import Model
from app.services import cases, clearance

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
TEXT_EXTENSIONS = {".txt", ".md", ".csv", ".json", ".log"}
WEBHOOK_FIELDS = (
    "insured_name",
    "license_number",
    "license_issued_on",
    "license_expires_on",
    "vin",
    "plate",
    "vehicle_year",
    "prior_policy_expires_on",
    "sdip_points",
    "line_of_business",
)


def extract_uploaded_text(filename: str, raw: bytes) -> tuple[str, str]:
    cleaned_name = (filename or "").strip()
    if not cleaned_name:
        raise ClearanceError("The uploaded file needs a name.")
    if not raw:
        raise ClearanceError("The uploaded file is empty.")
    if len(raw) > MAX_UPLOAD_BYTES:
        raise ClearanceError("The uploaded file exceeds the 5 MB desk limit.")

    suffix = Path(cleaned_name).suffix.lower()
    if suffix == ".pdf":
        text = _extract_pdf_text(raw)
        if not text.strip():
            raise ClearanceError("No readable text was found in the PDF.")
        return cleaned_name, text

    if suffix in TEXT_EXTENSIONS or suffix == "":
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            try:
                text = raw.decode("latin-1")
            except UnicodeDecodeError as exc:
                raise ClearanceError("The uploaded file is not readable text.") from exc
        if not text.strip():
            raise ClearanceError("The uploaded file is empty.")
        return cleaned_name, text

    raise ClearanceError(f"Unsupported file type {suffix}. Upload a PDF or text file.")


def _extract_pdf_text(raw: bytes) -> str:
    try:
        reader = PdfReader(BytesIO(raw))
    except Exception as exc:
        raise ClearanceError("The PDF file could not be parsed.") from exc
    pages: list[str] = []
    for index, page in enumerate(reader.pages, start=1):
        extracted = (page.extract_text() or "").strip()
        if extracted:
            pages.append(f"[Page {index}]\n{extracted}")
    return "\n\n".join(pages)


def ingest_webhook_lead(
    conn: sqlite3.Connection,
    payload: dict,
    model: Model,
    today: date,
) -> dict:
    """Ingests a CRM / GoHighLevel intake payload, runs the clearance agent + deterministic rules, and returns triage."""
    lines: list[str] = []
    fields = payload.get("fields") if isinstance(payload.get("fields"), dict) else payload
    for key in WEBHOOK_FIELDS:
        val = fields.get(key)
        if val is not None and str(val).strip():
            lines.append(f"{key}: {str(val).strip()}")

    extra_docs = payload.get("documents") or []
    note = str(payload.get("note") or "").strip()
    if not lines and not extra_docs and not note:
        raise ClearanceError("The webhook payload contains no intake fields or documents.")

    created = cases.create_case(conn)
    case_id = created["id"]
    source = str(payload.get("source") or "crm-webhook").strip() or "crm-webhook"

    if lines:
        cases.add_document(conn, case_id, f"{source}-lead.txt", "\n".join(lines))
    if note:
        cases.add_document(conn, case_id, f"{source}-note.txt", note)
    for item in extra_docs:
        if isinstance(item, dict) and str(item.get("name") or "").strip() and str(item.get("body_text") or "").strip():
            cases.add_document(conn, case_id, str(item["name"]), str(item["body_text"]))

    run_result = run_case(conn, case_id, model, today)
    folder = clearance.present(conn, case_id)
    memo = folder.get("memo")
    return {
        "case_id": case_id,
        "source": source,
        "external_id": payload.get("external_id") or payload.get("contact_id"),
        "run_id": run_result["run_id"],
        "run_status": run_result["status"],
        "memo": memo,
        "facts_count": len(folder.get("facts") or []),
        "bind_eligible": bool(memo and memo.get("recommendation") == "quote"),
    }
