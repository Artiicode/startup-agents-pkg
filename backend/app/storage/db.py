from __future__ import annotations

import os
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    create_engine, String, DateTime, Text, ForeignKey, Integer
)
from sqlalchemy.orm import (
    declarative_base, sessionmaker, Mapped, mapped_column, relationship
)

from app.settings import settings

Base = declarative_base()
_engine = None
SessionLocal = None

class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    goal: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    agents: Mapped[list["Agent"]] = relationship("Agent", back_populates="project", cascade="all, delete-orphan")
    messages: Mapped[list["Message"]] = relationship("Message", back_populates="project", cascade="all, delete-orphan")
    tasks: Mapped[list["Task"]] = relationship("Task", back_populates="project", cascade="all, delete-orphan")

class Agent(Base):
    __tablename__ = "agents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id"), index=True)

    name: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(120))
    system_prompt: Mapped[str] = mapped_column(Text)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    project: Mapped[Project] = relationship("Project", back_populates="agents")

class Message(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id"), index=True)

    sender: Mapped[str] = mapped_column(String(200))  # "user" | agent name
    sender_agent_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    recipient_agent_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    project: Mapped[Project] = relationship("Project", back_populates="messages")

class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id"), index=True)

    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    assignee_agent_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="PENDING")  # Sprint10: add full FSM

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    project: Mapped[Project] = relationship("Project", back_populates="tasks")

def init_db():
    global _engine, SessionLocal

    # sqlite needs folder
    if settings.database_url.startswith("sqlite"):
        os.makedirs("./data", exist_ok=True)

    _engine = create_engine(settings.database_url, future=True)
    SessionLocal = sessionmaker(bind=_engine, autocommit=False, autoflush=False, future=True)

    Base.metadata.create_all(bind=_engine)

def db_session():
    if SessionLocal is None:
        raise RuntimeError("DB not initialized")
    return SessionLocal()
