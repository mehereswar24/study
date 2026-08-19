from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, Enum, JSON
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
import enum
from database import Base


def utcnow() -> datetime:
    """Naive UTC, matching how existing rows were stored.

    datetime.utcnow() is deprecated, but switching to an aware datetime would
    change the column's storage format and break comparisons against rows
    written before this change, so strip the tzinfo back off.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)


class MaterialType(str, enum.Enum):
    NOTES = "notes"
    FLASHCARDS = "flashcards"
    QUIZ = "quiz"
    MINDMAP = "mindmap"
    GLOSSARY = "glossary"
    REVISION = "revision"
    EXAM = "exam"
    FIGURES = "figures"

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    full_name = Column(String, nullable=True)
    created_at = Column(DateTime, default=utcnow)
    
    # Relationships
    documents = relationship("Document", back_populates="owner", cascade="all, delete-orphan")

class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String, unique=True, index=True)
    title = Column(String, index=True)
    raw_text = Column(Text, nullable=False)
    upload_time = Column(DateTime, default=utcnow)
    
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    owner = relationship("User", back_populates="documents")
    materials = relationship("StudyMaterial", back_populates="document", cascade="all, delete-orphan")

class StudyMaterial(Base):
    __tablename__ = "study_materials"

    id = Column(Integer, primary_key=True, index=True)
    type = Column(Enum(MaterialType), nullable=False)
    content = Column(JSON, nullable=False) # Stores the generated JSON from Groq
    created_at = Column(DateTime, default=utcnow)
    
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=False)
    document = relationship("Document", back_populates="materials")
