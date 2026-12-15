"""Shared SQLite service layer used by FastAPI endpoints and Streamlit local fallback."""

from datetime import datetime
import hashlib
from pathlib import Path
import re
import shutil
import sqlite3
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy.orm import Session

from backend.auth import hash_password, has_permission, verify_password
from backend.database import Base, DATABASE_FILE, SessionLocal, engine
from backend.models import (
    AIReview,
    AuditLog,
    Case,
    CaseHistory,
    CaseNote,
    CasePersonLink,
    EvidenceItem,
    NLPPendingRelationship,
    Person,
    UserAccount,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
EVIDENCE_DIR = PROJECT_ROOT / "uploads" / "evidence"
BACKUP_DIR = PROJECT_ROOT / "database" / "backups"

ALLOWED_EVIDENCE_EXTENSIONS = {
    ".pdf",
    ".txt",
    ".csv",
    ".json",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".log",
    ".md",
    ".xlsx",
}
MAX_EVIDENCE_BYTES = 25 * 1024 * 1024  # 25 MB


def ensure_tables_and_seed() -> None:
    """Create any missing SQLite tables non-destructively and seed demo RBAC accounts once."""
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if db.query(UserAccount).count() == 0:
            demo_users = [
                ("ak", "Akash K. (Lead Investigator)", "Lead Investigator", "crimenex2026"),
                ("admin", "System Administrator", "Admin", "admin2026"),
                ("analyst", "Intel Analyst", "Analyst", "analyst2026"),
                ("reviewer", "Compliance Reviewer", "Reviewer", "reviewer2026"),
            ]
            for uname, fname, role, pw in demo_users:
                pw_hash, salt = hash_password(pw)
                db.add(
                    UserAccount(
                        username=uname,
                        full_name=fname,
                        role=role,
                        password_hash=pw_hash,
                        salt=salt,
                        is_active=True,
                    )
                )
            db.commit()
    finally:
        db.close()


def record_audit(
    db: Session,
    actor: str,
    role: str,
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    details: Optional[str] = None,
) -> None:
    """Persist an immutable audit trail entry."""
    db.add(
        AuditLog(
            actor=actor or "AK",
            role=role or "Analyst",
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            details=details,
        )
    )
    db.commit()


def authenticate_user(username: str, password: str) -> Optional[Dict[str, Any]]:
    """Verify username and password against SQLite UserAccount."""
    ensure_tables_and_seed()
    db = SessionLocal()
    try:
        user = db.query(UserAccount).filter(UserAccount.username == username.strip().lower()).first()
        if not user or not user.is_active:
            return None
        if not verify_password(password, user.password_hash, user.salt):
            return None
        return {
            "username": user.username,
            "full_name": user.full_name,
            "role": user.role,
            "initials": "".join(p[0].upper() for p in user.full_name.split()[:2]) or "AK",
        }
    finally:
        db.close()


def list_users() -> List[Dict[str, Any]]:
    ensure_tables_and_seed()
    db = SessionLocal()
    try:
        rows = db.query(UserAccount).order_by(UserAccount.id.asc()).all()
        return [
            {
                "username": r.username,
                "full_name": r.full_name,
                "role": r.role,
                "is_active": r.is_active,
            }
            for r in rows
        ]
    finally:
        db.close()


# =========================================================================
# CASE MANAGEMENT SERVICES
# =========================================================================


def list_cases_local() -> List[Dict[str, Any]]:
    ensure_tables_and_seed()
    db = SessionLocal()
    try:
        rows = db.query(Case).order_by(Case.id.desc()).all()
        return [
            {
                "id": r.id,
                "case_id": r.case_id,
                "title": r.title,
                "subject_id": r.subject_id,
                "priority": r.priority,
                "status": r.status,
                "description": r.description,
                "created_at": r.created_at.strftime("%Y-%m-%d %H:%M") if r.created_at else "",
            }
            for r in rows
        ]
    finally:
        db.close()


def create_case_local(
    case_id: str,
    title: str,
    subject_id: Optional[str],
    priority: str,
    status: str,
    description: Optional[str],
    actor: str = "AK",
    role: str = "Lead Investigator",
) -> Tuple[bool, str]:
    if not has_permission(role, "create_case"):
        return False, f"Role '{role}' is not authorized to create cases."
    ensure_tables_and_seed()
    db = SessionLocal()
    try:
        if db.query(Case).filter(Case.case_id == case_id).first():
            return False, f"Case ID '{case_id}' already exists."
        c = Case(
            case_id=case_id,
            title=title,
            subject_id=subject_id,
            priority=priority,
            status=status,
            description=description,
        )
        db.add(c)
        db.add(
            CaseHistory(
                case_id=case_id,
                actor=actor,
                action="CREATED",
                details=f"Case created with status '{status}' and priority '{priority}'.",
            )
        )
        db.commit()
        record_audit(db, actor, role, "CASE_CREATE", "case", case_id, title)
        return True, f"Case '{case_id}' created."
    finally:
        db.close()


def update_case_local(
    case_id: str,
    title: str,
    subject_id: Optional[str],
    priority: str,
    status: str,
    description: Optional[str],
    actor: str = "AK",
    role: str = "Lead Investigator",
) -> Tuple[bool, str]:
    if not has_permission(role, "edit_case"):
        return False, f"Role '{role}' is not authorized to edit cases."
    ensure_tables_and_seed()
    db = SessionLocal()
    try:
        c = db.query(Case).filter(Case.case_id == case_id).first()
        if not c:
            return False, f"Case '{case_id}' not found."
        changes = []
        if c.status != status:
            changes.append(f"status: {c.status} -> {status}")
        if c.priority != priority:
            changes.append(f"priority: {c.priority} -> {priority}")
        if c.title != title:
            changes.append("title updated")
        c.title = title
        c.subject_id = subject_id
        c.priority = priority
        c.status = status
        c.description = description
        db.add(
            CaseHistory(
                case_id=case_id,
                actor=actor,
                action="UPDATED",
                details="; ".join(changes) if changes else "Details updated.",
            )
        )
        db.commit()
        record_audit(db, actor, role, "CASE_UPDATE", "case", case_id, "; ".join(changes))
        return True, f"Case '{case_id}' updated."
    finally:
        db.close()


def delete_case_local(case_id: str, actor: str = "AK", role: str = "Lead Investigator") -> Tuple[bool, str]:
    if not has_permission(role, "delete_case"):
        return False, f"Role '{role}' is not authorized to delete cases (requires Lead Investigator or Admin)."
    ensure_tables_and_seed()
    db = SessionLocal()
    try:
        c = db.query(Case).filter(Case.case_id == case_id).first()
        if not c:
            return False, f"Case '{case_id}' not found."
        db.delete(c)
        db.add(CaseHistory(case_id=case_id, actor=actor, action="DELETED", details="Case deleted by authorized user."))
        db.commit()
        record_audit(db, actor, role, "CASE_DELETE", "case", case_id, "Case record deleted.")
        return True, f"Case '{case_id}' deleted."
    finally:
        db.close()


def get_case_details_local(case_id: str) -> Dict[str, List[Dict[str, Any]]]:
    ensure_tables_and_seed()
    db = SessionLocal()
    try:
        notes = (
            db.query(CaseNote)
            .filter(CaseNote.case_id == case_id)
            .order_by(CaseNote.created_at.desc())
            .all()
        )
        links = (
            db.query(CasePersonLink)
            .filter(CasePersonLink.case_id == case_id)
            .order_by(CasePersonLink.created_at.desc())
            .all()
        )
        history = (
            db.query(CaseHistory)
            .filter(CaseHistory.case_id == case_id)
            .order_by(CaseHistory.created_at.desc())
            .all()
        )
        evidence = (
            db.query(EvidenceItem)
            .filter(EvidenceItem.case_id == case_id)
            .order_by(EvidenceItem.created_at.desc())
            .all()
        )
        return {
            "notes": [
                {
                    "id": n.id,
                    "author": n.author,
                    "note_text": n.note_text,
                    "created_at": n.created_at.strftime("%Y-%m-%d %H:%M"),
                }
                for n in notes
            ],
            "links": [
                {
                    "id": l.id,
                    "subject_id": l.subject_id,
                    "role_in_case": l.role_in_case,
                    "linked_by": l.linked_by,
                    "created_at": l.created_at.strftime("%Y-%m-%d %H:%M"),
                }
                for l in links
            ],
            "history": [
                {
                    "action": h.action,
                    "actor": h.actor,
                    "details": h.details,
                    "created_at": h.created_at.strftime("%Y-%m-%d %H:%M"),
                }
                for h in history
            ],
            "evidence": [
                {
                    "evidence_id": e.evidence_id,
                    "title": e.title,
                    "file_name": e.file_name,
                    "sha256_hash": e.sha256_hash,
                    "review_status": e.review_status,
                }
                for e in evidence
            ],
        }
    finally:
        db.close()


def add_case_note_local(case_id: str, note_text: str, actor: str, role: str) -> Tuple[bool, str]:
    if not has_permission(role, "edit_case"):
        return False, f"Role '{role}' cannot add case notes."
    ensure_tables_and_seed()
    db = SessionLocal()
    try:
        db.add(CaseNote(case_id=case_id, author=actor, note_text=note_text.strip()))
        db.add(CaseHistory(case_id=case_id, actor=actor, action="NOTE_ADDED", details=note_text.strip()[:120]))
        db.commit()
        record_audit(db, actor, role, "CASE_NOTE_ADD", "case", case_id, note_text.strip()[:120])
        return True, "Investigation note added."
    finally:
        db.close()


def link_person_to_case_local(
    case_id: str, subject_id: str, role_in_case: str, actor: str, role: str
) -> Tuple[bool, str]:
    if not has_permission(role, "edit_case"):
        return False, f"Role '{role}' cannot link persons to cases."
    ensure_tables_and_seed()
    db = SessionLocal()
    try:
        existing = (
            db.query(CasePersonLink)
            .filter(CasePersonLink.case_id == case_id, CasePersonLink.subject_id == subject_id)
            .first()
        )
        if existing:
            return False, f"Subject {subject_id} is already linked to {case_id}."
        db.add(
            CasePersonLink(
                case_id=case_id,
                subject_id=subject_id,
                role_in_case=role_in_case,
                linked_by=actor,
            )
        )
        db.add(
            CaseHistory(
                case_id=case_id,
                actor=actor,
                action="PERSON_LINKED",
                details=f"Linked {subject_id} ({role_in_case})",
            )
        )
        db.commit()
        record_audit(db, actor, role, "CASE_LINK_PERSON", "case", case_id, f"{subject_id} ({role_in_case})")
        return True, f"Linked {subject_id} to {case_id}."
    finally:
        db.close()


# =========================================================================
# AUTOMATIC UNIQUE ID GENERATORS (PRESERVES ALL EXISTING RECORD IDS)
# =========================================================================


def generate_next_person_id(extra_existing_ids: Optional[List[str]] = None) -> str:
    """Generate a guaranteed-unique Person ID like PER-YYYYMMDD-001 without altering existing IDs."""
    ensure_tables_and_seed()
    today = datetime.now().strftime("%Y%m%d")
    prefix = f"PER-{today}-"
    existing = {str(x).upper() for x in (extra_existing_ids or [])}
    db = SessionLocal()
    try:
        for (sid,) in db.query(Person.subject_id).all():
            if sid:
                existing.add(str(sid).upper())
        seq = 1
        while f"{prefix}{seq:03d}" in existing:
            seq += 1
        return f"{prefix}{seq:03d}"
    finally:
        db.close()


def generate_next_case_id() -> str:
    """Generate a guaranteed-unique Case ID like CASE-YYYYMMDD-001 without altering existing IDs."""
    ensure_tables_and_seed()
    today = datetime.now().strftime("%Y%m%d")
    prefix = f"CASE-{today}-"
    db = SessionLocal()
    try:
        existing = {str(cid).upper() for (cid,) in db.query(Case.case_id).all() if cid}
        seq = 1
        while f"{prefix}{seq:03d}" in existing:
            seq += 1
        return f"{prefix}{seq:03d}"
    finally:
        db.close()


def generate_next_evidence_id() -> str:
    """Preview the next guaranteed-unique Evidence ID like EV-0001."""
    ensure_tables_and_seed()
    db = SessionLocal()
    try:
        existing = {str(eid).upper() for (eid,) in db.query(EvidenceItem.evidence_id).all() if eid}
        seq = db.query(EvidenceItem).count() + 1
        while f"EV-{seq:04d}" in existing:
            seq += 1
        return f"EV-{seq:04d}"
    finally:
        db.close()


# =========================================================================
# PERSONS SERVICES (LOCAL FALLBACK & SAFE PHOTO UPLOAD)
# =========================================================================


def list_persons_local() -> List[Dict[str, Any]]:
    ensure_tables_and_seed()
    db = SessionLocal()
    try:
        rows = db.query(Person).order_by(Person.id.desc()).all()
        return [
            {
                "id": r.id,
                "subject_id": r.subject_id,
                "full_name": r.full_name,
                "age": r.age,
                "gender": r.gender,
                "phone": r.phone,
                "address": r.address,
                "organization": r.organization,
                "status": r.status,
                "risk_level": r.risk_level,
                "profile_image": r.profile_image,
                "notes": r.notes,
                "ai_risk_score": r.ai_risk_score,
            }
            for r in rows
        ]
    finally:
        db.close()


def create_person_local(
    subject_id: str,
    full_name: str,
    phone: Optional[str] = None,
    age: Optional[int] = None,
    gender: Optional[str] = None,
    address: Optional[str] = None,
    organization: Optional[str] = None,
    status: str = "Under Investigation",
    risk_level: str = "Medium",
    notes: Optional[str] = None,
    photo_bytes: Optional[bytes] = None,
    photo_filename: Optional[str] = None,
    case_id: Optional[str] = None,
    actor: str = "AK",
    role: str = "Analyst",
) -> Tuple[bool, str]:
    if not has_permission(role, "edit_person"):
        return False, f"Role '{role}' is not authorized to add person records."
    ensure_tables_and_seed()
    db = SessionLocal()
    try:
        if db.query(Person).filter(Person.subject_id == subject_id).first():
            return False, f"Subject ID '{subject_id}' already exists."
        if phone:
            dup_phone = (
                db.query(Person)
                .filter(Person.full_name == full_name.strip(), Person.phone == phone.strip())
                .first()
            )
            if dup_phone:
                return False, f"A record for '{full_name}' with phone '{phone}' already exists ({dup_phone.subject_id})."

        rel_img = None
        if photo_bytes and photo_filename:
            ext = Path(photo_filename).suffix.lower()
            if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
                return False, "Profile photo must be PNG, JPG, JPEG, or WEBP."
            if len(photo_bytes) > 5 * 1024 * 1024:
                return False, "Profile photo exceeds 5 MB limit."
            person_upload_dir = PROJECT_ROOT / "uploads" / "persons"
            person_upload_dir.mkdir(parents=True, exist_ok=True)
            img_dest = person_upload_dir / f"{subject_id}{ext}"
            img_dest.write_bytes(photo_bytes)
            rel_img = f"uploads/persons/{subject_id}{ext}"

        person = Person(
            subject_id=subject_id,
            full_name=full_name.strip(),
            age=age,
            gender=gender,
            phone=phone.strip() if phone else None,
            address=address.strip() if address else None,
            organization=organization.strip() if organization else None,
            status=status,
            risk_level=risk_level,
            profile_image=rel_img,
            notes=notes.strip() if notes else None,
        )
        db.add(person)
        if case_id and case_id != "None":
            exists_link = (
                db.query(CasePersonLink)
                .filter(CasePersonLink.case_id == case_id, CasePersonLink.subject_id == subject_id)
                .first()
            )
            if not exists_link:
                db.add(
                    CasePersonLink(
                        case_id=case_id,
                        subject_id=subject_id,
                        role_in_case=status,
                        linked_by=actor,
                    )
                )
                db.add(
                    CaseHistory(
                        case_id=case_id,
                        actor=actor,
                        action="PERSON_LINKED",
                        details=f"Registered & linked {subject_id} ({full_name.strip()})",
                    )
                )
        db.commit()
        record_audit(db, actor, role, "PERSON_CREATE", "person", subject_id, full_name.strip())
        return True, f"Person '{full_name.strip()}' saved successfully with ID {subject_id}."
    finally:
        db.close()


def delete_person_local(subject_id: str, actor: str = "AK", role: str = "Lead Investigator") -> Tuple[bool, str]:
    if not has_permission(role, "delete_case"):
        return False, f"Role '{role}' is not authorized to delete person records."
    ensure_tables_and_seed()
    db = SessionLocal()
    try:
        person = db.query(Person).filter(Person.subject_id == subject_id).first()
        if not person:
            return False, f"Person '{subject_id}' not found in SQLite registry."
        if person.profile_image:
            img_path = PROJECT_ROOT / person.profile_image
            if img_path.exists():
                try:
                    img_path.unlink()
                except Exception:
                    pass
        db.delete(person)
        db.commit()
        record_audit(db, actor, role, "PERSON_DELETE", "person", subject_id, "Person record deleted.")
        return True, f"Person '{subject_id}' deleted."
    finally:
        db.close()


# =========================================================================
# EVIDENCE VAULT SERVICES (IMMUTABLE FILES + SHA-256)
# =========================================================================


def sanitize_filename(filename: str) -> str:
    stem = Path(filename).stem
    ext = Path(filename).suffix.lower()
    clean_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._") or "evidence_file"
    return f"{clean_stem}{ext}"


def validate_evidence_file(filename: str, content: bytes) -> Tuple[bool, str]:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EVIDENCE_EXTENSIONS:
        return False, f"File extension '{ext}' is not permitted."
    if len(content) == 0:
        return False, "Uploaded file is empty."
    if len(content) > MAX_EVIDENCE_BYTES:
        return False, f"File exceeds maximum allowed size ({MAX_EVIDENCE_BYTES // (1024 * 1024)} MB)."
    return True, "Validated"


def register_evidence_local(
    title: str,
    case_id: Optional[str],
    filename: str,
    content: bytes,
    mime_type: str,
    notes: Optional[str],
    actor: str = "AK",
    role: str = "Analyst",
) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    if not has_permission(role, "upload_evidence"):
        return False, f"Role '{role}' is not authorized to upload evidence.", None
    ok, msg = validate_evidence_file(filename, content)
    if not ok:
        return False, msg, None

    ensure_tables_and_seed()
    db = SessionLocal()
    try:
        sha256_hex = hashlib.sha256(content).hexdigest()
        dup_ev = (
            db.query(EvidenceItem)
            .filter(EvidenceItem.sha256_hash == sha256_hex, EvidenceItem.case_id == (case_id or None))
            .first()
        )
        if dup_ev:
            return (
                False,
                f"Duplicate evidence detected: identical SHA-256 already registered as '{dup_ev.evidence_id}'.",
                None,
            )
        evidence_id = generate_next_evidence_id()

        safe_name = sanitize_filename(filename)
        EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
        dest_path = EVIDENCE_DIR / f"{evidence_id}_{safe_name}"
        if dest_path.exists():
            return False, "Immutable target file path already exists.", None

        dest_path.write_bytes(content)
        rel_path = f"uploads/evidence/{dest_path.name}"

        item = EvidenceItem(
            evidence_id=evidence_id,
            case_id=case_id or None,
            title=title.strip(),
            file_name=safe_name,
            file_path=rel_path,
            file_size=len(content),
            mime_type=mime_type or "application/octet-stream",
            sha256_hash=sha256_hex,
            uploaded_by=actor,
            review_status="Pending Review",
            notes=notes,
        )
        db.add(item)
        if case_id:
            db.add(
                CaseHistory(
                    case_id=case_id,
                    actor=actor,
                    action="EVIDENCE_ATTACHED",
                    details=f"Registered {evidence_id} ({safe_name}) SHA-256 {sha256_hex[:12]}...",
                )
            )
        db.commit()
        record_audit(
            db,
            actor,
            role,
            "EVIDENCE_REGISTER",
            "evidence",
            evidence_id,
            f"file={safe_name}, sha256={sha256_hex}, case={case_id or 'None'}",
        )
        return True, f"Evidence '{evidence_id}' registered with SHA-256 {sha256_hex[:16]}...", {
            "evidence_id": evidence_id,
            "sha256_hash": sha256_hex,
            "file_path": rel_path,
        }
    finally:
        db.close()


def list_evidence_local() -> List[Dict[str, Any]]:
    ensure_tables_and_seed()
    db = SessionLocal()
    try:
        rows = db.query(EvidenceItem).order_by(EvidenceItem.id.desc()).all()
        result = []
        for r in rows:
            full_path = PROJECT_ROOT / r.file_path
            integrity_ok = False
            if full_path.exists():
                actual_hash = hashlib.sha256(full_path.read_bytes()).hexdigest()
                integrity_ok = actual_hash == r.sha256_hash
            result.append(
                {
                    "evidence_id": r.evidence_id,
                    "case_id": r.case_id or "-",
                    "title": r.title,
                    "file_name": r.file_name,
                    "file_path": r.file_path,
                    "file_size": r.file_size,
                    "mime_type": r.mime_type,
                    "sha256_hash": r.sha256_hash,
                    "integrity_verified": integrity_ok,
                    "uploaded_by": r.uploaded_by,
                    "review_status": r.review_status,
                    "reviewer": r.reviewer or "-",
                    "notes": r.notes or "",
                    "created_at": r.created_at.strftime("%Y-%m-%d %H:%M") if r.created_at else "",
                }
            )
        return result
    finally:
        db.close()


def update_evidence_review_local(
    evidence_id: str,
    review_status: str,
    notes: Optional[str],
    actor: str = "AK",
    role: str = "Lead Investigator",
) -> Tuple[bool, str]:
    if not has_permission(role, "review_evidence"):
        return False, f"Role '{role}' is not authorized to review evidence."
    ensure_tables_and_seed()
    db = SessionLocal()
    try:
        item = db.query(EvidenceItem).filter(EvidenceItem.evidence_id == evidence_id).first()
        if not item:
            return False, f"Evidence '{evidence_id}' not found."
        item.review_status = review_status
        item.reviewer = actor
        item.reviewed_at = datetime.utcnow()
        if notes:
            item.notes = notes
        db.commit()
        record_audit(
            db,
            actor,
            role,
            "EVIDENCE_REVIEW",
            "evidence",
            evidence_id,
            f"status={review_status}",
        )
        return True, f"Evidence '{evidence_id}' marked as '{review_status}'."
    finally:
        db.close()


# =========================================================================
# AI REVIEW & NLP VERIFICATION QUEUES + AUDIT LOGS + BACKUP
# =========================================================================


def save_ai_review_local(
    person_id: str,
    model_version: str,
    anomaly_score: float,
    decision: str,
    rationale: str,
    actor: str = "AK",
    role: str = "Analyst",
) -> Tuple[bool, str]:
    if not has_permission(role, "review_ai"):
        return False, f"Role '{role}' is not authorized to record AI review decisions."
    ensure_tables_and_seed()
    db = SessionLocal()
    try:
        db.add(
            AIReview(
                person_id=person_id,
                model_version=model_version,
                anomaly_score=float(anomaly_score),
                decision=decision,
                reviewer=actor,
                rationale=rationale,
            )
        )
        db.commit()
        record_audit(
            db,
            actor,
            role,
            "AI_HUMAN_REVIEW",
            "person",
            person_id,
            f"decision={decision}, score={anomaly_score:.4f}",
        )
        return True, f"Saved human review decision '{decision}' for {person_id}."
    finally:
        db.close()


def list_ai_reviews_local() -> List[Dict[str, Any]]:
    ensure_tables_and_seed()
    db = SessionLocal()
    try:
        rows = db.query(AIReview).order_by(AIReview.id.desc()).all()
        return [
            {
                "id": r.id,
                "person_id": r.person_id,
                "model_version": r.model_version,
                "anomaly_score": round(r.anomaly_score, 4),
                "decision": r.decision,
                "reviewer": r.reviewer,
                "rationale": r.rationale or "",
                "created_at": r.created_at.strftime("%Y-%m-%d %H:%M") if r.created_at else "",
            }
            for r in rows
        ]
    finally:
        db.close()


def queue_nlp_relationships_local(
    document_title: str,
    candidates: List[Dict[str, Any]],
    actor: str = "AK",
    role: str = "Analyst",
) -> int:
    ensure_tables_and_seed()
    db = SessionLocal()
    added = 0
    try:
        for c in candidates:
            db.add(
                NLPPendingRelationship(
                    document_title=document_title,
                    source_entity=str(c["source_entity"]),
                    source_type=str(c["source_type"]),
                    target_entity=str(c["target_entity"]),
                    target_type=str(c["target_type"]),
                    relationship=str(c.get("relationship", "MENTIONED_WITH")),
                    confidence=float(c.get("confidence", 0.75)),
                    status="Pending",
                )
            )
            added += 1
        db.commit()
        if added:
            record_audit(
                db,
                actor,
                role,
                "NLP_QUEUE_EXTRACT",
                "nlp",
                document_title,
                f"queued={added} candidate relationships",
            )
        return added
    finally:
        db.close()


def list_nlp_queue_local(status_filter: Optional[str] = None) -> List[Dict[str, Any]]:
    ensure_tables_and_seed()
    db = SessionLocal()
    try:
        q = db.query(NLPPendingRelationship)
        if status_filter and status_filter != "All":
            q = q.filter(NLPPendingRelationship.status == status_filter)
        rows = q.order_by(NLPPendingRelationship.id.desc()).all()
        return [
            {
                "id": r.id,
                "document_title": r.document_title,
                "source_entity": r.source_entity,
                "source_type": r.source_type,
                "relationship": r.relationship,
                "target_entity": r.target_entity,
                "target_type": r.target_type,
                "confidence": round(r.confidence, 2),
                "status": r.status,
                "verified_by": r.verified_by or "-",
                "created_at": r.created_at.strftime("%Y-%m-%d %H:%M") if r.created_at else "",
            }
            for r in rows
        ]
    finally:
        db.close()


def update_nlp_queue_status_local(
    item_id: int,
    new_status: str,
    actor: str = "AK",
    role: str = "Lead Investigator",
) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    if not has_permission(role, "verify_nlp"):
        return False, f"Role '{role}' is not authorized to verify NLP relationships.", None
    ensure_tables_and_seed()
    db = SessionLocal()
    try:
        item = db.query(NLPPendingRelationship).filter(NLPPendingRelationship.id == item_id).first()
        if not item:
            return False, "Relationship candidate not found.", None
        item.status = new_status
        item.verified_by = actor
        db.commit()
        payload = {
            "source_entity": item.source_entity,
            "source_type": item.source_type,
            "target_entity": item.target_entity,
            "target_type": item.target_type,
            "relationship": item.relationship,
        }
        record_audit(
            db,
            actor,
            role,
            "NLP_VERIFY",
            "nlp_relationship",
            str(item_id),
            f"{item.source_entity} -[{item.relationship}]-> {item.target_entity} => {new_status}",
        )
        return True, f"Relationship #{item_id} marked '{new_status}'.", payload
    finally:
        db.close()


def list_audit_logs_local(limit: int = 100) -> List[Dict[str, Any]]:
    ensure_tables_and_seed()
    db = SessionLocal()
    try:
        rows = db.query(AuditLog).order_by(AuditLog.id.desc()).limit(limit).all()
        return [
            {
                "Timestamp": r.created_at.strftime("%Y-%m-%d %H:%M:%S") if r.created_at else "",
                "Actor": r.actor,
                "Role": r.role,
                "Action": r.action,
                "Resource": f"{r.resource_type}:{r.resource_id or '-'}",
                "Details": r.details or "",
            }
            for r in rows
        ]
    finally:
        db.close()


def create_database_backup(actor: str = "AK", role: str = "Lead Investigator") -> Tuple[bool, str, Optional[Path]]:
    if not has_permission(role, "backup_db"):
        return False, f"Role '{role}' is not authorized to back up the database.", None
    ensure_tables_and_seed()
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = BACKUP_DIR / f"investigation_{stamp}.db"
    # Use SQLite online backup API for crash-safe consistent snapshot
    src_conn = sqlite3.connect(str(DATABASE_FILE))
    dst_conn = sqlite3.connect(str(backup_path))
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()

    db = SessionLocal()
    try:
        record_audit(db, actor, role, "DB_BACKUP", "database", backup_path.name, str(backup_path))
    finally:
        db.close()
    return True, f"Database snapshot saved: {backup_path.name}", backup_path
