from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.orchestrator.engine import Orchestrator

router = APIRouter()
orch = Orchestrator()

class CreateProjectReq(BaseModel):
    name: str
    goal: str

@router.post("/projects")
def create_project(req: CreateProjectReq):
    pid = orch.create_project(req.name, req.goal)
    return {"project_id": pid}

@router.get("/projects/{project_id}")
def get_project(project_id: str):
    p = orch.list_project(project_id)
    if not p:
        raise HTTPException(status_code=404, detail="project not found")
    return p

@router.post("/projects/{project_id}/spawn")
def spawn(project_id: str):
    try:
        agents = orch.spawn_project_agents(project_id)
        return {"agents": agents}
    except ValueError:
        raise HTTPException(status_code=404, detail="project not found")
