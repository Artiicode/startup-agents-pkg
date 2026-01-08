from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.orchestrator.engine import Orchestrator

router = APIRouter()
orch = Orchestrator()

class CreateProjectReq(BaseModel):
    name: str
    goal: str

class AgentMessageReq(BaseModel):
    sender_agent_id: str
    content: str
    target_role: str | None = None
    target_agent_id: str | None = None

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

@router.post("/projects/{project_id}/plan_spawn")
async def plan_spawn(project_id: str):
    try:
        agents = await orch.auto_plan_and_spawn(project_id)
        return {"agents": agents}
    except ValueError:
        raise HTTPException(status_code=404, detail="project not found")

@router.post("/projects/{project_id}/auto_tasks")
async def auto_tasks(project_id: str):
    summary = await orch.auto_breakdown_and_dispatch(project_id)
    return summary

@router.post("/projects/{project_id}/agent_messages")
def agent_message(project_id: str, req: AgentMessageReq):
    try:
        return orch.send_agent_message(
            project_id=project_id,
            sender_agent_id=req.sender_agent_id,
            target_role=req.target_role,
            target_agent_id=req.target_agent_id,
            content=req.content,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
