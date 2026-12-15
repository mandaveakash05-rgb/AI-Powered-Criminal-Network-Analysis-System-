from datetime import datetime
import logging
import os
from pathlib import Path
import shutil
import sys
from typing import List, Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy.orm import Session
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
import networkx as nx

from .auth import create_local_token, get_current_user
from .database import Base, engine, get_db
from .models import Case, Person
from .schemas import (
    AIReviewCreate,
    CaseCreate,
    CaseLinkCreate,
    CaseNoteCreate,
    CaseResponse,
    CaseUpdate,
    EvidenceReviewUpdate,
    LoginRequest,
    PersonCreate,
    PersonResponse,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.graph.network_analysis import (
    calculate_network_centralities,
    find_shortest_path,
    load_network_graph,
)
from src.integration.nlp_graph_integration import fuse_entities_into_graph
from src.nlp.entity_extraction import extract_entities_from_text
from src.storage.db_service import (
    add_case_note_local,
    authenticate_user,
    create_database_backup,
    delete_case_local,
    ensure_tables_and_seed,
    get_case_details_local,
    link_person_to_case_local,
    list_ai_reviews_local,
    list_audit_logs_local,
    list_evidence_local,
    list_nlp_queue_local,
    list_users,
    record_audit,
    register_evidence_local,
    save_ai_review_local,
    update_case_local,
    update_evidence_review_local,
    update_nlp_queue_status_local,
)

UPLOAD_DIR = PROJECT_ROOT / "uploads" / "persons"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
REPORT_DIR = PROJECT_ROOT / "reports"
REPORT_DIR.mkdir(parents=True, exist_ok=True)
DATA_DIR = PROJECT_ROOT / "data" / "processed"
LOGS_DIR = PROJECT_ROOT / "logs"
LOGS_DIR.mkdir(parents=True, exist_ok=True)

# Non-destructive initialization of SQLite tables
ensure_tables_and_seed()

app = FastAPI(
    title="CRIMENEX Criminal Network Intelligence API",
    description="Backend API for criminal network mapping, case management, evidence vault, NLP & AI triage",
    version="2.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

activity_logger = logging.getLogger("activity")
activity_logger.setLevel(logging.INFO)
if not activity_logger.handlers:
    handler = logging.FileHandler(LOGS_DIR / "activity.log", encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s - %(message)s"))
    activity_logger.addHandler(handler)


class ActivityLogMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response: Response = await call_next(request)
        try:
            activity_logger.info(f"{request.method} {request.url.path} - Status: {response.status_code}")
        except Exception:
            pass
        return response


app.add_middleware(ActivityLogMiddleware)


@app.get("/")
def root():
    return {
        "system": "CRIMENEX Criminal Network Intelligence Platform",
        "status": "online",
        "defcon_level": "ELEVATED (LEVEL 3)",
        "version": "2.1.0",
    }


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "database": "connected",
        "ai_engine": "active",
    }


# =========================================================
# AUTH & RBAC ENDPOINTS
# =========================================================


@app.post("/auth/login")
def login(payload: LoginRequest):
    user = authenticate_user(payload.username, payload.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid username or password")
    token = create_local_token(user["username"], user["role"])
    return {"access_token": token, "token_type": "bearer", "user": user}


@app.get("/auth/users")
def get_users():
    return list_users()


# =========================================================
# PERSON ENDPOINTS (PRESERVED)
# =========================================================


@app.post("/persons", response_model=PersonResponse)
def create_person(person: PersonCreate, db: Session = Depends(get_db)):
    existing = db.query(Person).filter(Person.subject_id == person.subject_id).first()
    if existing:
        raise HTTPException(status_code=400, detail="Subject ID already exists")

    new_person = Person(**person.model_dump())
    db.add(new_person)
    db.commit()
    db.refresh(new_person)
    record_audit(db, "API", "Analyst", "PERSON_CREATE", "person", new_person.subject_id, new_person.full_name)
    return new_person


@app.get("/persons", response_model=List[PersonResponse])
def get_persons(db: Session = Depends(get_db)):
    return db.query(Person).order_by(Person.id.desc()).all()


@app.get("/persons/{subject_id}", response_model=PersonResponse)
def get_person(subject_id: str, db: Session = Depends(get_db)):
    person = db.query(Person).filter(Person.subject_id == subject_id).first()
    if not person:
        raise HTTPException(status_code=404, detail="Person not found")
    return person


@app.put("/persons/{subject_id}", response_model=PersonResponse)
def update_person(subject_id: str, person_data: PersonCreate, db: Session = Depends(get_db)):
    person = db.query(Person).filter(Person.subject_id == subject_id).first()
    if not person:
        raise HTTPException(status_code=404, detail="Person not found")

    for key, value in person_data.model_dump().items():
        setattr(person, key, value)

    db.commit()
    db.refresh(person)
    return person


@app.delete("/persons/{subject_id}")
def delete_person(subject_id: str, db: Session = Depends(get_db)):
    person = db.query(Person).filter(Person.subject_id == subject_id).first()
    if not person:
        raise HTTPException(status_code=404, detail="Person not found")

    if person.profile_image:
        image_path = PROJECT_ROOT / person.profile_image
        if image_path.exists():
            try:
                image_path.unlink()
            except Exception:
                pass

    db.delete(person)
    db.commit()
    return {"message": "Person record deleted", "subject_id": subject_id}


@app.post("/persons/{subject_id}/photo")
def upload_person_photo(subject_id: str, file: UploadFile = File(...), db: Session = Depends(get_db)):
    person = db.query(Person).filter(Person.subject_id == subject_id).first()
    if not person:
        raise HTTPException(status_code=404, detail="Person not found")

    allowed_extensions = {".jpg", ".jpeg", ".png", ".webp"}
    extension = Path(file.filename).suffix.lower()
    if extension not in allowed_extensions:
        raise HTTPException(status_code=400, detail="Only JPG, JPEG, PNG, and WEBP images are allowed")

    filename = f"{subject_id}{extension}"
    file_path = UPLOAD_DIR / filename

    with file_path.open("wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    relative_path = f"uploads/persons/{filename}"
    person.profile_image = relative_path
    db.commit()
    db.refresh(person)

    return {
        "message": "Profile photo uploaded successfully",
        "subject_id": subject_id,
        "profile_image": relative_path,
    }


# =========================================================
# CASE MANAGEMENT ENDPOINTS (PRESERVED + EXTENDED)
# =========================================================


@app.get("/cases", response_model=List[CaseResponse])
def get_cases(db: Session = Depends(get_db)):
    return db.query(Case).order_by(Case.id.desc()).all()


@app.post("/cases", response_model=CaseResponse)
def create_case(case_data: CaseCreate, db: Session = Depends(get_db)):
    existing = db.query(Case).filter(Case.case_id == case_data.case_id).first()
    if existing:
        raise HTTPException(status_code=400, detail="Case ID already exists")

    new_case = Case(**case_data.model_dump())
    db.add(new_case)
    db.commit()
    db.refresh(new_case)
    return new_case


@app.put("/cases/{case_id}")
def update_case(case_id: str, payload: CaseUpdate):
    ok, msg = update_case_local(
        case_id=case_id,
        title=payload.title or case_id,
        subject_id=payload.subject_id,
        priority=payload.priority or "Medium",
        status=payload.status or "Open",
        description=payload.description,
        actor=payload.actor,
    )
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"message": msg, "case_id": case_id}


@app.delete("/cases/{case_id}")
def delete_case(case_id: str, actor: str = Query("AK"), role: str = Query("Lead Investigator")):
    ok, msg = delete_case_local(case_id, actor=actor, role=role)
    if not ok:
        code = 403 if "not authorized" in msg.lower() else 404
        raise HTTPException(status_code=code, detail=msg)
    return {"message": "Case deleted", "case_id": case_id}


@app.get("/cases/{case_id}/details")
def case_details(case_id: str):
    return get_case_details_local(case_id)


@app.post("/cases/{case_id}/notes")
def add_case_note(case_id: str, payload: CaseNoteCreate):
    ok, msg = add_case_note_local(case_id, payload.note_text, actor=payload.author, role="Analyst")
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"message": msg}


@app.post("/cases/{case_id}/links")
def link_case_person(case_id: str, payload: CaseLinkCreate):
    ok, msg = link_person_to_case_local(
        case_id, payload.subject_id, payload.role_in_case, actor=payload.linked_by, role="Analyst"
    )
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"message": msg}


# =========================================================
# EVIDENCE VAULT ENDPOINTS
# =========================================================


@app.get("/evidence")
def get_evidence():
    return list_evidence_local()


@app.post("/evidence")
async def upload_evidence(
    title: str = Form(...),
    case_id: Optional[str] = Form(None),
    notes: Optional[str] = Form(None),
    uploaded_by: str = Form("AK"),
    file: UploadFile = File(...),
):
    content = await file.read()
    ok, msg, info = register_evidence_local(
        title=title,
        case_id=case_id,
        filename=file.filename or "evidence.bin",
        content=content,
        mime_type=file.content_type or "application/octet-stream",
        notes=notes,
        actor=uploaded_by,
        role="Analyst",
    )
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"message": msg, **(info or {})}


