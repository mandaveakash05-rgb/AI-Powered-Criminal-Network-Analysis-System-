from datetime import datetime
from sqlalchemy import Boolean, Column, DateTime, Float, Integer, String, Text

from .database import Base


class Person(Base):
    __tablename__ = "persons"

    id = Column(Integer, primary_key=True, index=True)
    subject_id = Column(String(50), unique=True, index=True, nullable=False)
    full_name = Column(String(150), nullable=False)
    age = Column(Integer, nullable=True)
    gender = Column(String(30), nullable=True)
    phone = Column(String(30), nullable=True)
    address = Column(Text, nullable=True)
    organization = Column(String(150), nullable=True)
    status = Column(String(50), default="Under Investigation")
    risk_level = Column(String(30), default="Unknown")
    profile_image = Column(String(500), nullable=True)
    notes = Column(Text, nullable=True)
    ai_risk_score = Column(Float, default=0.0)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class Case(Base):
    __tablename__ = "cases"

    id = Column(Integer, primary_key=True, index=True)
    case_id = Column(String(50), unique=True, index=True, nullable=False)
    title = Column(String(200), nullable=False)
    subject_id = Column(String(50), nullable=True)
    priority = Column(String(30), default="Medium")
    status = Column(String(50), default="Open")
    description = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class CaseNote(Base):
    __tablename__ = "case_notes"

    id = Column(Integer, primary_key=True, index=True)
    case_id = Column(String(50), index=True, nullable=False)
    author = Column(String(100), default="AK")
    note_text = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class CaseHistory(Base):
    __tablename__ = "case_history"

    id = Column(Integer, primary_key=True, index=True)
    case_id = Column(String(50), index=True, nullable=False)
    actor = Column(String(100), default="AK")
    action = Column(String(80), nullable=False)
    details = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class CasePersonLink(Base):
    __tablename__ = "case_person_links"

    id = Column(Integer, primary_key=True, index=True)
    case_id = Column(String(50), index=True, nullable=False)
    subject_id = Column(String(50), index=True, nullable=False)
    role_in_case = Column(String(80), default="Subject of Interest")
    linked_by = Column(String(100), default="AK")
    created_at = Column(DateTime, default=datetime.utcnow)


class EvidenceItem(Base):
    __tablename__ = "evidence_items"

    id = Column(Integer, primary_key=True, index=True)
    evidence_id = Column(String(50), unique=True, index=True, nullable=False)
    case_id = Column(String(50), index=True, nullable=True)
    title = Column(String(200), nullable=False)
    file_name = Column(String(255), nullable=False)
    file_path = Column(String(500), nullable=False)
    file_size = Column(Integer, default=0)
    mime_type = Column(String(120), default="application/octet-stream")
    sha256_hash = Column(String(64), nullable=False)
    uploaded_by = Column(String(100), default="AK")
    review_status = Column(String(40), default="Pending Review")
    reviewer = Column(String(100), nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    reviewed_at = Column(DateTime, nullable=True)


class AIReview(Base):
    __tablename__ = "ai_reviews"

    id = Column(Integer, primary_key=True, index=True)
    person_id = Column(String(50), index=True, nullable=False)
    model_version = Column(String(80), default="IsolationForest-v1.0")
    anomaly_score = Column(Float, default=0.0)
    decision = Column(String(50), default="Pending Review")
    reviewer = Column(String(100), default="AK")
    rationale = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class NLPPendingRelationship(Base):
    __tablename__ = "nlp_pending_relationships"

    id = Column(Integer, primary_key=True, index=True)
    document_title = Column(String(200), default="Intelligence Document")
    source_entity = Column(String(150), nullable=False)
    source_type = Column(String(50), nullable=False)
    target_entity = Column(String(150), nullable=False)
    target_type = Column(String(50), nullable=False)
    relationship = Column(String(80), default="MENTIONED_WITH")
    confidence = Column(Float, default=0.75)
    status = Column(String(30), default="Pending")
    verified_by = Column(String(100), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    actor = Column(String(100), default="AK")
    role = Column(String(50), default="Lead Investigator")
    action = Column(String(100), nullable=False)
    resource_type = Column(String(60), nullable=False)
    resource_id = Column(String(100), nullable=True)
    details = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class UserAccount(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(80), unique=True, index=True, nullable=False)
    full_name = Column(String(150), nullable=False)
    role = Column(String(50), default="Analyst")
    password_hash = Column(String(128), nullable=False)
    salt = Column(String(64), nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
