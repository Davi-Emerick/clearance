from collections.abc import Iterator
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
import sqlite3
from typing import Any

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.agent.loop import RunFailed, read_run, run_case
from app.db import connect, db_path, init_db
from app.errors import ClearanceError
from app.observability import RequestContextMiddleware
from app.providers.base import Model, model_for_request, provider_catalog
from app.services import book, cases, clearance, intake


@asynccontextmanager
async def lifespan(_app: FastAPI):
    conn = connect(db_path())
    try:
        init_db(conn)
    finally:
        conn.close()
    yield


app = FastAPI(title="Clearance", lifespan=lifespan)
app.add_middleware(RequestContextMiddleware)
STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
DOSSIER_DIR = Path(__file__).resolve().parent.parent / "evals" / "dossiers"


class DocumentIn(BaseModel):
    name: str
    body_text: str


class FactIn(BaseModel):
    name: str
    value: str
    document_id: str = ""
    quote: str = ""


class CloseIn(BaseModel):
    note: str = ""


class WebhookIntakeIn(BaseModel):
    source: str = "crm-webhook"
    external_id: str | None = None
    contact_id: str | None = None
    fields: dict[str, Any] = Field(default_factory=dict)
    note: str = ""
    documents: list[DocumentIn] = Field(default_factory=list)


def get_conn() -> Iterator[sqlite3.Connection]:
    conn = connect(db_path())
    try:
        init_db(conn)
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_model() -> Model:
    try:
        return model_for_request()
    except ClearanceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


def _run(action):
    try:
        return action()
    except ClearanceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@app.get("/", include_in_schema=False)
def desk_page():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/providers")
def get_providers() -> dict[str, Any]:
    return provider_catalog()


@app.get("/policies")
def get_policies(limit: int = 50, conn: sqlite3.Connection = Depends(get_conn)):
    return _run(lambda: book.list_policies(conn, limit))


@app.get("/runs/{run_id}")
def get_run(run_id: str, conn: sqlite3.Connection = Depends(get_conn)):
    return _run(lambda: read_run(conn, run_id))


@app.post("/cases", status_code=201)
def post_case(conn: sqlite3.Connection = Depends(get_conn)):
    return _run(lambda: cases.create_case(conn))


@app.get("/cases/{case_id}")
def get_case(case_id: str, conn: sqlite3.Connection = Depends(get_conn)):
    return _run(lambda: clearance.present(conn, case_id))


@app.get("/cases/{case_id}/offers")
def get_case_offers(
    case_id: str,
    today: date | None = None,
    conn: sqlite3.Connection = Depends(get_conn),
):
    clock = today or date.today()
    return _run(lambda: clearance.market_sheet(conn, case_id, clock))


@app.get("/cases/{case_id}/memo.html", response_class=HTMLResponse)
def get_case_memo_html(
    case_id: str,
    today: date | None = None,
    conn: sqlite3.Connection = Depends(get_conn),
):
    clock = today or date.today()
    return HTMLResponse(_run(lambda: clearance.render_memo_html(conn, case_id, clock)))


@app.post("/cases/{case_id}/facts", status_code=201)
def post_facts(
    case_id: str,
    facts: list[FactIn],
    today: date | None = None,
    conn: sqlite3.Connection = Depends(get_conn),
):
    clock = today or date.today()
    submitted = [item.model_dump() for item in facts]
    return _run(lambda: clearance.record_facts(conn, case_id, submitted, clock))


@app.post("/cases/{case_id}/run")
def post_run(
    case_id: str,
    today: date | None = None,
    conn: sqlite3.Connection = Depends(get_conn),
    model: Model = Depends(get_model),
):
    clock = today or date.today()
    try:
        return _run(lambda: run_case(conn, case_id, model, clock))
    except RunFailed as exc:
        return JSONResponse(status_code=500, content={"run_id": exc.run_id})


@app.post("/cases/{case_id}/evaluate")
def post_evaluate(
    case_id: str,
    today: date | None = None,
    conn: sqlite3.Connection = Depends(get_conn),
):
    clock = today or date.today()
    return _run(lambda: clearance.evaluate(conn, case_id, clock))


@app.post("/cases/{case_id}/bind")
def post_bind(
    case_id: str,
    today: date | None = None,
    conn: sqlite3.Connection = Depends(get_conn),
):
    clock = today or date.today()
    return _run(lambda: book.bind_case(conn, case_id, clock))


@app.post("/cases/{case_id}/close")
def post_close(
    case_id: str,
    body: CloseIn,
    conn: sqlite3.Connection = Depends(get_conn),
):
    return _run(lambda: book.close_case(conn, case_id, body.note))


@app.post("/cases/{case_id}/documents", status_code=201)
def post_document(
    case_id: str,
    body: DocumentIn,
    conn: sqlite3.Connection = Depends(get_conn),
):
    return _run(lambda: cases.add_document(conn, case_id, body.name, body.body_text))


@app.post("/cases/{case_id}/upload", status_code=201)
async def post_upload(
    case_id: str,
    file: UploadFile = File(...),
    conn: sqlite3.Connection = Depends(get_conn),
):
    raw = await file.read()

    def _store():
        name, text = intake.extract_uploaded_text(file.filename or "", raw)
        doc = cases.add_document(conn, case_id, name, text)
        return {**doc, "extracted_chars": len(text)}

    return _run(_store)


@app.post("/webhooks/intake", status_code=201)
def post_webhook_intake(
    body: WebhookIntakeIn,
    today: date | None = None,
    conn: sqlite3.Connection = Depends(get_conn),
    model: Model = Depends(get_model),
):
    clock = today or date.today()
    try:
        return _run(lambda: intake.ingest_webhook_lead(conn, body.model_dump(), model, clock))
    except RunFailed as exc:
        return JSONResponse(status_code=500, content={"run_id": exc.run_id})


@app.get("/cases/{case_id}/documents/{document_id}")
def get_document(
    case_id: str,
    document_id: str,
    conn: sqlite3.Connection = Depends(get_conn),
):
    return _run(lambda: cases.get_document(conn, case_id, document_id))


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.mount("/dossiers", StaticFiles(directory=DOSSIER_DIR), name="dossiers")