@app.patch("/evidence/{evidence_id}/review")
def review_evidence(evidence_id: str, payload: EvidenceReviewUpdate):
    ok, msg = update_evidence_review_local(
        evidence_id=evidence_id,
        review_status=payload.review_status,
        notes=payload.notes,
        actor=payload.reviewer,
        role="Lead Investigator",
    )
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"message": msg}


# =========================================================
# AI HUMAN REVIEW & NLP QUEUE & AUDIT ENDPOINTS
# =========================================================


@app.get("/ai/reviews")
def get_ai_reviews():
    return list_ai_reviews_local()


@app.post("/ai/reviews")
def post_ai_review(payload: AIReviewCreate):
    ok, msg = save_ai_review_local(
        person_id=payload.person_id,
        model_version=payload.model_version,
        anomaly_score=payload.anomaly_score,
        decision=payload.decision,
        rationale=payload.rationale or "",
        actor=payload.reviewer,
        role="Analyst",
    )
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"message": msg}


@app.get("/nlp/queue")
def get_nlp_queue(status: Optional[str] = Query(None)):
    return list_nlp_queue_local(status)


@app.patch("/nlp/queue/{item_id}")
def patch_nlp_queue(item_id: int, status: str = Query(...), actor: str = Query("AK")):
    ok, msg, _ = update_nlp_queue_status_local(item_id, status, actor=actor, role="Lead Investigator")
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"message": msg}


