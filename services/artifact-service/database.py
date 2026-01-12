"""
Database models and session management using SQLAlchemy
"""
from sqlalchemy import create_engine, Column, String, DateTime, JSON, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from datetime import datetime
import os
import uuid

Base = declarative_base()


class Artifact(Base):
    """Artifact model"""
    __tablename__ = "artifacts"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(String(255), nullable=False, index=True)
    employee = Column(String(255), nullable=False, index=True)
    kind = Column(String(100), nullable=False)
    content_type = Column(String(255), nullable=False)
    s3_key = Column(String(512), nullable=False, unique=True, index=True)
    labels = Column(JSON, nullable=True)
    content_sha256 = Column(String(64), nullable=True, index=True)
    policy_version = Column(String(50), nullable=False, default='v1', index=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    
    def to_dict(self):
        """Convert artifact to dictionary"""
        return {
            "artifact_id": str(self.id),
            "tenant_id": self.tenant_id,
            "employee": self.employee,
            "kind": self.kind,
            "content_type": self.content_type,
            "s3_key": self.s3_key,
            "labels": self.labels or {},
            "content_sha256": self.content_sha256,
            "policy_version": self.policy_version,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None
        }


# Database connection
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:postgres@postgres:5432/impresapilot"
)

engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    """Get database session"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

