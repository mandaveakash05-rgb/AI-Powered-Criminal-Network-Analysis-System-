from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict


class PersonCreate(BaseModel):
    subject_id: str
    full_name: str
    age: Optional[int] = None
    gender: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    organization: Optional[str] = None
    status: str = "Under Investigation"
    risk_level: str = "Unknown"
    profile_image: Optional[str] = None
    notes: Optional[str] = None
    ai_risk_score: float = 0.0


class PersonResponse(PersonCreate):
    id: int
    created_at: datetime
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class CaseCreate(BaseModel):
    case_id: str
    title: str
    subject_id: Optional[str] = None
    priority: str = "Medium"
    status: str = "Open"
    description: Optional[str] = None


class CaseUpdate(BaseModel):
    title: Optional[str] = None
    subject_id: Optional[str] = None
    priority: Optional[str] = None
    status: Optional[str] = None
    description: Optional[str] = None
    actor: str = "AK"


class CaseResponse(CaseCreate):
    id: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CaseNoteCreate(BaseModel):
    author: str = "AK"
    note_text: str


class CaseNoteResponse(CaseNoteCreate):
    id: int
    case_id: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CaseLinkCreate(BaseModel):
    subject_id: str
    role_in_case: str = "Subject of Interest"
    linked_by: str = "AK"


class EvidenceReviewUpdate(BaseModel):
    review_status: str
    reviewer: str = "AK"
    notes: Optional[str] = None


class AIReviewCreate(BaseModel):
    person_id: str
    model_version: str = "IsolationForest-v1.0"
    anomaly_score: float = 0.0
    decision: str
    reviewer: str = "AK"
    rationale: Optional[str] = None


class LoginRequest(BaseModel):
    username: str
    password: str