@app.get("/audit-logs")
def get_audit_logs(limit: int = Query(100, ge=1, le=500)):
    return list_audit_logs_local(limit=limit)


@app.post("/system/backup")
def backup_database(actor: str = Query("AK"), role: str = Query("Lead Investigator")):
    ok, msg, path = create_database_backup(actor=actor, role=role)
    if not ok:
        raise HTTPException(status_code=403, detail=msg)
    return {"message": msg, "backup_file": str(path)}


# =========================================================
# NLP REAL-TIME ENTITY EXTRACTION ENDPOINTS (PRESERVED)
# =========================================================


@app.post("/nlp/extract")
def nlp_extract(data: dict):
    text = data.get("text", "")
    if not text.strip():
        raise HTTPException(status_code=400, detail="Text field cannot be empty")

    extracted = extract_entities_from_text(text)
    return {
        "status": "success",
        "total_extracted": len(extracted),
        "entities": extracted,
    }


@app.post("/nlp/fuse-graph")
def nlp_fuse_graph(data: dict):
    text = data.get("text", "")
    if not text.strip():
        raise HTTPException(status_code=400, detail="Text field cannot be empty")

    extracted = extract_entities_from_text(text)
    if not extracted:
        return {"status": "no_entities_found", "nodes_added": 0, "edges_added": 0}

    G = load_network_graph()
    nodes_added, edges_added = fuse_entities_into_graph(G, extracted, source="NLP_LIVE")

    graph_file = DATA_DIR / "criminal_network_with_nlp.graphml"
    nx.write_graphml(G, graph_file)

    return {
        "status": "success",
        "nodes_added": nodes_added,
        "edges_added": edges_added,
        "total_nodes": G.number_of_nodes(),
        "total_edges": G.number_of_edges(),
    }


# =========================================================
# NETWORK ANALYTICS & SHORTEST PATH ENDPOINTS (PRESERVED)
# =========================================================


@app.get("/network/shortest-path")
def get_shortest_path(source: str = Query(...), target: str = Query(...)):
    G = load_network_graph()
    result = find_shortest_path(G, source, target)
    if not result:
        raise HTTPException(status_code=404, detail=f"No path found between {source} and {target}")
    return result


@app.get("/network/influencers")
def get_influencers():
    G = load_network_graph()
    df = calculate_network_centralities(G)
    if not df.empty and "node_type" in df.columns:
        df = df[df["node_type"].str.lower() == "person"]
    return df.to_dict(orient="records")


# =========================================================
# STATISTICS ENDPOINT (PRESERVED)
# =========================================================


@app.get("/statistics")
def statistics(db: Session = Depends(get_db)):
    total_persons = db.query(Person).count()
    high_risk = db.query(Person).filter(Person.risk_level == "High").count()
    medium_risk = db.query(Person).filter(Person.risk_level == "Medium").count()
    low_risk = db.query(Person).filter(Person.risk_level == "Low").count()
    under_investigation = db.query(Person).filter(Person.status == "Under Investigation").count()
    total_cases = db.query(Case).count()

    return {
        "total_persons": total_persons,
        "high_risk": high_risk,
        "medium_risk": medium_risk,
        "low_risk": low_risk,
        "under_investigation": under_investigation,
        "total_cases": total_cases,
    }


# =========================================================
# AI CHATBOT ENDPOINT (PRESERVED)
# =========================================================


class ChatRequest(BaseModel):
    message: str


class ChatResponse(BaseModel):
    reply: str
    user_email: Optional[str] = None


@app.post("/chat", response_model=ChatResponse)
async def chat_endpoint(request: ChatRequest, current_user=Depends(get_current_user)):
    if not request.message:
        raise HTTPException(status_code=400, detail="Message payload required")
    openai_api_key = os.getenv("OPENAI_API_KEY")
    if not openai_api_key:
        raise HTTPException(status_code=500, detail="OpenAI API key not configured")
    try:
        import openai  # lazy import so missing package never blocks app startup

        openai.api_key = openai_api_key
        completion = await openai.ChatCompletion.acreate(
            model="gpt-4o",
            messages=[{"role": "user", "content": request.message}],
        )
        reply = completion.choices[0].message.content
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    return ChatResponse(reply=reply, user_email=current_user.email)
