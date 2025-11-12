import enum
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Integer,
    String,
    Text,
    create_engine,
)
from sqlalchemy.orm import declarative_base, sessionmaker

Base = declarative_base()


class RequestStatus(enum.Enum):
    PENDING = "PENDING"
    RESOLVED = "RESOLVED"
    UNRESOLVED = "UNRESOLVED"
    TIMEOUT = "TIMEOUT"


class HelpRequest(Base):
    __tablename__ = "help_requests"

    id = Column(String, primary_key=True, default=lambda: str(uuid4()))
    customer_name = Column(String, nullable=True)
    customer_session_id = Column(String, nullable=True)
    question = Column(Text, nullable=False)
    conversation_context = Column(Text, nullable=True)
    status = Column(String, default=RequestStatus.PENDING.value)
    created_at = Column(DateTime, default=datetime.utcnow)
    timeout_at = Column(DateTime, nullable=False)
    supervisor_response = Column(Text, nullable=True)
    resolved_at = Column(DateTime, nullable=True)
    answer_delivered = Column(Boolean, default=False)  # Track if answer was delivered to customer during call
    def __repr__(self):
        return f"<HelpRequest(id={self.id}, status={self.status})>"

    def to_dict(self):
        return {
            "id": self.id,
            "customer_name": self.customer_name,
            "customer_session_id": self.customer_session_id,
            "question": self.question,
            "conversation_context": self.conversation_context,
            "status": self.status,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "timeout_at": self.timeout_at.isoformat() if self.timeout_at else None,
            "supervisor_response": self.supervisor_response,
            "resolved_at": self.resolved_at.isoformat() if self.resolved_at else None,
            "answer_delivered": self.answer_delivered,
        }


class KnowledgeEntry(Base):
    __tablename__ = "knowledge_entries"

    id = Column(String, primary_key=True, default=lambda: str(uuid4()))
    question = Column(Text, nullable=False)
    normalized_question = Column(String, nullable=False)
    answer = Column(Text, nullable=False)
    context = Column(Text, nullable=True)
    source_request_id = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    usage_count = Column(Integer, default=0)
    keywords = Column(Text, nullable=True)

    def __repr__(self):
        return f"<KnowledgeEntry(id={self.id}, question={self.question[:50]}...)>"

    def to_dict(self):
        return {
            "id": self.id,
            "question": self.question,
            "normalized_question": self.normalized_question,
            "answer": self.answer,
            "context": self.context,
            "source_request_id": self.source_request_id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "usage_count": self.usage_count,
            "keywords": self.keywords,
        }


class AppointmentStatus(enum.Enum):
    CONFIRMED = "CONFIRMED"
    CANCELLED = "CANCELLED"
    COMPLETED = "COMPLETED"


class Appointment(Base):
    __tablename__ = "appointments"

    id = Column(String, primary_key=True, default=lambda: str(uuid4()))
    customer_name = Column(String, nullable=False)
    customer_phone = Column(String, nullable=True)
    service = Column(String, nullable=False)
    appointment_date = Column(DateTime, nullable=False)
    appointment_time = Column(String, nullable=False)
    duration_minutes = Column(Integer, default=60)
    notes = Column(Text, nullable=True)
    status = Column(String, default=AppointmentStatus.CONFIRMED.value)
    customer_session_id = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f"<Appointment(id={self.id}, customer={self.customer_name}, date={self.appointment_date})>"

    def to_dict(self):
        return {
            "id": self.id,
            "customer_name": self.customer_name,
            "customer_phone": self.customer_phone,
            "service": self.service,
            "appointment_date": self.appointment_date.isoformat() if self.appointment_date else None,
            "appointment_time": self.appointment_time,
            "duration_minutes": self.duration_minutes,
            "notes": self.notes,
            "status": self.status,
            "customer_session_id": self.customer_session_id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }

_project_root = Path(__file__).parent.parent
_data_dir = _project_root / "data"
DB_PATH = str(_data_dir / "help_requests.db")

_data_dir.mkdir(exist_ok=True)

engine = create_engine(f"sqlite:///{DB_PATH}", echo=False)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def init_db():
    _data_dir.mkdir(exist_ok=True)
    Base.metadata.create_all(bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

